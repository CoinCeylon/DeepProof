
"""DeepProof - Request Status and Early Corroboration.

Owner: Person 2
Reference: Integration Specification v5.4
"""

import sqlite3

from request_management.app.models.request import (
    MAX_SAFE_INTEGER,
)

from request_management.app.models.request_api import (
    WaitingStatusResponse,
    EarlyCorroborationResponse,
)

from request_management.app.services.receipt_consistency_service import (
    FINAL_OUTCOME_REASONS,
)

from request_management.app.services.request_api_dependencies import (
    RequestStatusDependencies,
    AcceptedCorroboration,
    RequestPolicySnapshot,
    AuthoritativeOutcome,
    RequestFinalisationRequired,
)

from request_management.app.services.request_creation_dependencies import (
    CreationDependencyError,
    creation_transaction,
)

from request_management.app.services.request_query_service import (
    query_transaction,
    require_identity,
    is_active_member,
    QueryNotFoundError,
    QueryIntegrityError,
)

from request_management.app.services.request_lifecycle_service import (
    get_waiting_timing_status,
    request_early_corroboration,
    has_accepted_direct_decision,
)

from request_management.app.repositories.request_repository import (
    get_request,
)

from request_management.app.services.cancellation_service import (
    validate_existing_cancellation_metadata,
)

from request_management.app.services.request_lifecycle_service import (
    load_lifecycle_context,
)


# --------------------------------------------------
# 1. Authorised request retrieval
# --------------------------------------------------

def load_owned_request(
    *,
    request_id: str,
    authenticated_user_id: str,
    dependencies: RequestStatusDependencies,
    connection: sqlite3.Connection,
) -> dict:

    require_identity(
        authenticated_user_id
    )

    request = get_request(
        request_id,
        connection=connection,
    )

    if (
        request is None
        or request["requesterId"]
        != authenticated_user_id
    ):

        raise QueryNotFoundError(
            "Request not found."
        )

    if not is_active_member(
        dependencies=dependencies.query_dependencies,
        user_id=authenticated_user_id,
        circle_id=request["circleId"],
        connection=connection,
    ):

        raise QueryNotFoundError(
            "Request not found."
        )

    return request


# --------------------------------------------------
# 2. Original policy snapshot
# --------------------------------------------------

def resolve_original_policy(
    *,
    request: dict,
    dependencies: RequestStatusDependencies,
    connection: sqlite3.Connection,
) -> RequestPolicySnapshot:

    snapshot = dependencies.policy_snapshot_lookup(
        circle_id=request["circleId"],
        policy_version=request["policyVersion"],
        connection=connection,
    )

    if not isinstance(
        snapshot,
        RequestPolicySnapshot,
    ):

        raise CreationDependencyError(
            "Original policy snapshot unavailable."
        )

    if (
        type(snapshot.policy_version) is not int
        or snapshot.policy_version
        != request["policyVersion"]
    ):

        raise QueryIntegrityError(
            "Original policy version mismatch."
        )

    if (
        type(snapshot.required_corroborations)
        is not int
        or not (
            1
            <= snapshot.required_corroborations
            <= MAX_SAFE_INTEGER
        )
    ):

        raise CreationDependencyError(
            "Invalid corroboration threshold."
        )

    if (
        type(snapshot.early_corroboration_allowed)
        is not bool
    ):

        raise CreationDependencyError(
            "Invalid early corroboration permission."
        )

    return snapshot


# --------------------------------------------------
# 3. Distinct accepted corroboration counts
# --------------------------------------------------

