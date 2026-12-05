"""
DeepProof - Request Cancellation Service

Owner: Person 2
Reference: Integration Specification v5.4

Coordinates authoritative cancellation validation,
policy evaluation and atomic persistence.
"""

import sqlite3

from typing import Any

from request_management.app.services.cancellation_dependencies import (
    CancellationDependencies,
    CancellationEligibility,
)

from request_management.app.services.request_creation_dependencies import (
    CreationMembership,
)

from request_management.app.services.request_lifecycle_service import (
    LifecycleForbiddenError,
    LifecycleDependencyError,
    LifecycleIntegrityError,
    require_transaction,
    load_lifecycle_context,
)

from request_management.app.services.request_lifecycle_service import (
    LifecycleConflictError,
    has_accepted_direct_decision,
    validate_lifecycle_consistency,
)

from request_management.app.services.finalisation_compatibility_service import (
    validate_finalisation_record,
)

from datetime import datetime, timezone

from request_management.app.services.lifecycle_clock import (
    lifecycle_now,
)

from request_management.app.services.submission_service import (
    SubmissionContext,
    validate_submission_id,
    validate_submission_timestamp,
)

from pydantic import ValidationError

from request_management.app.models.request import (
    RequestCancellation,
)

from request_management.app.repositories.cancellation_repository import (
    persist_request_cancellation,
)

from request_management.app.services.cancellation_dependencies import (
    cancellation_transaction,
)

from request_management.app.repositories.request_repository import (
    get_request_cancellation,
)



# --------------------------------------------------
# 0. Cancellation policy reason classification
# --------------------------------------------------

CANCELLATION_DEPENDENCY_FAILURE_REASONS = frozenset({
    "DEPENDENCY_UNAVAILABLE",
    "VERIFIER_UNAVAILABLE",
    "POLICY_NOT_FOUND",
})

CANCELLATION_POLICY_CONFLICT_REASONS = frozenset({
    "POLICY_VERSION_CHANGED",
})

CANCELLATION_IDEMPOTENCY_REASON = (
    "REQUEST_CANCELLED"
)

CANCELLATION_SUCCESS_REASON = (
    "ELIGIBLE_CANCELLATION"
)

CANCELLATION_ORDINARY_REFUSAL_REASONS: frozenset[str] = (
    frozenset({
        "NOT_A_MEMBER",
        "WRONG_CIRCLE",
        "MEMBER_NOT_ACTIVE",
        "DEVICE_NOT_TRUSTED",
        "CANCELLATION_NOT_ALLOWED",
    })
)


# --------------------------------------------------
# 0A. Internal cancellation refusal signal
# --------------------------------------------------

class _CancellationPolicyRefusal(Exception):
    """
    Internal control-flow exception representing an
    ordinary authoritative cancellation policy refusal.

    Preserve the original eligibility object while
    allowing the cancellation transaction to roll back.

    This exception must not escape the public
    cancellation service boundary.
    """

    def __init__(
        self,
        eligibility: CancellationEligibility,
    ) -> None:

        if not isinstance(
            eligibility,
            CancellationEligibility,
        ):

            raise LifecycleDependencyError(
                "Invalid cancellation refusal result."
            )

        if eligibility.eligible is not False:

            raise LifecycleIntegrityError(
                "Cancellation refusal requires "
                "an ineligible policy result."
            )

        self.eligibility = eligibility

        super().__init__(
            eligibility.reason_code
        )


# --------------------------------------------------
# 0B. Cancellation refusal classification
# --------------------------------------------------

def raise_cancellation_refusal(
    *,
    eligibility: CancellationEligibility,
) -> None:
    """
    Classify an unsuccessful authoritative cancellation
    eligibility result.

    Unknown reasons fail closed.

    Ordinary refusals preserve the original eligibility
    result for post-transaction auditing.
    """

    if not isinstance(
        eligibility,
        CancellationEligibility,
    ):

        raise LifecycleDependencyError(
            "Invalid cancellation eligibility result."
        )

    if eligibility.eligible is not False:

        raise LifecycleIntegrityError(
            "Cancellation refusal requires "
            "an ineligible policy result."
        )

    reason_code = eligibility.reason_code

    if (
        not isinstance(reason_code, str)
        or not reason_code.strip()
    ):

        raise LifecycleDependencyError(
            "Invalid cancellation refusal reason."
        )

    if reason_code == CANCELLATION_SUCCESS_REASON:

        raise LifecycleIntegrityError(
            "Ineligible cancellation contains "
            "a successful policy reason."
        )

    if reason_code in CANCELLATION_DEPENDENCY_FAILURE_REASONS:

        raise LifecycleDependencyError(
            reason_code
        )

    if reason_code in CANCELLATION_POLICY_CONFLICT_REASONS:

        raise LifecycleConflictError(
            reason_code
        )

    if reason_code == CANCELLATION_IDEMPOTENCY_REASON:

        # Full idempotency handling is implemented
        # separately during C6.

        raise LifecycleConflictError(
            reason_code
        )

    if reason_code in CANCELLATION_ORDINARY_REFUSAL_REASONS:

        raise _CancellationPolicyRefusal(
            eligibility
        )

    raise LifecycleDependencyError(
        "Unrecognised cancellation policy reason."
    )



# --------------------------------------------------
# 1. Authenticated identity validation
# --------------------------------------------------

def validate_cancellation_identity(
    *,
    authenticated_requester_id: str,
    authenticated_device_id: str,
) -> None:

    if (
        not isinstance(
            authenticated_requester_id,
            str,
        )
        or not authenticated_requester_id.strip()
    ):

        raise LifecycleForbiddenError(
            "Authenticated requester is required."
        )

    if (
        not isinstance(
            authenticated_device_id,
            str,
        )
        or not authenticated_device_id.strip()
    ):

        raise LifecycleForbiddenError(
            "Authenticated device is required."
        )


# --------------------------------------------------
# 2. Original requester validation
# --------------------------------------------------

def validate_cancellation_requester(
    *,
    request: dict[str, Any],
    authenticated_requester_id: str,
) -> None:

    if (
        request["requesterId"]
        != authenticated_requester_id
    ):

        raise LifecycleForbiddenError(
            "Only the original requester may "
            "cancel this request."
        )


# --------------------------------------------------
# 3. Authoritative membership validation
# --------------------------------------------------

