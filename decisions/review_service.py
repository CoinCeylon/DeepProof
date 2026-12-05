from decisions.integrity import (
    build_canonical_request_payload,
    verify_request_integrity,
)

from decisions.challenge import (
    verify_request_challenge_timing,
)

def get_request_review(
    *,
    request_service,
    request_id: str,
    authenticated_user_id: str,
    connection,
) -> dict:

    request = request_service.get_request(
        request_id,
        connection=connection,
    )

    if request is None:
        raise ValueError("REQUEST_NOT_FOUND")

    if authenticated_user_id not in (
        request["requesterId"],
        request["expectedSenderId"],
    ):
        raise ValueError("ACCESS_DENIED")

    challenge = (
        request_service.get_challenge_for_request(
            request_id,
            connection=connection,
        )
    )

    if challenge is None:
        raise ValueError("CHALLENGE_NOT_FOUND")

    if request.get("requestId") != request_id:
        raise ValueError(
            "REQUEST_CONTEXT_MISMATCH"
        )

    # Extract only the 14 original immutable fields.
    details = build_canonical_request_payload(
        request
    )

    verify_request_integrity(
        details,
        request["requestHash"],
    )

    if challenge.get("requestId") != request_id:
        raise ValueError(
            "REQUEST_CHALLENGE_MISMATCH"
        )

    if (
        challenge.get("requestHash")
        != request["requestHash"]
    ):
        raise ValueError(
            "REQUEST_HASH_MISMATCH"
        )

    verify_request_challenge_timing(
        request,
        challenge,
    )

    return {
        "requestId": request_id,
        "requestDetails": details,
        "requestHash": request["requestHash"],
        "challengeId": challenge["challengeId"],
        "challengeState": challenge["state"],
        "expiresAt": challenge["expiresAt"],
        "requestStatus": request["status"],
        "policyVersion": request["policyVersion"],
        "isExpectedSender": (
            authenticated_user_id
            == request["expectedSenderId"]
        ),
    }