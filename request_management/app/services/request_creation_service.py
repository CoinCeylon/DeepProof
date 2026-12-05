"""DeepProof - Atomic Request Creation Service.

Owner: Person 2
Independent preparation for team integration.
"""

import sqlite3

from collections.abc import Callable
from typing import Any, TypeVar

PreparedResponse = TypeVar("PreparedResponse")

from request_management.app.models.request import (
    CreateRequestInput,
    MAX_SAFE_INTEGER,
)

from request_management.app.services.request_creation_dependencies import (
    CreationDependencies,
    CreationMembership,
    CreationEligibility,
    CreationDependencyError,
    CreationForbiddenError,
    CreationConflictError,
    creation_transaction,
)

from request_management.app.services.request_validation_service import (
    validate_request_business_rules,
)

from request_management.app.services.canonical_request_service import (
    build_canonical_request,
)

from request_management.app.services.request_locking_service import (
    lock_request,
)

from request_management.app.services.challenge_service import (
    build_challenge,
)

from request_management.app.services.lifecycle_clock import (
    lifecycle_now,
)

from request_management.app.repositories.request_repository import (
    insert_request,
    get_request,
    update_request_status,
)

from request_management.app.repositories.challenge_repository import (
    insert_challenge,
    get_challenge,
)


# --------------------------------------------------
# 1. Authoritative membership resolution
# --------------------------------------------------

def resolve_active_membership(
    *,
    dependencies: CreationDependencies,
    circle_id: str,
    user_id: str,
    connection: sqlite3.Connection | None,
) -> CreationMembership:

    membership = dependencies.membership_lookup(
        circle_id=circle_id,
        user_id=user_id,
        connection=connection,
    )

    if membership is None:

        raise CreationForbiddenError(
            "User is not a member of this circle."
        )

    if not isinstance(
        membership,
        CreationMembership,
    ):

        raise CreationDependencyError(
            "Invalid membership dependency response."
        )

    if (
        membership.user_id != user_id
        or membership.circle_id != circle_id
        or not isinstance(
            membership.member_id,
            str,
        )
        or not membership.member_id.strip()
        or type(membership.active) is not bool
    ):

        raise CreationDependencyError(
            "Membership response does not match "
            "the requested identity and circle."
        )

    if not membership.active:

        raise CreationForbiddenError(
            "Circle membership is not active."
        )

    return membership


# --------------------------------------------------
# 2. Expected sender eligibility
# --------------------------------------------------


def evaluate_sender_eligibility(
    *,
    dependencies: CreationDependencies,
    circle_id: str,
    member_id: str,
    requester_id: str,
    policy_version: int | None,
    connection: sqlite3.Connection | None,
) -> CreationEligibility:

    result = dependencies.eligibility_lookup(
        circle_id=circle_id,
        member_id=member_id,
        action="SELECT_EXPECTED_SENDER",
        requester_id=requester_id,
        policy_version=policy_version,
        connection=connection,
    )

    if not isinstance(result, CreationEligibility):

        raise CreationDependencyError(
            "Invalid eligibility dependency response."
        )

    if (
        type(result.eligible) is not bool
        or not isinstance(result.reason_code, str)
        or not result.reason_code.strip()
    ):

        raise CreationDependencyError(
            "Malformed eligibility result."
        )

    if result.policy_version is not None:

        if (
            type(result.policy_version) is not int
            or not (
                1 <= result.policy_version
                <= MAX_SAFE_INTEGER
            )
        ):

            raise CreationDependencyError(
                "Malformed policy version."
            )

    if result.reason_code == "POLICY_VERSION_CHANGED":

        if result.eligible:

            raise CreationDependencyError(
                "Contradictory eligibility result."
            )

        raise CreationConflictError(
            "Applicable policy version changed."
        )

    if result.reason_code in (
        "DEPENDENCY_UNAVAILABLE",
        "VERIFIER_UNAVAILABLE",
        "POLICY_NOT_FOUND",
    ):

        raise CreationDependencyError(
            "Authoritative eligibility is unavailable."
        )

    if (
        policy_version is not None
        and result.policy_version is not None
        and result.policy_version != policy_version
    ):

        raise CreationConflictError(
            "Applicable policy version changed."
        )

    if not result.eligible:

        raise CreationForbiddenError(
            result.reason_code
        )

    if result.policy_version is None:

        raise CreationDependencyError(
            "Successful eligibility requires "
            "a valid policy version."
        )

    return result

# --------------------------------------------------
# 3. Atomic request creation
# --------------------------------------------------