def validate_cancellation_membership(
    *,
    request: dict[str, Any],
    authenticated_requester_id: str,
    dependencies: CancellationDependencies,
    connection: sqlite3.Connection,
) -> CreationMembership:

    require_transaction(connection)

    validate_cancellation_requester(
        request=request,
        authenticated_requester_id=(
            authenticated_requester_id
        ),
    )

    membership = dependencies.membership_lookup(
        circle_id=request["circleId"],
        user_id=authenticated_requester_id,
        connection=connection,
    )

    if membership is None:

        raise LifecycleForbiddenError(
            "Requester is not a circle member."
        )

    if not isinstance(
        membership,
        CreationMembership,
    ):

        raise LifecycleDependencyError(
            "Invalid authoritative membership result."
        )

    if (
        membership.user_id
        != authenticated_requester_id
        or membership.circle_id
        != request["circleId"]
    ):

        raise LifecycleIntegrityError(
            "Authoritative membership binding mismatch."
        )

    if (
        not isinstance(membership.member_id, str)
        or not membership.member_id.strip()
    ):

        raise LifecycleDependencyError(
            "Invalid authoritative member ID."
        )

    if type(membership.active) is not bool:

        raise LifecycleDependencyError(
            "Membership active state must be boolean."
        )

    if not membership.active:

        raise LifecycleForbiddenError(
            "Requester membership is not active."
        )

    return membership


# --------------------------------------------------
# 4. Authoritative cancellation context
# --------------------------------------------------

def load_cancellation_context(
    *,
    request_id: str,
    authenticated_requester_id: str,
    authenticated_device_id: str,
    dependencies: CancellationDependencies,
    connection: sqlite3.Connection,
) -> tuple[
    dict[str, Any],
    dict[str, Any],
    CreationMembership,
]:

    require_transaction(connection)

    validate_cancellation_identity(
        authenticated_requester_id=(
            authenticated_requester_id
        ),
        authenticated_device_id=(
            authenticated_device_id
        ),
    )

    request, challenge = load_lifecycle_context(
        request_id,
        connection=connection,
    )

    membership = validate_cancellation_membership(
        request=request,
        authenticated_requester_id=(
            authenticated_requester_id
        ),
        dependencies=dependencies,
        connection=connection,
    )

    return request, challenge, membership


# --------------------------------------------------
# 5. Accepted direct decision validation
# --------------------------------------------------

def validate_cancellation_lifecycle(
    *,
    request: dict[str, Any],
    challenge: dict[str, Any],
    connection: sqlite3.Connection,
) -> None:

    require_transaction(connection)

    accepted = has_accepted_direct_decision(
        request["requestId"],
        connection=connection,
    )

    validate_lifecycle_consistency(
        request,
        challenge,
        accepted,
    )

    if accepted:

        raise LifecycleConflictError(
            "An accepted direct decision already exists."
        )

    if (
        request["status"] != "delivered"
        or challenge["state"] != "issued"
    ):

        raise LifecycleConflictError(
            "Request is no longer active."
        )


# --------------------------------------------------
# 5A. Cancelled lifecycle validation
# --------------------------------------------------

def validate_cancelled_lifecycle(
    *,
    request: dict[str, Any],
    challenge: dict[str, Any],
    connection: sqlite3.Connection,
) -> None:
    """
    Validate the authoritative lifecycle state
    of an already cancelled request.

    This validation is used exclusively for
    repeated cancellation processing.

    It does not modify lifecycle records,
    evaluate policy or generate timestamps.
    """

    # ----------------------------------------------
    # 5A.1 Require caller-managed transaction
    # ----------------------------------------------

    require_transaction(connection)

    # ----------------------------------------------
    # 5A.2 Retrieve authoritative direct decision state
    # ----------------------------------------------

    accepted = has_accepted_direct_decision(
        request["requestId"],
        connection=connection,
    )

    # ----------------------------------------------
    # 5A.3 Validate lifecycle consistency
    # ----------------------------------------------

    validate_lifecycle_consistency(
        request,
        challenge,
        accepted,
    )

    # ----------------------------------------------
    # 5A.4 Require cancelled lifecycle states
    # ----------------------------------------------

    if (
        request["status"] != "cancelled"
        or challenge["state"] != "cancelled"
    ):

        raise LifecycleConflictError(
            "Request is not already cancelled."
        )


# --------------------------------------------------
# 5B. Existing cancellation metadata validation
# --------------------------------------------------

def validate_existing_cancellation_metadata(
    *,
    request: dict[str, Any],
    challenge: dict[str, Any],
    connection: sqlite3.Connection,
) -> RequestCancellation:
    """
    Retrieve and validate previously committed
    cancellation metadata.

    Preserve the original cancellation timestamp
    and accepted policy decision identifier.

    This function does not evaluate policy, generate
    timestamps, modify records or own the transaction.
    """

    # ----------------------------------------------
    # 5B.1 Require caller-managed transaction
    # ----------------------------------------------

    require_transaction(connection)

    # ----------------------------------------------
    # 5B.2 Retrieve existing cancellation metadata
    # ----------------------------------------------

    try:

        payload = get_request_cancellation(
            request["requestId"],
            connection=connection,
        )

    except ValidationError as exc:

        raise LifecycleIntegrityError(
            "Invalid persisted cancellation metadata."
        ) from exc

    # ----------------------------------------------
    # 5B.3 Require existing cancellation metadata
    # ----------------------------------------------

    if payload is None:

        raise LifecycleIntegrityError(
            "Cancelled request is missing "
            "cancellation metadata."
        )

    if not isinstance(payload, dict):

        raise LifecycleDependencyError(
            "Invalid cancellation metadata "
            "repository result."
        )

    # ----------------------------------------------
    # 5B.4 Validate immutable metadata model
    # ----------------------------------------------

    try:

        metadata = RequestCancellation.model_validate(
            payload
        )

    except ValidationError as exc:

        raise LifecycleIntegrityError(
            "Invalid persisted cancellation metadata."
        ) from exc

    # ----------------------------------------------
    # 5B.5 Validate original request binding
    # ----------------------------------------------

    if metadata.requestId != request["requestId"]:

        raise LifecycleIntegrityError(
            "Cancellation metadata request "
            "binding mismatch."
        )

    if metadata.cancelledBy != request["requesterId"]:

        raise LifecycleIntegrityError(
            "Cancellation metadata requester "
            "binding mismatch."
        )

    # ----------------------------------------------
    # 5B.6 Validate original cancellation timestamp
    # ----------------------------------------------

    timestamp_format = "%Y-%m-%dT%H:%M:%SZ"

    try:

        created_at = request["createdAt"]
        issued_at = challenge["issuedAt"]
        expires_at = challenge["expiresAt"]
        cancelled_at = metadata.cancelledAt

        created = datetime.strptime(
            created_at,
            timestamp_format,
        )

        issued = datetime.strptime(
            issued_at,
            timestamp_format,
        )

        expires = datetime.strptime(
            expires_at,
            timestamp_format,
        )

        cancelled = datetime.strptime(
            cancelled_at,
            timestamp_format,
        )

        if (
            created.strftime(timestamp_format)
            != created_at
            or issued.strftime(timestamp_format)
            != issued_at
            or expires.strftime(timestamp_format)
            != expires_at
            or cancelled.strftime(timestamp_format)
            != cancelled_at
        ):

            raise ValueError(
                "Non-canonical cancellation timestamp."
            )

    except (KeyError, TypeError, ValueError) as exc:

        raise LifecycleIntegrityError(
            "Invalid authoritative cancellation "
            "timestamps."
        ) from exc

    # ----------------------------------------------
    # 5B.7 Validate historical cancellation lifetime
    # ----------------------------------------------

    if created > issued or issued >= expires:

        raise LifecycleIntegrityError(
            "Invalid authoritative request "
            "and challenge lifetime."
        )

    if not issued <= cancelled < expires:

        raise LifecycleIntegrityError(
            "Persisted cancellation timestamp "
            "falls outside the challenge lifetime."
        )

    # ----------------------------------------------
    # 5B.8 Return original validated metadata
    # ----------------------------------------------

    return metadata

