import pytest

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from shared.signatures import (
    verify_signature,
    sign_with_test_key,
)


@pytest.fixture
def signed_payload():
    private_key = Ed25519PrivateKey.generate()

    payload = {
        "version": 1,
        "message": "DeepProof signature validation",
    }

    signature = sign_with_test_key(
        payload,
        private_key,
    )

    return payload, signature, private_key


@pytest.mark.parametrize(
    "invalid_key",
    [
        None,
        "",
        "invalid-public-key",
        b"invalid-key",
        123,
        {},
        object(),
    ],
)
def test_invalid_public_key_rejected(
    signed_payload,
    invalid_key,
):
    payload, signature, _ = signed_payload

    assert verify_signature(
        payload,
        signature,
        invalid_key,
    ) is False


def test_private_key_not_accepted_as_public_key(
    signed_payload,
):
    payload, signature, private_key = signed_payload

    assert verify_signature(
        payload,
        signature,
        private_key,
    ) is False


def test_valid_public_key_still_accepted(
    signed_payload,
):
    payload, signature, private_key = signed_payload

    assert verify_signature(
        payload,
        signature,
        private_key.public_key(),
    ) is True


def test_wrong_public_key_rejected(
    signed_payload,
):
    payload, signature, _ = signed_payload

    wrong_key = Ed25519PrivateKey.generate().public_key()

    assert verify_signature(
        payload,
        signature,
        wrong_key,
    ) is False


def test_tampered_payload_rejected(
    signed_payload,
):
    payload, signature, private_key = signed_payload

    tampered = {
        **payload,
        "message": "Modified payload",
    }

    assert verify_signature(
        tampered,
        signature,
        private_key.public_key(),
    ) is False