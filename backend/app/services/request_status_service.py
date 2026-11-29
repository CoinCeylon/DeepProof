
"""DeepProof - Request Status and Early Corroboration.

Owner: Person 2
Reference: Integration Specification v5.4
"""

import sqlite3

from backend.app.models.request import (
    MAX_SAFE_INTEGER,
)

from backend.app.models.request_api import (
    WaitingStatusResponse,
    EarlyCorroborationResponse,
)

from backend.app.services.request_api_dependencies import (
    RequestStatusDependencies,
    AcceptedCorroboration,
    RequestPolicySnapshot,
    AuthoritativeOutcome,
)

from backend.app.services.request_creation_dependencies import (
    CreationDependencyError,
    creation_transaction,
)

from backend.app.services.request_query_service import (
    query_transaction,
    require_identity,
    is_active_member,
    QueryNotFoundError,
    QueryIntegrityError,
)

from backend.app.services.request_lifecycle_service import (
    get_waiting_timing_status,
    request_early_corroboration,
)

from backend.app.repositories.request_repository import (
    get_request,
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

    if not result.is_final:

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
# 5. Waiting status
# --------------------------------------------------

def retrieve_waiting_status(
    *,
    request_id: str,
    authenticated_user_id: str,
    dependencies: RequestStatusDependencies,
) -> WaitingStatusResponse:

    with query_transaction(
        dependencies.query_dependencies
    ) as connection:

        request = load_owned_request(
            request_id=request_id,
            authenticated_user_id=authenticated_user_id,
            dependencies=dependencies,
            connection=connection,
        )

        timing = get_waiting_timing_status(
            request_id=request_id,
            connection=connection,
        )

        snapshot = resolve_original_policy(
            request=request,
            dependencies=dependencies,
            connection=connection,
        )

        accepted_records = (
            dependencies.accepted_corroborations_lookup(
                request_id=request_id,
                connection=connection,
            )
        )

        counts = calculate_accepted_counts(
            accepted_records
        )

        outcome = resolve_authoritative_outcome(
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
            outcome=outcome.outcome,
            reasonCode=outcome.reason_code,
            isFinal=outcome.is_final,
        )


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