# --------------------------------------------------
# 5C. Accepted cancellation policy decision retrieval
# --------------------------------------------------

def lookup_accepted_cancellation_policy(
    *,
    submission: SubmissionContext,
    dependencies: CancellationDependencies,
    connection: sqlite3.Connection,
) -> object | None:
    """
    Retrieve an existing authoritative accepted
    policy decision using the original submission ID.

    None represents genuine absence of an accepted
    policy decision.

    An unavailable dependency must never be treated
    as an absent policy decision.

    This function does not validate the authoritative
    record structure, evaluate policy, create records
    or own the supplied transaction.
    """

    # ----------------------------------------------
    # 5C.1 Require caller-managed transaction
    # ----------------------------------------------

    require_transaction(connection)

    # ----------------------------------------------
    # 5C.2 Validate original submission context
    # ----------------------------------------------

    if not isinstance(
        submission,
        SubmissionContext,
    ):

        raise LifecycleIntegrityError(
            "Invalid cancellation submission context."
        )

    try:

        validate_submission_id(
            submission.submission_id
        )

        validate_submission_timestamp(
            submission.received_at
        )

    except (TypeError, ValueError) as exc:

        raise LifecycleIntegrityError(
            "Invalid cancellation submission context."
        ) from exc

    # ----------------------------------------------
    # 5C.3 Require authoritative lookup dependency
    # ----------------------------------------------

    lookup = dependencies.accepted_policy_lookup

    if lookup is None or not callable(lookup):

        raise LifecycleDependencyError(
            "Accepted policy decision lookup "
            "is unavailable."
        )

    # ----------------------------------------------
    # 5C.4 Retrieve original accepted policy decision
    # ----------------------------------------------

    record = lookup(
        submission_id=submission.submission_id,
        connection=connection,
    )

    # ----------------------------------------------
    # 5C.5 Verify transaction remains active
    # ----------------------------------------------

    require_transaction(connection)

    # ----------------------------------------------
    # 5C.6 Return authoritative lookup result
    # ----------------------------------------------

    return record

# --------------------------------------------------
# 6. Authoritative finalisation validation
# --------------------------------------------------

def validate_cancellation_finalisation(
    *,
    request: dict[str, Any],
    dependencies: CancellationDependencies,
    connection: sqlite3.Connection,
) -> None:

    require_transaction(connection)

    finalisation = dependencies.finalisation_lookup(
        request_id=request["requestId"],
        connection=connection,
    )

    # None represents genuine absence of
    # an authoritative finalisation record.

    if finalisation is None:

        return

    validated = validate_finalisation_record(
        finalisation,
        request_id=request["requestId"],
    )

    if (
        validated["requestHash"]
        != request["requestHash"]
        or validated["policyVersion"]
        != request["policyVersion"]
    ):

        raise LifecycleIntegrityError(
            "Authoritative finalisation binding mismatch."
        )

    raise LifecycleConflictError(
        "Request has already been finalised."
    )
# --------------------------------------------------
# 6A. Persisted cancellation consistency validation
# --------------------------------------------------

def validate_persisted_cancellation_consistency(
    *,
    request: dict[str, Any],
    challenge: dict[str, Any],
    dependencies: CancellationDependencies,
    connection: sqlite3.Connection,
) -> RequestCancellation:
    """
    Validate the consistency of a previously
    committed cancellation.

    Reuse the authoritative lifecycle, finalisation
    and cancellation metadata validation helpers.

    This function does not evaluate policy, validate
    accepted policy decision bindings, generate
    timestamps or modify persisted records.

    The supplied transaction remains caller-owned.
    """

    # ----------------------------------------------
    # 6A.1 Require caller-managed transaction
    # ----------------------------------------------

    require_transaction(connection)

    # ----------------------------------------------
    # 6A.2 Validate cancelled lifecycle consistency
    # ----------------------------------------------

    validate_cancelled_lifecycle(
        request=request,
        challenge=challenge,
        connection=connection,
    )

    # ----------------------------------------------
    # 6A.3 Validate absence of conflicting finalisation
    # ----------------------------------------------

    validate_cancellation_finalisation(
        request=request,
        dependencies=dependencies,
        connection=connection,
    )

    # ----------------------------------------------
    # 6A.4 Retrieve and validate cancellation metadata
    # ----------------------------------------------

    metadata = validate_existing_cancellation_metadata(
        request=request,
        challenge=challenge,
        connection=connection,
    )

    # ----------------------------------------------
    # 6A.5 Verify transaction remains active
    # ----------------------------------------------

    require_transaction(connection)

    # ----------------------------------------------
    # 6A.6 Return original cancellation metadata
    # ----------------------------------------------

    return metadata


# --------------------------------------------------
# 7. Authoritative cancellation timestamp
# --------------------------------------------------

