import base64

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from shared.canonical import canonical_serialize


def verify_signature(
    payload: dict,
    signature_b64: str,
    public_key: Ed25519PublicKey | None,
) -> bool:
    """
    Verify an Ed25519 signature against
    the canonical payload bytes.

    Missing or invalid public keys are rejected.
    """

    if not isinstance(public_key, Ed25519PublicKey):
        return False

    try:
        signature = base64.b64decode(
            signature_b64,
            validate=True,
        )

        public_key.verify(
            signature,
            canonical_serialize(payload),
        )

        return True

    except (InvalidSignature, ValueError, TypeError):
        return False


def sign_with_test_key(
    payload: dict,
    private_key: Ed25519PrivateKey,
) -> str:
    """
    Sign a payload using a temporary test key.

    FOR LOCAL TESTING ONLY.
    Production signing belongs to Person 1.
    """
    signature = private_key.sign(
        canonical_serialize(payload)
    )

    return base64.b64encode(signature).decode("ascii")
