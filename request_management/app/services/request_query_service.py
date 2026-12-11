
"""DeepProof - Authorised Request and Challenge Retrieval."""

import sqlite3

from collections.abc import Iterator
from contextlib import contextmanager

from request_management.app.models.request_api import (
    RequestSummaryResponse,
    MyRequestsResponse,
    ChallengeSummaryResponse,
    RequestDetailsResponse,
    ChallengeInboxItem,
    ChallengeInboxResponse,
    ChallengeDetailsResponse,
)

from request_management.app.models.request import StoredRequest

from request_management.app.services.request_api_dependencies import (
    RequestQueryDependencies,
)

from request_management.app.services.request_creation_dependencies import (
    CreationMembership,
    CreationDependencyError,
    CreationForbiddenError,
)

from request_management.app.services.lifecycle_clock import (
    lifecycle_now,
)

from request_management.app.repositories.request_repository import (
    get_request,
)

from request_management.app.repositories.challenge_repository import (
    get_challenge,
    get_challenge_for_request,
)


class QueryNotFoundError(LookupError):
    pass


class QueryIntegrityError(ValueError):
    pass



# --------------------------------------------------
# 1. Read transaction
# --------------------------------------------------

@contextmanager
def query_transaction(
    dependencies: RequestQueryDependencies,
) -> Iterator[sqlite3.Connection]:

    connection = dependencies.connection_factory()

    # Reject an existing active transaction without
    # rolling back or closing the caller's connection.

    if connection.in_transaction:

        raise CreationDependencyError(
            "A fresh query connection is required."
        )

    try:

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        connection.execute(
            "PRAGMA query_only = ON"
        )

        connection.execute("BEGIN")

        yield connection

    finally:

        connection.rollback()

        connection.close()



# --------------------------------------------------
# 2. Identity and membership validation
# --------------------------------------------------

def require_identity(value: str) -> None:

    if (
        not isinstance(value, str)
        or not value.strip()
    ):

        raise CreationForbiddenError(
            "Authenticated identity is required."
        )


def is_active_member(
    *,
    dependencies: RequestQueryDependencies,
    user_id: str,
    circle_id: str,
    connection: sqlite3.Connection,
) -> bool:

    membership = dependencies.membership_lookup(
        circle_id=circle_id,
        user_id=user_id,
        connection=connection,
    )

    if membership is None:

        return False

    if not isinstance(
        membership,
        CreationMembership,
    ):

        raise CreationDependencyError(
            "Invalid membership response."
        )

    if (
        membership.user_id != user_id
        or membership.circle_id != circle_id
        or type(membership.active) is not bool
        or not isinstance(
            membership.member_id,
            str,
        )
        or not membership.member_id.strip()
    ):

        raise CreationDependencyError(
            "Malformed membership response."
        )

    return membership.active


# --------------------------------------------------
# 3. Authoritative requester display name
# --------------------------------------------------

def resolve_requester_name(
    *,
    dependencies: RequestQueryDependencies,
    requester_id: str,
    connection: sqlite3.Connection,
) -> str:

    name = dependencies.requester_name_lookup(
        user_id=requester_id,
        connection=connection,
    )

    if (
        not isinstance(name, str)
        or not name.strip()
    ):

        raise CreationDependencyError(
            "Requester display name unavailable."
        )

    return name


# --------------------------------------------------
# 4. Actionable challenge validation
# --------------------------------------------------

def is_actionable_challenge(
    *,
    request: dict,
    challenge: dict,
    current_time: str,
) -> bool:

    return (
        request["status"] == "delivered"
        and challenge["state"] == "issued"
        and challenge["issuedAt"] <= current_time
        and current_time < challenge["expiresAt"]
    )


def is_sender_device_eligible(
    *,
    dependencies: RequestQueryDependencies,
    request: dict,
    user_id: str,
    device_id: str,
    connection: sqlite3.Connection,
) -> bool:

    eligible = (
        dependencies.sender_device_eligibility_lookup(
            user_id=user_id,
            device_id=device_id,
            circle_id=request["circleId"],
            request_id=request["requestId"],
            policy_version=request["policyVersion"],
            connection=connection,
        )
    )

    if type(eligible) is not bool:

        raise CreationDependencyError(
            "Invalid device eligibility response."
        )

    return eligible