def capture_cancellation_timestamp(
    *,
    challenge: dict[str, Any],
    connection: sqlite3.Connection,
    captured_at: datetime | None = None,
) -> str:
    """
    Capture and validate the authoritative cancellation
    timestamp within the caller-managed transaction.

    The returned timestamp must be reused for policy
    acceptance, cancellation metadata and lifecycle
    transitions.

    This function does not modify persisted records
    or own the supplied transaction.
    """

    require_transaction(connection)

    timestamp_format = "%Y-%m-%dT%H:%M:%SZ"

    # ----------------------------------------------
    # 7.1 Validate authoritative challenge timestamps
    # ----------------------------------------------

    try:

        issued_at = challenge["issuedAt"]

        expires_at = challenge["expiresAt"]

        issued = datetime.strptime(
            issued_at,
            timestamp_format,
        )

        expires = datetime.strptime(
            expires_at,
            timestamp_format,
        )

        if (
            issued.strftime(timestamp_format)
            != issued_at
            or expires.strftime(timestamp_format)
            != expires_at
        ):

            raise ValueError(
                "Non-canonical challenge timestamp."
            )

    except (KeyError, TypeError, ValueError) as exc:

        raise LifecycleIntegrityError(
            "Invalid authoritative challenge timestamps."
        ) from exc

    if issued >= expires:

        raise LifecycleIntegrityError(
            "Invalid authoritative challenge lifetime."
        )

    # ----------------------------------------------
    # 7.2 Capture authoritative server time once
    # ----------------------------------------------

    if captured_at is None:
        cancelled_at = lifecycle_now()
    else:
        if (
            not isinstance(captured_at, datetime)
            or captured_at.utcoffset() is None
        ):
            raise LifecycleDependencyError(
                "Invalid precise cancellation timestamp."
            )

        cancelled_at = captured_at.astimezone(
            timezone.utc
        ).strftime(timestamp_format)

    try:

        cancelled = datetime.strptime(
            cancelled_at,
            timestamp_format,
        )

        if (
            cancelled.strftime(timestamp_format)
            != cancelled_at
        ):

            raise ValueError(
                "Non-canonical lifecycle timestamp."
            )

    except (TypeError, ValueError) as exc:

        raise LifecycleDependencyError(
            "Invalid authoritative lifecycle timestamp."
        ) from exc

    # ----------------------------------------------
    # 7.3 Validate cancellation lifetime
    # ----------------------------------------------

    if cancelled < issued:

        raise LifecycleIntegrityError(
            "Authoritative lifecycle clock precedes "
            "challenge issuance."
        )

    if cancelled >= expires:

        raise LifecycleConflictError(
            "Challenge has expired."
        )

    return cancelled_at

# --------------------------------------------------
# 7A. Shared cancellation eligibility validation
# --------------------------------------------------

def validate_cancellation_eligibility_result(
    *,
    eligibility: CancellationEligibility,
    request: dict[str, Any],
    membership: CreationMembership,
    authenticated_device_id: str,
    submission: SubmissionContext,
) -> CancellationEligibility:

    if not isinstance(
        eligibility,
        CancellationEligibility,
    ):
        raise LifecycleDependencyError(
            "Invalid cancellation eligibility result."
        )

    if type(eligibility.eligible) is not bool:
        raise LifecycleDependencyError(
            "Cancellation eligibility must be boolean."
        )

    if (
        not isinstance(eligibility.reason_code, str)
        or not eligibility.reason_code.strip()
    ):
        raise LifecycleDependencyError(
            "Invalid cancellation eligibility reason code."
        )

    if (
        not isinstance(eligibility.evaluation_id, str)
        or not eligibility.evaluation_id.strip()
    ):
        raise LifecycleDependencyError(
            "Invalid cancellation eligibility evaluation ID."
        )

    policy_version = request["policyVersion"]

    if (
        type(policy_version) is not int
        or policy_version < 1
    ):
        raise LifecycleIntegrityError(
            "Invalid authoritative request policy version."
        )

    if (
        type(eligibility.policy_version) is not int
        or eligibility.policy_version < 1
    ):
        raise LifecycleDependencyError(
            "Invalid cancellation eligibility policy version."
        )

    if eligibility.policy_version != policy_version:
        raise LifecycleIntegrityError(
            "Cancellation eligibility policy version mismatch."
        )

    if eligibility.authoritative_result is None:
        raise LifecycleDependencyError(
            "Original authoritative eligibility result is missing."
        )

    try:
        validate_submission_id(
            eligibility.submission_id
        )

        validate_submission_timestamp(
            eligibility.received_at
        )

    except (TypeError, ValueError) as exc:
        raise LifecycleDependencyError(
            "Invalid eligibility submission context."
        ) from exc

    expected_bindings = {
        "submission_id": submission.submission_id,
        "received_at": submission.received_at,
        "action": "CANCEL_REQUEST",
        "request_id": request["requestId"],
        "circle_id": request["circleId"],
        "member_id": membership.member_id,
        "requester_id": request["requesterId"],
        "expected_sender_id": request["expectedSenderId"],
        "device_id": authenticated_device_id,
    }

    for field, expected in expected_bindings.items():

        actual = getattr(eligibility, field)

        if actual != expected:
            raise LifecycleIntegrityError(
                f"Cancellation eligibility {field} "
                "binding mismatch."
            )

    if eligibility.stage not in (
        "PRELIMINARY",
        "TRANSACTIONAL",
    ):
        raise LifecycleDependencyError(
            "Invalid cancellation eligibility stage."
        )

    if eligibility.eligible:

        if eligibility.stage != "TRANSACTIONAL":
            raise LifecycleIntegrityError(
                "Eligible cancellation requires "
                "transactional policy evaluation."
            )

        if eligibility.reason_code != "ELIGIBLE_CANCELLATION":
            raise LifecycleIntegrityError(
                "Invalid successful cancellation reason code."
            )

    return eligibility



# --------------------------------------------------
# 8. Authoritative cancellation eligibility
# --------------------------------------------------

