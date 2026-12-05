"""
DeepProof - Local Canonicalisation Service

Owner: Person 2
Reference: Integration Specification v5.4

Provides RFC 8785 canonical JSON serialization
and SHA-256 hashing for independent Person 2
development.

Maintains compatibility with the agreed shared
canonicalisation interfaces.

The shared team implementation will be used
during official integration.
"""

import hashlib
from typing import Any

import rfc8785


# --------------------------------------------------
# 1. RFC 8785 canonical serialization
# --------------------------------------------------

def canonical_serialize(
    data: dict[str, Any],
) -> bytes:
    """
    Serialize a JSON-compatible dictionary into
    RFC 8785 canonical UTF-8 bytes.

    Explicit null values are preserved.

    Invalid or unsupported values are rejected
    by the canonicalisation library.
    """

    if not isinstance(data, dict):

        raise TypeError(
            "Canonicalisation requires a dictionary."
        )

    return rfc8785.dumps(data)


# --------------------------------------------------
# 2. SHA-256 canonical payload hashing
# --------------------------------------------------

def sha256_hash(
    data: dict[str, Any],
) -> str:
    """
    Calculate the SHA-256 hash of an RFC 8785
    canonical JSON payload.

    Returns a 64-character lowercase
    hexadecimal string.
    """

    canonical_bytes = canonical_serialize(data)

    return hashlib.sha256(
        canonical_bytes
    ).hexdigest()