# --------------------------------------------------
# 5. My Requests
# --------------------------------------------------

def list_my_requests(
    *,
    authenticated_user_id: str,
    dependencies: RequestQueryDependencies,
) -> MyRequestsResponse:

    require_identity(
        authenticated_user_id
    )

    results = []

    with query_transaction(
        dependencies
    ) as connection:

        rows = connection.execute(
            """
            SELECT requestId
            FROM requests
            WHERE requesterId = ?
            ORDER BY createdAt DESC, requestId DESC
            """,
            (authenticated_user_id,),
        ).fetchall()

        for row in rows:

            request = get_request(
                row["requestId"],
                connection=connection,
            )

            if request is None:

                raise QueryIntegrityError(
                    "Request record unavailable."
                )

            if (
                request["requesterId"]
                != authenticated_user_id
            ):

                raise QueryIntegrityError(
                    "Unexpected request ownership."
                )

            if not is_active_member(
                dependencies=dependencies,
                user_id=authenticated_user_id,
                circle_id=request["circleId"],
                connection=connection,
            ):

                continue

            summary = RequestSummaryResponse(
                **{
                    field: request[field]
                    for field in (
                        RequestSummaryResponse.model_fields
                    )
                }
            )

            results.append(summary)

    return MyRequestsResponse(
        requests=results
    )


# --------------------------------------------------
# 6. Request details
# --------------------------------------------------

def retrieve_request_details(
    *,
    request_id: str,
    authenticated_user_id: str,
    dependencies: RequestQueryDependencies,
) -> RequestDetailsResponse:

    require_identity(
        authenticated_user_id
    )

    with query_transaction(
        dependencies
    ) as connection:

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
            dependencies=dependencies,
            user_id=authenticated_user_id,
            circle_id=request["circleId"],
            connection=connection,
        ):

            raise QueryNotFoundError(
                "Request not found."
            )

        challenge = get_challenge_for_request(
            request_id,
            connection=connection,
        )

        if challenge is None:

            raise QueryIntegrityError(
                "Associated challenge unavailable."
            )

        cancellation = None

        if (
            request["status"] == "cancelled"
            or challenge["state"] == "cancelled"
        ):
            if (
                request["status"] != "cancelled"
                or challenge["state"] != "cancelled"
            ):
                raise QueryIntegrityError(
                    "Inconsistent cancellation lifecycle."
                )

            from request_management.app.services.cancellation_service import (
                validate_existing_cancellation_metadata,
            )

            metadata = validate_existing_cancellation_metadata(
                request=request,
                challenge=challenge,
                connection=connection,
            )

            # The validator returns a RequestCancellation
            # Pydantic model, not a dictionary.
            cancellation = metadata.model_dump(
                include={
                    "requestId",
                    "cancelledAt",
                    "cancelledBy",
                    "cancellationPolicyDecisionId",
                }
            )

            if not connection.in_transaction:
                raise QueryIntegrityError(
                    "Cancellation query transaction terminated."
                )

        return RequestDetailsResponse(
            cancellation=cancellation,
            request=StoredRequest.model_validate(
                request
            ),
            challenge=ChallengeSummaryResponse(
                **{
                    field: challenge[field]
                    for field in (
                        ChallengeSummaryResponse.model_fields
                    )
                }
            ),
        )


# --------------------------------------------------
# 7. Pending challenge inbox
# --------------------------------------------------