def evaluate_cancellation_eligibility(
    *,
    request: dict[str, Any],
    membership: CreationMembership,
    authenticated_device_id: str,
    submission: SubmissionContext,
    dependencies: CancellationDependencies,
    connection: sqlite3.Connection,
) -> CancellationEligibility:
    """
    Retrieve and validate authoritative cancellation
    eligibility using the original submission context.

    Preserve the original eligibility result.

    This function does not persist policy acceptance
    or own the supplied transaction.
    """

    require_transaction(connection)

    # ----------------------------------------------
    # 8.1 Validate original submission context
    # ----------------------------------------------

    if not isinstance(
        submission,
        SubmissionContext,
    ):
        raise LifecycleIntegrityError(
            "Invalid cancellation submission context."
        )

    # ----------------------------------------------
    # 8.2 Validate authoritative membership binding
    # ----------------------------------------------

    if not isinstance(
        membership,
        CreationMembership,
    ):
        raise LifecycleDependencyError(
            "Invalid authoritative membership result."
        )

    if (
        membership.user_id != request["requesterId"]
        or membership.circle_id != request["circleId"]
    ):
        raise LifecycleIntegrityError(
            "Authoritative membership binding mismatch."
        )

    if (
        not isinstance(membership.member_id, str)
        or not membership.member_id.strip()
    ):
        raise LifecycleDependencyError(
            "Invalid authoritative member ID."
        )

    if type(membership.active) is not bool:
        raise LifecycleDependencyError(
            "Membership active state must be boolean."
        )

    if not membership.active:
        raise LifecycleForbiddenError(
            "Requester membership is not active."
        )

    validate_cancellation_identity(
        authenticated_requester_id=request["requesterId"],
        authenticated_device_id=authenticated_device_id,
    )

    # ----------------------------------------------
    # 8.3 Validate authoritative policy version
    # ----------------------------------------------

    policy_version = request["policyVersion"]

    if (
        type(policy_version) is not int
        or policy_version < 1
    ):
        raise LifecycleIntegrityError(
            "Invalid authoritative request policy version."
        )

    # ----------------------------------------------
    # 8.4 Retrieve cancellation eligibility
    # ----------------------------------------------

    eligibility = dependencies.eligibility_lookup(
        submission_id=submission.submission_id,
        received_at=submission.received_at,
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        circle_id=request["circleId"],
        member_id=membership.member_id,
        requester_id=request["requesterId"],
        expected_sender_id=request["expectedSenderId"],
        authenticated_device_id=authenticated_device_id,
        policy_version=policy_version,
        connection=connection,
    )

    # ----------------------------------------------
    # 8.5 Validate and preserve original result
    # ----------------------------------------------

    return validate_cancellation_eligibility_result(
        eligibility=eligibility,
        request=request,
        membership=membership,
        authenticated_device_id=authenticated_device_id,
        submission=submission,
    )


# --------------------------------------------------
# 8A. Idempotent cancellation policy validation
# --------------------------------------------------

def validate_idempotent_cancellation_eligibility(
    *,
    eligibility: CancellationEligibility,
    request: dict[str, Any],
    membership: CreationMembership,
    authenticated_device_id: str,
    submission: SubmissionContext,
) -> CancellationEligibility:
    """
    Validate the authoritative policy result for
    a new HTTP cancellation submission targeting
    an already cancelled request.

    An idempotent cancellation is not a newly
    eligible cancellation or an ordinary refusal.

    Preserve the original authoritative result
    for the policy idempotency dependency.

    This function does not evaluate policy,
    persist records, audit refusals or generate
    cancellation timestamps.
    """

    # ----------------------------------------------
    # 8A.1 Validate shared eligibility bindings
    # ----------------------------------------------

    validated = validate_cancellation_eligibility_result(
        eligibility=eligibility,
        request=request,
        membership=membership,
        authenticated_device_id=authenticated_device_id,
        submission=submission,
    )

    # ----------------------------------------------
    # 8A.2 Reject newly eligible cancellation results
    # ----------------------------------------------

    if validated.eligible is not False:

        raise LifecycleIntegrityError(
            "Idempotent cancellation must not "
            "be newly eligible."
        )

    # ----------------------------------------------
    # 8A.3 Require the agreed idempotency reason
    # ----------------------------------------------

    if (
        validated.reason_code
        != CANCELLATION_IDEMPOTENCY_REASON
    ):

        raise_cancellation_refusal(
            eligibility=validated,
        )

    # ----------------------------------------------
    # 8A.4 Require the agreed evaluation stage
    # ----------------------------------------------

    if validated.stage != "PRELIMINARY":

        raise LifecycleIntegrityError(
            "Invalid idempotent cancellation "
            "evaluation stage."
        )

    # ----------------------------------------------
    # 8A.5 Preserve original eligibility result
    # ----------------------------------------------

    return validated

# --------------------------------------------------
# 8B. Authoritative cancellation idempotency check
# --------------------------------------------------

def confirm_cancellation_idempotency(
    *,
    eligibility: CancellationEligibility,
    request: dict[str, Any],
    membership: CreationMembership,
    authenticated_device_id: str,
    submission: SubmissionContext,
    dependencies: CancellationDependencies,
    connection: sqlite3.Connection,
) -> None:
    """
    Confirm that the authoritative policy result
    represents an idempotent cancellation.

    Preserve the original eligibility result when
    invoking the policy idempotency dependency.

    A successful check does not independently
    establish persisted cancellation consistency.

    This function must not create policy records,
    audit refusals, generate timestamps or modify
    lifecycle state.

    Transaction ownership remains with the caller.
    """

    # ----------------------------------------------
    # 8B.1 Require caller-managed transaction
    # ----------------------------------------------

    require_transaction(connection)

    # ----------------------------------------------
    # 8B.2 Validate idempotent eligibility result
    # ----------------------------------------------

    validated = validate_idempotent_cancellation_eligibility(
        eligibility=eligibility,
        request=request,
        membership=membership,
        authenticated_device_id=authenticated_device_id,
        submission=submission,
    )

    # ----------------------------------------------
    # 8B.3 Require authoritative idempotency dependency
    # ----------------------------------------------

    check = dependencies.idempotency_check

    if not callable(check):

        raise LifecycleDependencyError(
            "Cancellation idempotency check "
            "is unavailable."
        )

    # ----------------------------------------------
    # 8B.4 Invoke authoritative idempotency check
    # ----------------------------------------------

    confirmed = check(
        eligibility=validated,
    )

    # ----------------------------------------------
    # 8B.5 Verify transaction remains active
    # ----------------------------------------------

    require_transaction(connection)

    # ----------------------------------------------
    # 8B.6 Require strict boolean result
    # ----------------------------------------------

    if type(confirmed) is not bool:

        raise LifecycleDependencyError(
            "Cancellation idempotency result "
            "must be boolean."
        )

    # ----------------------------------------------
    # 8B.7 Require authoritative confirmation
    # ----------------------------------------------

    if confirmed is not True:

        raise LifecycleIntegrityError(
            "Authoritative cancellation "
            "idempotency was not confirmed."
        )

# --------------------------------------------------
# 8C. New HTTP cancellation retry
# --------------------------------------------------