def calculate_accepted_counts(
    records: list[AcceptedCorroboration],
) -> dict[str, int]:

    if not isinstance(records, list):

        raise CreationDependencyError(
            "Accepted corroboration records unavailable."
        )

    distinct_members = {}

    for record in records:

        if not isinstance(
            record,
            AcceptedCorroboration,
        ):

            raise CreationDependencyError(
                "Invalid accepted corroboration record."
            )

        if (
            not isinstance(record.member_id, str)
            or not record.member_id.strip()
        ):

            raise CreationDependencyError(
                "Invalid corroborator membership ID."
            )

        if record.response not in (
            "SUPPORTS_REQUEST",
            "RAISES_CONCERN",
        ):

            raise CreationDependencyError(
                "Invalid accepted corroboration response."
            )

        existing = distinct_members.get(
            record.member_id
        )

        if (
            existing is not None
            and existing != record.response
        ):

            raise QueryIntegrityError(
                "Conflicting accepted responses "
                "for the same membership."
            )

        distinct_members[
            record.member_id
        ] = record.response

    supporting_count = sum(
        response == "SUPPORTS_REQUEST"
        for response in distinct_members.values()
    )

    concern_count = sum(
        response == "RAISES_CONCERN"
        for response in distinct_members.values()
    )

    return {
        "corroborationCount": len(
            distinct_members
        ),
        "supportingCount": supporting_count,
        "concernCount": concern_count,
    }


# --------------------------------------------------
# 4. Authoritative outcome retrieval
# --------------------------------------------------

def resolve_authoritative_outcome(
    *,
    request: dict,
    dependencies: RequestStatusDependencies,
    connection: sqlite3.Connection,
) -> AuthoritativeOutcome:

    result = dependencies.outcome_lookup(
        request_id=request["requestId"],
        connection=connection,
    )

    if not isinstance(
        result,
        AuthoritativeOutcome,
    ):

        raise CreationDependencyError(
            "Authoritative outcome unavailable."
        )

    if (
        result.request_id != request["requestId"]
        or result.request_hash != request["requestHash"]
        or type(result.policy_version) is not int
        or result.policy_version
        != request["policyVersion"]
    ):

        raise QueryIntegrityError(
            "Outcome binding mismatch."
        )

    if type(result.is_final) is not bool:

        raise CreationDependencyError(
            "Invalid finalisation status."
        )

    if result.outcome not in (
        "DIRECTLY_AUTHORISED",
        "REJECTED",
        "CORROBORATED_NOT_AUTHORISED",
        "UNVERIFIED",
    ):

        raise CreationDependencyError(
            "Invalid authoritative outcome."
        )

    if (
        not isinstance(result.reason_code, str)
        or not result.reason_code.strip()
    ):

        raise CreationDependencyError(
            "Invalid authoritative reason code."
        )


    if result.is_final:

        allowed_reasons = FINAL_OUTCOME_REASONS.get(
            result.outcome,
            frozenset(),
        )

        if result.reason_code not in allowed_reasons:

            raise QueryIntegrityError(
                "Final outcome reason mismatch."
            )

    else:

        if (
            result.outcome != "UNVERIFIED"
            or result.reason_code
            != "AWAITING_RESPONSES"
        ):

            raise QueryIntegrityError(
                "Invalid provisional outcome."
            )


    if request["status"] == "confirmed":

        if (
            not result.is_final
            or result.outcome
            != "DIRECTLY_AUTHORISED"
            or result.reason_code
            != "SENDER_CONFIRMED"
        ):

            raise QueryIntegrityError(
                "Confirmed request outcome mismatch."
            )

    elif request["status"] == "rejected":

        if (
            not result.is_final
            or result.outcome != "REJECTED"
            or result.reason_code
            != "SENDER_REJECTED"
        ):

            raise QueryIntegrityError(
                "Rejected request outcome mismatch."
            )

    elif request["status"] in (
        "created",
        "delivered",
    ):

        if result.is_final:

            raise QueryIntegrityError(
                "Active request has an unexpected "
                "final outcome."
            )

    elif request["status"] == "expired":

        if result.outcome in (
            "DIRECTLY_AUTHORISED",
            "REJECTED",
        ):

            raise QueryIntegrityError(
                "Expired request has an invalid "
                "direct outcome."
            )

    return result


# --------------------------------------------------
# Validate persisted cancelled status
# --------------------------------------------------

