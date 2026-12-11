"""Read-only authoritative sender challenge history."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException

from app.account_authentication import AccountAuthenticatedIdentity
from app.request_evidence_api import EvidenceNoStoreRoute

from decisions.decision_store import get_accepted_sender_decision
from decisions.finalisation_store import get_finalisation_record

from request_management.app.models.request import (
    StrictRequestModel,
    RequestId,
    NonEmptyString,
    AmountMinor,
    PolicyVersion,
    UTCTimestamp,
)

from request_management.app.models.challenge import ChallengeId

from request_management.app.models.request_api import (
    VerificationOutcome,
)

from request_management.app.repositories.request_repository import (
    get_request,
    get_request_cancellation,
)

from request_management.app.repositories.challenge_repository import (
    get_challenge_for_request,
)

from request_management.app.services.authentication_compatibility import (
    get_authoritative_identity,
)

from request_management.app.services.request_api_dependencies import (
    RequestQueryDependencies,
    get_request_query_dependencies,
)

from request_management.app.services.request_query_service import (
    query_transaction,
    is_active_member,
    resolve_requester_name,
)

from request_management.app.routers.requests import map_query_error


class ChallengeHistoryItem(StrictRequestModel):
    requestId: RequestId
    challengeId: ChallengeId
    requesterName: NonEmptyString
    requestType: NonEmptyString
    amountMinor: AmountMinor | None
    currency: NonEmptyString | None
    issuedAt: UTCTimestamp
    expiresAt: UTCTimestamp
    policyVersion: PolicyVersion

    requestStatus: Literal[
        "confirmed",
        "rejected",
        "expired",
        "cancelled",
    ]

    challengeState: Literal[
        "used",
        "expired",
        "cancelled",
    ]

    senderResponse: Literal[
        "CONFIRMED",
        "REJECTED",
    ] | None

    outcome: VerificationOutcome | None
    reasonCode: NonEmptyString | None
    finalisedAt: UTCTimestamp | None
    cancelledAt: UTCTimestamp | None


class ChallengeHistoryResponse(StrictRequestModel):
    challenges: list[ChallengeHistoryItem]


router = APIRouter(
    prefix="/api/challenges",
    tags=["Challenges"],
    route_class=EvidenceNoStoreRoute,
)


def unavailable():
    return HTTPException(
        status_code=503,
        detail="Challenge history unavailable.",
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/history",
    response_model=ChallengeHistoryResponse,
    summary="Retrieve authoritative sender challenge history",
)
def get_challenge_history(
    identity: Annotated[
        object,
        Depends(get_authoritative_identity),
    ],
    dependencies: Annotated[
        RequestQueryDependencies,
        Depends(get_request_query_dependencies),
    ],
):
    if (
        not isinstance(identity, AccountAuthenticatedIdentity)
        or identity.simulated is not False
    ):
        raise HTTPException(
            status_code=403,
            detail="Account verification access required.",
        )

    try:
        with query_transaction(dependencies) as connection:

            if not is_active_member(
                dependencies=dependencies,
                user_id=identity.user_id,
                circle_id=identity.circle_id,
                connection=connection,
            ):
                raise HTTPException(
                    status_code=403,
                    detail="Account verification access required.",
                )

            rows = connection.execute(
                """
                SELECT requestId
                FROM requests
                WHERE expectedSenderId = ?
                  AND circleId = ?
                  AND status IN (
                      'confirmed',
                      'rejected',
                      'expired',
                      'cancelled'
                  )
                ORDER BY createdAt DESC, requestId DESC
                """,
                (identity.user_id, identity.circle_id),
            ).fetchall()

            results = []

            for row in rows:
                request = get_request(
                    row["requestId"],
                    connection=connection,
                )

                if (
                    request is None
                    or request["expectedSenderId"] != identity.user_id
                    or request["circleId"] != identity.circle_id
                ):
                    raise unavailable()

                challenge = get_challenge_for_request(
                    request["requestId"],
                    connection=connection,
                )

                if (
                    challenge is None
                    or challenge["requestId"] != request["requestId"]
                    or challenge["expectedSenderId"] != identity.user_id
                    or challenge["requesterId"] != request["requesterId"]
                    or challenge["requestHash"] != request["requestHash"]
                ):
                    raise unavailable()

                status = request["status"]

                expected_state = {
                    "confirmed": "used",
                    "rejected": "used",
                    "expired": "expired",
                    "cancelled": "cancelled",
                }[status]

                if challenge["state"] != expected_state:
                    raise unavailable()

                direct = get_accepted_sender_decision(
                    request["requestId"],
                    connection=connection,
                )

                finalisation = get_finalisation_record(
                    request["requestId"],
                    connection=connection,
                )

                sender_response = None
                outcome = None
                reason_code = None
                finalised_at = None

                if direct is not None:
                    payload = direct["signedPayload"]

                    if (
                        payload["requestId"] != request["requestId"]
                        or payload["requestHash"] != request["requestHash"]
                        or payload["challengeId"] != challenge["challengeId"]
                    ):
                        raise unavailable()

                    sender_response = payload["decision"]

                    if sender_response not in ("CONFIRMED", "REJECTED"):
                        raise unavailable()

                if status == "confirmed":
                    if sender_response != "CONFIRMED":
                        raise unavailable()

                elif status == "rejected":
                    if sender_response != "REJECTED":
                        raise unavailable()

                elif sender_response is not None:
                    raise unavailable()

                if finalisation is not None:
                    if (
                        finalisation["requestId"] != request["requestId"]
                        or finalisation["requestHash"] != request["requestHash"]
                        or finalisation["policyVersion"] != request["policyVersion"]
                        or finalisation["isFinal"] is not True
                        or status == "cancelled"
                    ):
                        raise unavailable()

                    outcome = finalisation["outcome"]
                    reason_code = finalisation["reasonCode"]
                    finalised_at = finalisation["finalisedAt"]

                    if status == "confirmed" and outcome != "DIRECTLY_AUTHORISED":
                        raise unavailable()

                    if status == "rejected" and outcome != "REJECTED":
                        raise unavailable()

                    if status == "expired" and outcome == "DIRECTLY_AUTHORISED":
                        raise unavailable()

                cancelled_at = None

                try:
                    cancellation = get_request_cancellation(
                        request["requestId"],
                        connection=connection,
                    )
                except Exception as exc:
                    raise unavailable() from exc

                if status == "cancelled":
                    if cancellation is None:
                        raise unavailable()

                    if (
                        cancellation["requestId"] != request["requestId"]
                        or cancellation["cancelledBy"] != request["requesterId"]
                    ):
                        raise unavailable()

                    cancelled_at = cancellation["cancelledAt"]

                    from app.clock import parse_internal_timestamp

                    try:
                        cancelled_time = parse_internal_timestamp(cancelled_at)
                        issued_time = parse_internal_timestamp(challenge["issuedAt"])
                        expiry_time = parse_internal_timestamp(challenge["expiresAt"])
                    except Exception as exc:
                        raise unavailable() from exc

                    if not issued_time <= cancelled_time < expiry_time:
                        raise unavailable()

                    reason_code = "REQUEST_CANCELLED"

                elif cancellation is not None:
                    raise unavailable()

                results.append(
                    ChallengeHistoryItem(
                        requestId=request["requestId"],
                        challengeId=challenge["challengeId"],
                        requesterName=resolve_requester_name(
                            dependencies=dependencies,
                            requester_id=request["requesterId"],
                            connection=connection,
                        ),
                        requestType=request["requestType"],
                        amountMinor=request["amountMinor"],
                        currency=request["currency"],
                        issuedAt=challenge["issuedAt"],
                        expiresAt=challenge["expiresAt"],
                        policyVersion=request["policyVersion"],
                        requestStatus=status,
                        challengeState=challenge["state"],
                        senderResponse=sender_response,
                        outcome=outcome,
                        reasonCode=reason_code,
                        finalisedAt=finalised_at,
                        cancelledAt=cancelled_at,
                    )
                )

            return ChallengeHistoryResponse(
                challenges=results,
            )

    except HTTPException:
        raise

    except Exception as exc:
        raise map_query_error(exc) from exc
