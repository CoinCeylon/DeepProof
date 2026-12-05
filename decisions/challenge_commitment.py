import hashlib
import hmac
import re
import secrets

from shared.schemas import DecisionError
from decisions.validation import DecisionValidationException


CHALLENGE_DOMAIN = b"DeepProof:challenge:v1:"
CHALLENGE_CODE_LENGTH = 16


def generate_challenge_code() -> bytes:
    """
    Generate a cryptographically secure 128-bit challenge code.

    The raw code must never be included in public responses
    or Cardano metadata.
    """
    return secrets.token_bytes(CHALLENGE_CODE_LENGTH)


def calculate_challenge_commitment(
    challenge_code: bytes,
) -> str:
    """
    Calculate the challenge commitment using the agreed format.

    SHA256(
        UTF8("DeepProof:challenge:v1:") + original 16 bytes
    )
    """

    if (
        not isinstance(challenge_code, bytes)
        or len(challenge_code) != CHALLENGE_CODE_LENGTH
    ):
        raise ValueError(
            "Challenge code must contain exactly 16 bytes"
        )

    return hashlib.sha256(
        CHALLENGE_DOMAIN + challenge_code
    ).hexdigest()


def verify_challenge_commitment(
    challenge_code: bytes,
    signed_commitment: str,
) -> bool:
    """
    Verify that the signed commitment matches the
    original protected challenge code.
    """

    if (
        not isinstance(signed_commitment, str)
        or re.fullmatch(
            r"[0-9a-f]{64}",
            signed_commitment,
        ) is None
    ):
        raise DecisionValidationException(
            DecisionError.CHALLENGE_INVALID
        )

    try:
        expected_commitment = (
            calculate_challenge_commitment(challenge_code)
        )
    except ValueError:
        raise DecisionValidationException(
            DecisionError.CHALLENGE_INVALID
        )

    if not hmac.compare_digest(
        expected_commitment,
        signed_commitment,
    ):
        raise DecisionValidationException(
            DecisionError.CHALLENGE_INVALID
        )

    return True