def validate_cancelled_status(
    *,
    request: dict,
    dependencies: RequestStatusDependencies,
    connection: sqlite3.Connection,
) -> dict:

    """
    Validate a committed cancellation before
    exposing its terminal status.

    This operation is read-only and uses the
    existing caller-managed query transaction.
    """

    # 1. Require an active transaction.

    if not connection.in_transaction:

        raise QueryIntegrityError(
            "Cancellation status requires "
            "an active query transaction."
        )

    # 2. Retrieve authoritative lifecycle context.

    stored_request, challenge = load_lifecycle_context(
        request["requestId"],
        connection=connection,
    )

    if (
        stored_request != request
        or stored_request["status"] != "cancelled"
        or challenge["state"] != "cancelled"
    ):

        raise QueryIntegrityError(
            "Invalid persisted cancellation lifecycle."
        )

    # 3. Validate original cancellation metadata.

    metadata = validate_existing_cancellation_metadata(
        request=stored_request,
        challenge=challenge,
        connection=connection,
    )

    # 4. Require authoritative finalisation lookup.

    lookup = dependencies.cancellation_finalisation_lookup

    if not callable(lookup):

        raise CreationDependencyError(
            "Authoritative cancellation finalisation "
            "lookup is unavailable."
        )

    # 5. Cancellation and finalisation must not coexist.

    finalisation = lookup(
        request_id=request["requestId"],
        connection=connection,
    )

    if finalisation is not None:

        raise QueryIntegrityError(
            "Cancelled request contains a "
            "contradictory finalisation record."
        )

    # 6. Confirm transaction ownership was preserved.

    if not connection.in_transaction:

        raise QueryIntegrityError(
            "Cancellation status query transaction "
            "was terminated unexpectedly."
        )

    return metadata.model_dump(
        include={
            "requestId",
            "cancelledAt",
            "cancelledBy",
            "cancellationPolicyDecisionId",
        }
    )




# --------------------------------------------------
# 5. Waiting status
# --------------------------------------------------


def resolve_action_permissions(
    *,
    request: dict,
    timing: dict,
    snapshot: RequestPolicySnapshot,
    outcome: AuthoritativeOutcome,
    dependencies: RequestStatusDependencies,
    connection: sqlite3.Connection,
) -> tuple[bool, bool]:
    """Return advisory action permissions without accepting mutations."""

    denied = (False, False)

    if not connection.in_transaction:
        raise QueryIntegrityError(
            "Action permissions require an active query transaction."
        )

    if (
        request["status"] != "delivered"
        or timing["requestStatus"] != "delivered"
        or timing["challengeState"] != "issued"
        or outcome.is_final is not False
        or outcome.outcome != "UNVERIFIED"
        or outcome.reason_code != "AWAITING_RESPONSES"
        or timing["serverTime"] >= timing["expiresAt"]
    ):
        return denied

    stored_request, challenge = load_lifecycle_context(
        request["requestId"],
        connection=connection,
    )

    if (
        stored_request != request
        or challenge["state"] != "issued"
        or timing["serverTime"] < challenge["issuedAt"]
        or challenge["expiresAt"] != timing["expiresAt"]
    ):
        return denied

    if has_accepted_direct_decision(
        request["requestId"],
        connection=connection,
    ):
        return denied

    finalisation_lookup = dependencies.cancellation_finalisation_lookup

    if not callable(finalisation_lookup):
        return denied

    if finalisation_lookup(
        request_id=request["requestId"],
        connection=connection,
    ) is not None:
        return denied

    can_cancel = False
    permission_lookup = dependencies.cancellation_permission_lookup

    if callable(permission_lookup):
        permission = permission_lookup(
            request=request,
            connection=connection,
        )

        can_cancel = permission is True

    can_request_early = (
        snapshot.early_corroboration_allowed is True
        and timing["corroborationAvailable"] is False
        and timing["earlyCorroborationRequestedAt"] is None
        and timing["serverTime"] < timing["corroborationAvailableAt"]
    )

    if not connection.in_transaction:
        raise QueryIntegrityError(
            "Action permission evaluation terminated the query transaction."
        )

    return can_cancel, can_request_early


