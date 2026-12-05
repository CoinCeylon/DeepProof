import sqlite3

from datetime import datetime

from decisions.identity_service import IdentityService
from decisions.validation import DecisionValidationException
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PublicKey,
)
from shared.schemas import (
    DecisionError,
    SignedDecisionPayload,
)

from shared.signatures import verify_signature


def verify_authoritative_device(
    *,
    identity_service: IdentityService,
    signed_payload: dict,
    signature_b64: str,
    circle_id: str,
    connection: sqlite3.Connection,
) -> bool:
    """
    Verify current device trust, historical trust
    and the original Ed25519 signature.

    This helper is intended for new decision acceptance,
    not historical receipt verification.
    """

    if not connection.in_transaction:
        raise RuntimeError(
            "An active shared transaction is required"
        )

    SignedDecisionPayload.model_validate(
        signed_payload
    )

    device_id = signed_payload["deviceId"]

    signed_at = datetime.fromisoformat(
        signed_payload["signedAt"].replace(
            "Z",
            "+00:00",
        )
    )

    # Check current authoritative device trust.
    trusted_now = identity_service.is_circle_device_trusted_now(
        device_id=device_id,
        circle_id=circle_id,
        connection=connection,
    )

    if trusted_now is not True:
        raise DecisionValidationException(
            DecisionError.DEVICE_NOT_TRUSTED
        )

    # Check historical trust at signing.
    trusted_at_signing = (
        identity_service.is_circle_device_trusted_at(
            device_id=device_id,
            circle_id=circle_id,
            checked_at=signed_at,
            connection=connection,
        )
    )

    if trusted_at_signing is not True:
        raise DecisionValidationException(
            DecisionError.DEVICE_NOT_TRUSTED
        )

    # Retrieve the authoritative public key.
    public_key = identity_service.get_device_public_key(
        device_id,
        connection=connection,
    )

    if public_key is None:
        raise ValueError("DEVICE_NOT_FOUND")

    if not isinstance(public_key, Ed25519PublicKey):
        raise ValueError("DEPENDENCY_UNAVAILABLE")

    # Verify the original signed payload.
    if not verify_signature(
        signed_payload,
        signature_b64,
        public_key,
    ):
        raise DecisionValidationException(
            DecisionError.INVALID_SIGNATURE
        )

    return True