def resolve_idempotent_cancellation(
    *,
    request: dict[str, Any],
    challenge: dict[str, Any],
    membership: CreationMembership,
    authenticated_device_id: str,
    submission: SubmissionContext,
    dependencies: CancellationDependencies,
    connection: sqlite3.Connection,
) -> RequestCancellation:
    """
    Resolve a new HTTP cancellation submission
    targeting a previously cancelled request.

    The caller must already have validated the
    authenticated requester, authoritative context
    and absence of an accepted policy decision
    for the current submission ID.

    Return the original cancellation metadata
    without creating additional acceptance records,
    timestamps or lifecycle transitions.

    Transaction ownership remains with the caller.
    """

    # ----------------------------------------------
    # 8C.1 Require caller-managed transaction
    # ----------------------------------------------

    require_transaction(connection)

    # ----------------------------------------------
    # 8C.2 Validate persisted cancellation consistency
    # ----------------------------------------------

    metadata = validate_persisted_cancellation_consistency(
        request=request,
        challenge=challenge,
        dependencies=dependencies,
        connection=connection,
    )

    # ----------------------------------------------
    # 8C.3 Evaluate current submission eligibility
    # ----------------------------------------------

    eligibility = evaluate_cancellation_eligibility(
        request=request,
        membership=membership,
        authenticated_device_id=authenticated_device_id,
        submission=submission,
        dependencies=dependencies,
        connection=connection,
    )

    # ----------------------------------------------
    # 8C.4 Confirm authoritative policy idempotency
    # ----------------------------------------------

    confirm_cancellation_idempotency(
        eligibility=eligibility,
        request=request,
        membership=membership,
        authenticated_device_id=authenticated_device_id,
        submission=submission,
        dependencies=dependencies,
        connection=connection,
    )

    # ----------------------------------------------
    # 8C.5 Verify transaction remains active
    # ----------------------------------------------

    require_transaction(connection)

    # ----------------------------------------------
    # 8C.6 Return original cancellation metadata
    # ----------------------------------------------

    return metadata

# --------------------------------------------------
# 9. Authoritative cancellation policy acceptance
# --------------------------------------------------

def accept_cancellation_policy(
    *,
    request: dict[str, Any],
    membership: CreationMembership,
    authenticated_device_id: str,
    submission: SubmissionContext,
    eligibility: CancellationEligibility,
    cancelled_at: str,
    dependencies: CancellationDependencies,
    connection: sqlite3.Connection,
    precise_accepted_at: datetime | None = None,
) -> str:
    """
    Persist the accepted cancellation policy decision
    using the original validated eligibility result.

    Preserve the original submission ID and received
    timestamp separately from the acceptance timestamp.

    Transaction ownership remains with the caller.
    """

    require_transaction(connection)

    # ----------------------------------------------
    # 9.1 Validate original submission context
    # ----------------------------------------------

    if not isinstance(
        submission,
        SubmissionContext,
    ):
        raise LifecycleIntegrityError(
            "Invalid cancellation submission context."
        )

    # ----------------------------------------------
    # 9.2 Revalidate original eligibility result
    # ----------------------------------------------

    validate_cancellation_eligibility_result(
        eligibility=eligibility,
        request=request,
        membership=membership,
        authenticated_device_id=authenticated_device_id,
        submission=submission,
    )

    # ----------------------------------------------
    # 9.3 Refuse ineligible policy evaluations
    # ----------------------------------------------

    if not eligibility.eligible:
        raise LifecycleForbiddenError(
            "Cancellation policy eligibility was refused."
        )

    # ----------------------------------------------
    # 9.4 Validate captured cancellation timestamp
    # ----------------------------------------------

    timestamp_format = "%Y-%m-%dT%H:%M:%SZ"

    try:

        parsed = datetime.strptime(
            cancelled_at,
            timestamp_format,
        )

        if (
            parsed.strftime(timestamp_format)
            != cancelled_at
        ):
            raise ValueError(
                "Non-canonical cancellation timestamp."
            )

        accepted_at = parsed.replace(
            tzinfo=timezone.utc
        )

        validate_submission_timestamp(
            accepted_at
        )

    except (TypeError, ValueError) as exc:
        raise LifecycleIntegrityError(
            "Invalid authoritative cancellation timestamp."
        ) from exc

    if precise_accepted_at is not None:
        if (
            not isinstance(precise_accepted_at, datetime)
            or precise_accepted_at.utcoffset() is None
        ):
            raise LifecycleIntegrityError(
                "Invalid precise acceptance timestamp."
            )

        precise_accepted_at = precise_accepted_at.astimezone(
            timezone.utc
        )

        if precise_accepted_at.replace(
            microsecond=0
        ) != accepted_at:
            raise LifecycleIntegrityError(
                "Cancellation acceptance timestamp mismatch."
            )

        accepted_at = precise_accepted_at

    # ----------------------------------------------
    # 9.5 Validate submission and acceptance ordering
    # ----------------------------------------------

    if accepted_at < submission.received_at:
        raise LifecycleIntegrityError(
            "Cancellation acceptance precedes "
            "original submission."
        )

    # ----------------------------------------------
    # 9.6 Persist accepted policy decision
    # ----------------------------------------------

    policy_decision_id = dependencies.policy_acceptance(
        submission_id=submission.submission_id,
        received_at=submission.received_at,
        accepted_at=accepted_at,
        eligibility=eligibility,
        request_id=request["requestId"],
        connection=connection,
    )

    # ----------------------------------------------
    # 9.7 Validate authoritative policy decision ID
    # ----------------------------------------------

    if (
        not isinstance(policy_decision_id, str)
        or not policy_decision_id.strip()
    ):
        raise LifecycleDependencyError(
            "Invalid cancellation policy decision ID."
        )

    return policy_decision_id


# --------------------------------------------------
# 10. Cancellation metadata construction
# --------------------------------------------------