def create_request(
    request: CreateRequestInput,
    *,
    authenticated_requester_id: str,
    dependencies: CreationDependencies,
    prepare_response: Callable[
        [dict[str, Any]], PreparedResponse
    ] | None = None,
) -> dict[str, Any] | PreparedResponse:

    if (
        not isinstance(
            authenticated_requester_id,
            str,
        )
        or not authenticated_requester_id.strip()
    ):

        raise CreationForbiddenError(
            "Authenticated requester is required."
        )

    if not isinstance(
        request,
        CreateRequestInput,
    ):

        raise TypeError(
            "CreateRequestInput is required."
        )

    validated_request = (
        CreateRequestInput.model_validate(
            request.model_dump(mode="python")
        )
    )

    validation_configuration = {
        "allowed_request_types": (
            dependencies.allowed_request_types
        ),
        "supported_currencies": (
            dependencies.supported_currencies
        ),
        "recipient_required_types": (
            dependencies.recipient_required_types
        ),
    }

    # ----------------------------------------------
    # 3.1 Validate request business rules
    # ----------------------------------------------

    validate_request_business_rules(
        validated_request,
        requester_id=authenticated_requester_id,
        **validation_configuration,
    )

    circle_id = validated_request.circleId

    sender_id = validated_request.expectedSenderId

    # ----------------------------------------------
    # 3.2 Initial authoritative membership checks
    # ----------------------------------------------

    initial_requester = resolve_active_membership(
        dependencies=dependencies,
        circle_id=circle_id,
        user_id=authenticated_requester_id,
        connection=None,
    )

    initial_sender = resolve_active_membership(
        dependencies=dependencies,
        circle_id=circle_id,
        user_id=sender_id,
        connection=None,
    )

    # ----------------------------------------------
    # 3.3 Initial eligibility evaluation
    # ----------------------------------------------

    initial_eligibility = evaluate_sender_eligibility(
        dependencies=dependencies,
        circle_id=circle_id,
        member_id=initial_sender.member_id,
        requester_id=authenticated_requester_id,
        policy_version=None,
        connection=None,
    )

    selected_policy_version = (
        initial_eligibility.policy_version
    )

    # ----------------------------------------------
    # 3.4 Begin atomic creation transaction
    # ----------------------------------------------

    with creation_transaction(
        dependencies.connection_factory
    ) as connection:

        if dependencies.session_validator is not None:
            dependencies.session_validator(
                circle_id=circle_id,
                authenticated_user_id=authenticated_requester_id,
                connection=connection,
            )

        # Revalidate authoritative memberships.

        current_requester = (
            resolve_active_membership(
                dependencies=dependencies,
                circle_id=circle_id,
                user_id=authenticated_requester_id,
                connection=connection,
            )
        )

        current_sender = resolve_active_membership(
            dependencies=dependencies,
            circle_id=circle_id,
            user_id=sender_id,
            connection=connection,
        )

        if (
            current_requester.member_id
            != initial_requester.member_id
            or current_sender.member_id
            != initial_sender.member_id
        ):

            raise CreationConflictError(
                "Circle membership changed "
                "during request creation."
            )

        # Revalidate eligibility using the original
        # selected policy version.

        evaluate_sender_eligibility(
            dependencies=dependencies,
            circle_id=circle_id,
            member_id=current_sender.member_id,
            requester_id=authenticated_requester_id,
            policy_version=selected_policy_version,
            connection=connection,
        )

        # Capture the authoritative issuance time.

        created_at = lifecycle_now()

        canonical_request = build_canonical_request(
            validated_request,
            requester_id=authenticated_requester_id,
            policy_version=selected_policy_version,
            created_at=created_at,
            **validation_configuration,
        )

        locked_request = lock_request(
            canonical_request
        )

        challenge = build_challenge(
            locked_request
        )

        if (
            challenge.issuedAt
            != locked_request.createdAt
        ):

            raise CreationConflictError(
                "Request creation and challenge "
                "issuance timestamps differ."
            )

        # Persist both records within the same
        # transaction.

        insert_request(
            locked_request,
            connection=connection,
        )

        insert_challenge(
            challenge,
            connection=connection,
        )

        # Mark request as delivered.

        delivered = update_request_status(
            request_id=locked_request.requestId,
            status="delivered",
            connection=connection,
        )

        if delivered is not True:

            raise CreationConflictError(
                "Request delivery transition refused."
            )

        # Retrieve the authoritative stored records.

        stored_request = get_request(
            locked_request.requestId,
            connection=connection,
        )

        stored_challenge = get_challenge(
            challenge.challengeId,
            connection=connection,
        )

        if (
            stored_request is None
            or stored_challenge is None
        ):

            raise CreationConflictError(
                "Created records could not be retrieved."
            )

        if (
            stored_request["status"] != "delivered"
            or stored_challenge["state"] != "issued"
        ):

            raise CreationConflictError(
                "Unexpected final creation state."
            )

        result = {
            "request": stored_request,
            "challenge": stored_challenge,
        }

        # Prepare and validate the public response
        # before committing the transaction.
        #
        # If preparation fails, the transaction
        # manager rolls back both records.

        prepared_result = (
            prepare_response(result)
            if prepare_response is not None
            else result
        )

        if dependencies.session_validator is not None:
            dependencies.session_validator(
                circle_id=circle_id,
                authenticated_user_id=authenticated_requester_id,
                connection=connection,
            )

    # Return only after successful commit.

    return prepared_result
