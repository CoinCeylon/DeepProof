"""Midnight-compatible credential commitment version 1.

Owner: Person 1

This module implements the agreed credential commitment
construction without storing or exposing private witnesses.

Credential lifecycle persistence remains the responsibility
of the authoritative credential registry.
"""

from __future__ import annotations

import hashlib
import secrets


COMMITMENT_VERSION = 1
SECRET_LENGTH = 32

DOMAIN = "DeepProof:credential:v1"

DOMAIN_BYTES = DOMAIN.encode("utf-8").ljust(
    32,
    b"\x00",
)


def _identifier_digest(
    value: str,
    name: str,
) -> bytes:

    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
    ):
        raise ValueError(f"Invalid {name}.")

    return hashlib.sha256(
        value.encode("utf-8")
    ).digest()


def generate_credential_secret() -> bytes:
    """Generate a fresh cryptographically random witness."""

    return secrets.token_bytes(SECRET_LENGTH)


def build_credential_commitment_input(
    *,
    member_id: str,
    credential_id: str,
    secret: bytes,
) -> bytes:
    """Construct the exact 128-byte commitment input.

    The returned bytes contain private witness material.
    They must not be logged, persisted or exposed through APIs.
    """

    if (
        not isinstance(secret, bytes)
        or len(secret) != SECRET_LENGTH
    ):
        raise ValueError(
            "Credential secret must be exactly 32 bytes."
        )

    member_digest = _identifier_digest(
        member_id,
        "member ID",
    )

    credential_digest = _identifier_digest(
        credential_id,
        "credential ID",
    )

    return (
        DOMAIN_BYTES
        + member_digest
        + credential_digest
        + secret
    )


def calculate_credential_commitment(
    *,
    member_id: str,
    credential_id: str,
    secret: bytes,
) -> str:
    """Return the public lowercase hexadecimal commitment."""

    commitment_input = build_credential_commitment_input(
        member_id=member_id,
        credential_id=credential_id,
        secret=secret,
    )

    return hashlib.sha256(
        commitment_input
    ).hexdigest()
