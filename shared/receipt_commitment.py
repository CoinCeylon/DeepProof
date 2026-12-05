
"""DeepProof receipt commitment calculation and verification."""

import hashlib
import hmac
import re
import secrets
from typing import Any

from shared.canonical import canonical_serialize


RECEIPT_PREFIX = b"DeepProof:receipt:v1:"
RECEIPT_SALT_LENGTH = 32

HEX_64_PATTERN = re.compile(r"[0-9a-f]{64}")


def generate_receipt_salt() -> str:
    """Generate a cryptographically secure 32-byte salt."""
    return secrets.token_hex(RECEIPT_SALT_LENGTH)


def decode_receipt_salt(salt_hex: str) -> bytes:
    """Validate and decode a lowercase hexadecimal receipt salt."""

    if (
        not isinstance(salt_hex, str)
        or HEX_64_PATTERN.fullmatch(salt_hex) is None
    ):
        raise ValueError(
            "Receipt salt must contain exactly 64 lowercase hexadecimal characters"
        )

    return bytes.fromhex(salt_hex)


def compute_receipt_commitment(
    receipt: dict[str, Any],
    salt_hex: str,
) -> str:
    """Calculate the SHA-256 commitment of an inner receipt."""

    if not isinstance(receipt, dict):
        raise TypeError("Receipt must be a dictionary")

    salt = decode_receipt_salt(salt_hex)

    canonical_receipt = canonical_serialize(receipt)

    return hashlib.sha256(
        RECEIPT_PREFIX
        + salt
        + canonical_receipt
    ).hexdigest()


def verify_receipt_commitment(
    receipt: dict[str, Any],
    salt_hex: str,
    expected_commitment: str,
) -> bool:
    """Verify a receipt against an expected commitment."""

    if (
        not isinstance(expected_commitment, str)
        or HEX_64_PATTERN.fullmatch(expected_commitment) is None
    ):
        return False

    try:
        computed_commitment = compute_receipt_commitment(
            receipt,
            salt_hex,
        )
    except (TypeError, ValueError):
        return False

    return hmac.compare_digest(
        computed_commitment,
        expected_commitment,
    )