def build_cancellation_metadata(
    *,
    request: dict[str, Any],
    cancelled_at: str,
    policy_decision_id: str,
    connection: sqlite3.Connection,
) -> RequestCancellation:
    """
    Construct immutable cancellation metadata from
    authoritative backend values.

    The caller must already have validated:

    - Authenticated requester ownership.
    - Authoritative request and challenge binding.
    - Cancellation lifecycle conditions.
    - Absence of authoritative finalisation.
    - Cancellation policy eligibility.
    - Authoritative cancellation timestamp.
    - Accepted cancellation policy decision.

    This function does not read the lifecycle clock,
    generate identifiers, persist records or manage
    the supplied transaction.
    """

    require_transaction(connection)

    # ----------------------------------------------
    # 10.1 Validate authoritative request record
    # ----------------------------------------------

    if not isinstance(request, dict):

        raise LifecycleIntegrityError(
            "Invalid authoritative request record."
        )

    request_id = request.get("requestId")

    requester_id = request.get("requesterId")

    if (
        not isinstance(request_id, str)
        or not request_id.strip()
    ):

        raise LifecycleIntegrityError(
            "Invalid authoritative request ID."
        )

    if (
        not isinstance(requester_id, str)
        or not requester_id.strip()
    ):

        raise LifecycleIntegrityError(
            "Invalid authoritative requester ID."
        )

    # ----------------------------------------------
    # 10.2 Validate accepted policy decision ID
    # ----------------------------------------------

    if (
        not isinstance(policy_decision_id, str)
        or not policy_decision_id.strip()
    ):

        raise LifecycleDependencyError(
            "Invalid cancellation policy decision ID."
        )

    # ----------------------------------------------
    # 10.3 Construct immutable cancellation metadata
    # ----------------------------------------------

    try:

        metadata = RequestCancellation(
            requestId=request_id,
            cancelledAt=cancelled_at,
            cancelledBy=requester_id,
            cancellationPolicyDecisionId=(
                policy_decision_id
            ),
        )

    except ValidationError as exc:

        raise LifecycleIntegrityError(
            "Invalid authoritative cancellation metadata."
        ) from exc

    # ----------------------------------------------
    # 10.4 Return validated metadata
    # ----------------------------------------------

    return metadata



# --------------------------------------------------
# 11. Eligible cancellation persistence
# --------------------------------------------------

def persist_eligible_cancellation(
    *,
    request: dict[str, Any],
    challenge: dict[str, Any],
    membership: CreationMembership,
    authenticated_device_id: str,
    submission: SubmissionContext,
    eligibility: CancellationEligibility,
    dependencies: CancellationDependencies,
    connection: sqlite3.Connection,
) -> RequestCancellation:
    """
    Persist an eligible cancellation within an
    existing caller-owned transaction.

    The original submission context and authoritative
    eligibility result must remain unchanged.

    Transaction ownership belongs to the caller.
    """

    require_transaction(connection)

    # ----------------------------------------------
    # 11.1 Revalidate authoritative eligibility
    # ----------------------------------------------

    validated_eligibility = (
        validate_cancellation_eligibility_result(
            eligibility=eligibility,
            request=request,
            membership=membership,
            authenticated_device_id=(
                authenticated_device_id
            ),
            submission=submission,
        )
    )

    if not validated_eligibility.eligible:

        raise LifecycleForbiddenError(
            "Cancellation policy eligibility was refused."
        )

    # ----------------------------------------------
    # 11.2 Validate cancellation lifecycle
    # ----------------------------------------------

    validate_cancellation_lifecycle(
        request=request,
        challenge=challenge,
        connection=connection,
    )

    # ----------------------------------------------
    # 11.3 Validate absence of finalisation
    # ----------------------------------------------

    validate_cancellation_finalisation(
        request=request,
        dependencies=dependencies,
        connection=connection,
    )

    # ----------------------------------------------
    # 11.4 Capture authoritative cancellation time
    # ----------------------------------------------

    precise_accepted_at = None

    if dependencies.acceptance_clock is not None:
        precise_accepted_at = dependencies.acceptance_clock()

        if (
            not isinstance(precise_accepted_at, datetime)
            or precise_accepted_at.utcoffset() is None
        ):
            raise LifecycleDependencyError(
                "Invalid authoritative acceptance clock."
            )

        precise_accepted_at = precise_accepted_at.astimezone(
            timezone.utc
        )

    cancelled_at = capture_cancellation_timestamp(
        challenge=challenge,
        connection=connection,
        captured_at=precise_accepted_at,
    )

    # ----------------------------------------------
    # 11.5 Persist accepted policy decision
    # ----------------------------------------------

    policy_decision_id = accept_cancellation_policy(
        request=request,
        membership=membership,
        authenticated_device_id=(
            authenticated_device_id
        ),
        submission=submission,
        eligibility=validated_eligibility,
        cancelled_at=cancelled_at,
        dependencies=dependencies,
        connection=connection,
        precise_accepted_at=precise_accepted_at,
    )

    # ----------------------------------------------
    # 11.6 Construct cancellation metadata
    # ----------------------------------------------

    metadata = build_cancellation_metadata(
        request=request,
        cancelled_at=cancelled_at,
        policy_decision_id=policy_decision_id,
        connection=connection,
    )

    # ----------------------------------------------
    # 11.7 Persist cancellation and lifecycle states
    # ----------------------------------------------

    stored = persist_request_cancellation(
        metadata,
        connection=connection,
    )

    # ----------------------------------------------
    # 11.8 Validate persistence result
    # ----------------------------------------------

    if not isinstance(stored, RequestCancellation):

        raise LifecycleDependencyError(
            "Invalid cancellation persistence result."
        )

    if stored != metadata:

        raise LifecycleIntegrityError(
            "Persisted cancellation metadata mismatch."
        )

    require_transaction(connection)

    # The caller must commit before returning a
    # successful public cancellation response.

    return stored



# --------------------------------------------------
# 12. Public cancellation service entry point
# --------------------------------------------------