def _retrieve_waiting_status_once(
    *,
    request_id: str,
    authenticated_user_id: str,
    dependencies: RequestStatusDependencies,
) -> WaitingStatusResponse:

    with query_transaction(
        dependencies.query_dependencies
    ) as connection:

        # 5.1 Retrieve authorised request.

        request = load_owned_request(
            request_id=request_id,
            authenticated_user_id=authenticated_user_id,
            dependencies=dependencies,
            connection=connection,
        )

        # 5.2 Retrieve authoritative lifecycle timing.

        timing = get_waiting_timing_status(
            request_id=request_id,
            connection=connection,
        )

        # 5.3 Resolve original policy snapshot.

        snapshot = resolve_original_policy(
            request=request,
            dependencies=dependencies,
            connection=connection,
        )

        # 5.4 Retrieve accepted corroboration records.

        accepted_records = (
            dependencies.accepted_corroborations_lookup(
                request_id=request_id,
                connection=connection,
            )
        )

        counts = calculate_accepted_counts(
            accepted_records
        )

        # 5.5 Handle terminal cancellation.

        # Cancellation is a terminal lifecycle state,
        # not a verification outcome.

        if request["status"] == "cancelled":

            if (
                timing["requestStatus"] != "cancelled"
                or timing["challengeState"] != "cancelled"
                or timing["corroborationAvailable"] is not False
            ):

                raise QueryIntegrityError(
                    "Invalid cancelled lifecycle timing."
                )

            cancellation = validate_cancelled_status(
                request=request,
                dependencies=dependencies,
                connection=connection,
            )

            return WaitingStatusResponse(
                **timing,
                **counts,
                requiredCorroborations=(
                    snapshot.required_corroborations
                ),
                outcome=None,
                reasonCode="REQUEST_CANCELLED",
                cancellation=cancellation,
                isFinal=True,
            )

        # 5.6 Resolve authoritative verification outcome
        # for all non-cancelled requests.

        outcome = resolve_authoritative_outcome(
            request=request,
            dependencies=dependencies,
            connection=connection,
        )

        # 5.7 Resolve advisory permissions within the same
        # authorised, read-only transaction.

        can_cancel, can_request_early = resolve_action_permissions(
            request=request,
            timing=timing,
            snapshot=snapshot,
            outcome=outcome,
            dependencies=dependencies,
            connection=connection,
        )

        # 5.8 Construct the authoritative status response.

        return WaitingStatusResponse(
            **timing,
            **counts,
            requiredCorroborations=(
                snapshot.required_corroborations
            ),
            outcome=outcome.outcome,
            reasonCode=outcome.reason_code,
            isFinal=outcome.is_final,
            canCancel=can_cancel,
            canRequestEarlyCorroboration=can_request_early,
        )




def retrieve_waiting_status(
    *,
    request_id: str,
    authenticated_user_id: str,
    dependencies: RequestStatusDependencies,
) -> WaitingStatusResponse:
    """Resolve status using committed authoritative outcomes."""

    arguments = {
        "request_id": request_id,
        "authenticated_user_id": authenticated_user_id,
        "dependencies": dependencies,
    }

    try:
        return _retrieve_waiting_status_once(**arguments)

    except RequestFinalisationRequired:
        callback = dependencies.finalisation_callback

        if not callable(callback):
            raise

    # The original query transaction has exited.
    # Finalisation owns a separate write transaction.
    callback(request_id=request_id)

    # Revalidate ownership, membership, policy and outcome
    # using a fresh read transaction.
    return _retrieve_waiting_status_once(**arguments)


# --------------------------------------------------
# 6. Early corroboration
# --------------------------------------------------

def submit_early_corroboration(
    *,
    request_id: str,
    authenticated_user_id: str,
    dependencies: RequestStatusDependencies,
) -> EarlyCorroborationResponse:

    with creation_transaction(
        dependencies.query_dependencies.connection_factory
    ) as connection:

        request = load_owned_request(
            request_id=request_id,
            authenticated_user_id=authenticated_user_id,
            dependencies=dependencies,
            connection=connection,
        )

        snapshot = resolve_original_policy(
            request=request,
            dependencies=dependencies,
            connection=connection,
        )

        result = request_early_corroboration(
            request_id=request_id,
            authenticated_requester_id=(
                authenticated_user_id
            ),
            early_corroboration_allowed=(
                snapshot.early_corroboration_allowed
            ),
            connection=connection,
        )

        response = (
            EarlyCorroborationResponse.model_validate(
                result
            )
        )

    return response
