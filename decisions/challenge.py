import hmac
import re

from shared.schemas import DecisionError
from decisions.validation import DecisionValidationException


def verify_challenge_binding(
    request: dict,
    challenge: dict,
    signed_payload: dict,
) -> bool:
    """
    Verify that a signed decision is bound to the
    correct locked request and challenge.

    The request and challenge records must come
    from trusted backend storage.

    Phase 1 validates the signed challenge commitment
    against the authoritative stored commitment.

    This establishes request and challenge binding,
    not independent proof of challenge-code possession.
    """

    # 1. Check that the challenge belongs to the request.
    if challenge.get("requestId") != request.get("requestId"):
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # 2. Check that the challenge request hash matches.
    if challenge.get("requestHash") != request.get("requestHash"):
        raise DecisionValidationException(
            DecisionError.REQUEST_HASH_MISMATCH
        )

    # 3. Check that the challenge belongs to the
    # correct requester and expected sender.
    if (
        challenge.get("requesterId") != request.get("requesterId")
        or challenge.get("expectedSenderId")
        != request.get("expectedSenderId")
    ):
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # 4. Check the expected signed payload fields.
    expected_fields = {
        "requestId": request.get("requestId"),
        "requestHash": request.get("requestHash"),
        "requesterId": request.get("requesterId"),
        "expectedSenderId": request.get("expectedSenderId"),
        "challengeId": challenge.get("challengeId"),
        "expiresAt": challenge.get("expiresAt"),
    }

    for field, expected in expected_fields.items():
        actual = signed_payload.get(field)

        if (
            not isinstance(expected, str)
            or not isinstance(actual, str)
            or not hmac.compare_digest(
                actual.encode("utf-8"),
                expected.encode("utf-8"),
            )
        ):
            raise DecisionValidationException(
                DecisionError.INVALID_REQUEST
            )

    # 5. Retrieve the signed and authoritative
    # stored challenge commitments.
    signed_commitment = signed_payload.get(
        "challengeCommitment"
    )

    stored_commitment = challenge.get(
        "challengeCommitment"
    )

    # 6. Validate the signed commitment format.
    if (
        not isinstance(signed_commitment, str)
        or re.fullmatch(
            r"[0-9a-f]{64}",
            signed_commitment,
        ) is None
    ):
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # 7. Require a valid authoritative stored commitment.
    if (
        not isinstance(stored_commitment, str)
        or re.fullmatch(
            r"[0-9a-f]{64}",
            stored_commitment,
        ) is None
    ):
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # 8. Compare the signed commitment against
    # the authoritative stored commitment.
    if not hmac.compare_digest(
        signed_commitment,
        stored_commitment,
    ):
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    return True

def verify_request_challenge_timing(
    request: dict,
    challenge: dict,
) -> bool:
    """
    Enforce the v5.4 atomic creation timestamp invariant.
    """

    from decisions.decision_pipeline import (
        parse_utc_timestamp,
    )

    created_at = parse_utc_timestamp(
        request.get("createdAt")
    )

    issued_at = parse_utc_timestamp(
        challenge.get("issuedAt")
    )

    expires_at = parse_utc_timestamp(
        challenge.get("expiresAt")
    )

    if created_at != issued_at:
        raise ValueError(
            "REQUEST_CHALLENGE_TIME_MISMATCH"
        )

    if expires_at <= issued_at:
        raise ValueError(
            "INVALID_CHALLENGE_WINDOW"
        )

    if "expiresAt" in request:

        request_expiry = parse_utc_timestamp(
            request["expiresAt"]
        )

        if request_expiry != expires_at:
            raise ValueError(
                "REQUEST_CHALLENGE_TIME_MISMATCH"
            )

    return True