def cancel_request(
    *,
    request_id: str,
    authenticated_requester_id: str,
    authenticated_device_id: str,
    submission: SubmissionContext,
    dependencies: CancellationDependencies,
) -> RequestCancellation:

    """
    Execute or resolve request cancellation atomically.

    Preserve the original authoritative submission
    context throughout processing.

    New HTTP cancellation retries return previously
    committed metadata after authoritative validation.

    Original accepted submission retries require
    authoritative persisted record validation.

    Ordinary policy refusals are audited only after
    the cancellation transaction has been released.

    Successful cancellation results are returned
    only after commit.
    """

    # ----------------------------------------------
    # 12.1 Validate authenticated identity
    # ----------------------------------------------

    validate_cancellation_identity(
        authenticated_requester_id=(
            authenticated_requester_id
        ),
        authenticated_device_id=(
            authenticated_device_id
        ),
    )

    # ----------------------------------------------
    # 12.2 Validate original submission context
    # ----------------------------------------------

    if not isinstance(
        submission,
        SubmissionContext,
    ):

        raise LifecycleIntegrityError(
            "Invalid cancellation submission context."
        )

    try:

        validate_submission_id(
            submission.submission_id
        )

        validate_submission_timestamp(
            submission.received_at
        )

    except (TypeError, ValueError) as exc:

        raise LifecycleIntegrityError(
            "Invalid cancellation submission context."
        ) from exc

    # ----------------------------------------------
    # 12.3 Validate request identifier
    # ----------------------------------------------

    if (
        not isinstance(request_id, str)
        or not request_id.strip()
    ):

        raise LifecycleIntegrityError(
            "Invalid cancellation request ID."
        )

    # ----------------------------------------------
    # 12.4 Open atomic cancellation transaction
    # ----------------------------------------------

    try:

        with cancellation_transaction(
            dependencies.connection_factory
        ) as connection:

            # --------------------------------------
            # 12.5 Load authoritative context
            # --------------------------------------

            request, challenge, membership = (
                load_cancellation_context(
                    request_id=request_id,
                    authenticated_requester_id=(
                        authenticated_requester_id
                    ),
                    authenticated_device_id=(
                        authenticated_device_id
                    ),
                    dependencies=dependencies,
                    connection=connection,
                )
            )

                        # --------------------------------------
            # 12.6 Check original submission identity
            # --------------------------------------

            accepted_record = lookup_accepted_cancellation_policy(
                submission=submission,
                dependencies=dependencies,
                connection=connection,
            )

            if accepted_record is not None:

                validator = dependencies.accepted_policy_validator

                if not callable(validator):
                    raise LifecycleDependencyError(
                        "Accepted cancellation policy record "
                        "validation is unavailable."
                    )

                metadata = validate_persisted_cancellation_consistency(
                    request=request,
                    challenge=challenge,
                    dependencies=dependencies,
                    connection=connection,
                )

                stored = validator(
                    record=accepted_record,
                    request=request,
                    membership=membership,
                    authenticated_device_id=authenticated_device_id,
                    submission=submission,
                    metadata=metadata,
                )

                if not isinstance(stored, RequestCancellation):
                    raise LifecycleDependencyError(
                        "Invalid accepted cancellation validation result."
                    )

                if stored != metadata:
                    raise LifecycleIntegrityError(
                        "Accepted cancellation metadata mismatch."
                    )

                require_transaction(connection)

            # --------------------------------------
            # 12.7 Resolve repeated cancellation
            # --------------------------------------

            elif request["status"] == "cancelled":

                stored = resolve_idempotent_cancellation(
                    request=request,
                    challenge=challenge,
                    membership=membership,
                    authenticated_device_id=authenticated_device_id,
                    submission=submission,
                    dependencies=dependencies,
                    connection=connection,
                )

            else:

                # ----------------------------------
                # 12.8 Validate active cancellation
                # ----------------------------------

                validate_cancellation_lifecycle(
                    request=request,
                    challenge=challenge,
                    connection=connection,
                )

                validate_cancellation_finalisation(
                    request=request,
                    dependencies=dependencies,
                    connection=connection,
                )

                # ----------------------------------
                # 12.9 Evaluate authoritative policy
                # ----------------------------------

                eligibility = evaluate_cancellation_eligibility(
                    request=request,
                    membership=membership,
                    authenticated_device_id=authenticated_device_id,
                    submission=submission,
                    dependencies=dependencies,
                    connection=connection,
                )

                if not eligibility.eligible:

                    raise_cancellation_refusal(
                        eligibility=eligibility,
                    )

                # ----------------------------------
                # 12.10 Persist eligible cancellation
                # ----------------------------------

                stored = persist_eligible_cancellation(
                    request=request,
                    challenge=challenge,
                    membership=membership,
                    authenticated_device_id=authenticated_device_id,
                    submission=submission,
                    eligibility=eligibility,
                    dependencies=dependencies,
                    connection=connection,
                )

    # ----------------------------------------------
    # 12.11 Audit ordinary policy refusal
    # ----------------------------------------------

    except _CancellationPolicyRefusal as refusal:

        # The transaction context manager has already
        # completed rollback and connection closure.

        audit_cancellation_refusal(
            refusal=refusal,
            dependencies=dependencies,
        )

        raise LifecycleForbiddenError(
            refusal.eligibility.reason_code
        ) from None

    # ----------------------------------------------
    # 12.12 Return only after successful commit
    # ----------------------------------------------

    return stored


# --------------------------------------------------
# 13. Post-transaction cancellation refusal auditing
# --------------------------------------------------

def audit_cancellation_refusal(
    *,
    refusal: _CancellationPolicyRefusal,
    dependencies: CancellationDependencies,
) -> None:
    """
    Audit an ordinary authoritative cancellation
    policy refusal.

    The caller must invoke this function only after
    the cancellation transaction has rolled back
    and its connection has been closed.

    Preserve the original eligibility object.

    Audit failures must propagate as technical
    dependency failures.
    """

    # ----------------------------------------------
    # 13.1 Validate internal refusal signal
    # ----------------------------------------------

    if not isinstance(
        refusal,
        _CancellationPolicyRefusal,
    ):

        raise LifecycleDependencyError(
            "Invalid cancellation refusal signal."
        )

    eligibility = refusal.eligibility

    if not isinstance(
        eligibility,
        CancellationEligibility,
    ):

        raise LifecycleDependencyError(
            "Invalid cancellation refusal result."
        )

    if eligibility.eligible is not False:

        raise LifecycleIntegrityError(
            "Only ineligible cancellation results "
            "may be audited as refusals."
        )

    # ----------------------------------------------
    # 13.2 Prevent auditing known non-refusal results
    # ----------------------------------------------

    reason_code = eligibility.reason_code

    if (
        not isinstance(reason_code, str)
        or not reason_code.strip()
    ):

        raise LifecycleDependencyError(
            "Invalid cancellation refusal reason."
        )

    if (
        reason_code
        in CANCELLATION_DEPENDENCY_FAILURE_REASONS

        or reason_code
        in CANCELLATION_POLICY_CONFLICT_REASONS

        or reason_code
        == CANCELLATION_IDEMPOTENCY_REASON

        or reason_code
        == CANCELLATION_SUCCESS_REASON
    ):

        raise LifecycleIntegrityError(
            "Cancellation result must not be "
            "audited as an ordinary policy refusal."
        )

    if eligibility.authoritative_result is None:

        raise LifecycleDependencyError(
            "Original authoritative eligibility "
            "result is missing."
        )

    if reason_code not in CANCELLATION_ORDINARY_REFUSAL_REASONS:

        raise LifecycleDependencyError(
            "Unrecognised cancellation refusal reason."
        )

    # ----------------------------------------------
    # 13.3 Invoke authoritative refusal audit
    # ----------------------------------------------

    try:

        dependencies.refusal_audit(
            eligibility=eligibility,
        )

    except Exception as exc:

        raise LifecycleDependencyError(
            "Cancellation refusal auditing failed."
        ) from exc