def list_pending_challenges(
    *,
    authenticated_user_id: str,
    authenticated_device_id: str,
    dependencies: RequestQueryDependencies,
) -> ChallengeInboxResponse:

    require_identity(
        authenticated_user_id
    )

    require_identity(
        authenticated_device_id
    )

    results = []

    with query_transaction(
        dependencies
    ) as connection:

        current_time = lifecycle_now()

        rows = connection.execute(
            """
            SELECT challengeId
            FROM challenges
            WHERE expectedSenderId = ?
              AND state = 'issued'
              AND issuedAt <= ?
              AND expiresAt > ?
            ORDER BY issuedAt DESC, challengeId DESC
            """,
            (
                authenticated_user_id,
                current_time,
                current_time,
            ),
        ).fetchall()

        for row in rows:

            challenge = get_challenge(
                row["challengeId"],
                connection=connection,
            )

            if challenge is None:

                raise QueryIntegrityError(
                    "Challenge record unavailable."
                )

            request = get_request(
                challenge["requestId"],
                connection=connection,
            )

            if request is None:

                raise QueryIntegrityError(
                    "Associated request unavailable."
                )

            if (
                request["expectedSenderId"]
                != authenticated_user_id
            ):

                raise QueryIntegrityError(
                    "Unexpected challenge ownership."
                )

            if not is_actionable_challenge(
                request=request,
                challenge=challenge,
                current_time=current_time,
            ):

                continue

            if not is_active_member(
                dependencies=dependencies,
                user_id=authenticated_user_id,
                circle_id=request["circleId"],
                connection=connection,
            ):

                continue

            if not is_sender_device_eligible(
                dependencies=dependencies,
                request=request,
                user_id=authenticated_user_id,
                device_id=authenticated_device_id,
                connection=connection,
            ):

                continue

            requester_name = resolve_requester_name(
                dependencies=dependencies,
                requester_id=request["requesterId"],
                connection=connection,
            )

            results.append(
                ChallengeInboxItem(
                    requestId=request["requestId"],
                    challengeId=challenge["challengeId"],
                    requesterId=request["requesterId"],
                    requesterName=requester_name,
                    requestType=request["requestType"],
                    amountMinor=request["amountMinor"],
                    currency=request["currency"],
                    issuedAt=challenge["issuedAt"],
                    expiresAt=challenge["expiresAt"],
                    state=challenge["state"],
                    policyVersion=request["policyVersion"],
                )
            )

    return ChallengeInboxResponse(
        challenges=results
    )


# --------------------------------------------------
# 8. Authorised challenge details
# --------------------------------------------------

def retrieve_challenge_details(
    *,
    challenge_id: str,
    authenticated_user_id: str,
    authenticated_device_id: str,
    dependencies: RequestQueryDependencies,
) -> ChallengeDetailsResponse:

    require_identity(
        authenticated_user_id
    )

    require_identity(
        authenticated_device_id
    )

    with query_transaction(
        dependencies
    ) as connection:

        challenge = get_challenge(
            challenge_id,
            connection=connection,
        )

        if (
            challenge is None
            or challenge["expectedSenderId"]
            != authenticated_user_id
        ):

            raise QueryNotFoundError(
                "Challenge not found."
            )

        request = get_request(
            challenge["requestId"],
            connection=connection,
        )

        if request is None:

            raise QueryIntegrityError(
                "Associated request unavailable."
            )

        if (
            request["expectedSenderId"]
            != authenticated_user_id
        ):

            raise QueryNotFoundError(
                "Challenge not found."
            )

        if not is_active_member(
            dependencies=dependencies,
            user_id=authenticated_user_id,
            circle_id=request["circleId"],
            connection=connection,
        ):

            raise QueryNotFoundError(
                "Challenge not found."
            )

        if not is_sender_device_eligible(
            dependencies=dependencies,
            request=request,
            user_id=authenticated_user_id,
            device_id=authenticated_device_id,
            connection=connection,
        ):

            raise QueryNotFoundError(
                "Challenge not found."
            )

        if not is_actionable_challenge(
            request=request,
            challenge=challenge,
            current_time=lifecycle_now(),
        ):

            raise QueryNotFoundError(
                "Challenge not found."
            )

        requester_name = resolve_requester_name(
            dependencies=dependencies,
            requester_id=request["requesterId"],
            connection=connection,
        )

        return ChallengeDetailsResponse(
            requestId=request["requestId"],
            challengeId=challenge["challengeId"],
            requesterId=request["requesterId"],
            requesterName=requester_name,
            expectedSenderId=request["expectedSenderId"],
            requestType=request["requestType"],
            channel=request["channel"],
            description=request["description"],
            amountMinor=request["amountMinor"],
            currency=request["currency"],
            recipientName=request["recipientName"],
            destinationAccount=request["destinationAccount"],
            requestHash=request["requestHash"],
            issuedAt=challenge["issuedAt"],
            expiresAt=challenge["expiresAt"],
            state=challenge["state"],
            policyVersion=request["policyVersion"],
        )
