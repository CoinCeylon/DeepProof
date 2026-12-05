"""Credential commitment v1 compatibility and validation tests.

The fixed witness below is public test-only data supplied
for Python and Compact interoperability testing.
"""

import hashlib
import re

import pytest

from app.credential_commitment import (
    COMMITMENT_VERSION,
    DOMAIN_BYTES,
    SECRET_LENGTH,
    build_credential_commitment_input,
    calculate_credential_commitment,
    generate_credential_secret,
)


MEMBER_ID = "11111111-1111-4111-8111-111111111111"

CREDENTIAL_ID = "22222222-2222-4222-8222-222222222222"

TEST_SECRET = bytes(range(32))

EXPECTED_COMMITMENT = (
    "83dbb73e5165f0644be32f03b5c3e0297"
    "e0bca1dee796e83c0e23b62af7d6953"
)


def calculate(**overrides):

    arguments = {
        "member_id": MEMBER_ID,
        "credential_id": CREDENTIAL_ID,
        "secret": TEST_SECRET,
    }

    arguments.update(overrides)

    return calculate_credential_commitment(**arguments)


def test_commitment_version():

    assert COMMITMENT_VERSION == 1


def test_domain_encoding():

    assert len(DOMAIN_BYTES) == 32

    assert DOMAIN_BYTES.hex() == (
        "4465657050726f6f663a63726564656e"
        "7469616c3a7631000000000000000000"
    )


def test_complete_commitment_input():

    payload = build_credential_commitment_input(
        member_id=MEMBER_ID,
        credential_id=CREDENTIAL_ID,
        secret=TEST_SECRET,
    )

    assert len(payload) == 128

    assert payload[:32] == DOMAIN_BYTES

    assert payload[32:64].hex() == (
        "bd7662a5eeb41614e720d477abfcb227"
        "2e19a8a70a93b7e3bc8560d44ad326e9"
    )

    assert payload[64:96].hex() == (
        "b454f82c5857ebabf342b7258e5cf7de"
        "f78b7cd975814119462973de9a38df10"
    )

    assert payload[96:] == TEST_SECRET

    assert hashlib.sha256(payload).hexdigest() == (
        EXPECTED_COMMITMENT
    )


def test_compact_compatibility_vector():

    assert calculate() == EXPECTED_COMMITMENT


def test_deterministic_commitment():

    assert calculate() == calculate()


def test_commitment_output_format():

    assert re.fullmatch(
        r"[0-9a-f]{64}",
        calculate(),
    )


def test_member_binding():

    assert calculate(
        member_id="member_perera_kamal",
    ) != calculate()


def test_credential_binding():

    assert calculate(
        credential_id="cred_different",
    ) != calculate()


def test_secret_binding():

    assert calculate(
        secret=bytes([255]) * 32,
    ) != calculate()


def test_deepproof_identifier_formats():

    result = calculate(
        member_id="member_perera_dilini",
        credential_id=(
            "cred_22222222-2222-4222-8222-222222222222"
        ),
    )

    assert re.fullmatch(r"[0-9a-f]{64}", result)

    assert result != EXPECTED_COMMITMENT


def test_generated_secret_type_and_length():

    secret = generate_credential_secret()

    assert isinstance(secret, bytes)

    assert len(secret) == SECRET_LENGTH == 32


def test_generated_secrets_are_fresh():

    generated = {
        generate_credential_secret()
        for _ in range(32)
    }

    assert len(generated) == 32


@pytest.mark.parametrize(
    "secret",
    [
        b"",
        b"x" * 31,
        b"x" * 33,
        "a" * 64,
        None,
        123,
        bytearray(32),
    ],
)
def test_invalid_secret_rejected(secret):

    with pytest.raises(ValueError):

        calculate(secret=secret)


@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        " member",
        "member ",
        None,
        123,
        b"member",
    ],
)
def test_invalid_member_id_rejected(value):

    with pytest.raises(ValueError):

        calculate(member_id=value)


@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        " credential",
        "credential ",
        None,
        123,
        b"credential",
    ],
)
def test_invalid_credential_id_rejected(value):

    with pytest.raises(ValueError):

        calculate(credential_id=value)


def test_commitment_preserves_identifier_case():

    assert calculate(
        member_id="member_Alex",
    ) != calculate(
        member_id="member_alex",
    )
