
"""Receipt commitment reference vector tests."""

import re
from copy import deepcopy

import pytest

from shared.receipt_commitment import (
    generate_receipt_salt,
    decode_receipt_salt,
    compute_receipt_commitment,
    verify_receipt_commitment,
)


REFERENCE_RECEIPT = {
    "version": 1,
    "receiptId": "rcpt_550e8400-e29b-41d4-a716-446655440001",
    "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
    "requestHash": "ab1d301ab1f6e503e9a2257a3895e689bc2bbb5556d61b21e1be287e1b4d07c7",
    "outcome": "UNVERIFIED",
    "policyVersion": 1,
    "reasonCode": "NO_CORROBORATION",
    "evidence": [],
    "createdAt": "2026-11-23T12:10:00Z",
}

REFERENCE_SALT = (
    "000102030405060708090a0b0c0d0e0f"
    "101112131415161718191a1b1c1d1e1f"
)

REFERENCE_COMMITMENT = (
    "a1088e6406943cad0173c56888a9430cdc"
    "8b5aa9a8c3eb351603b782fc3de8fd"
)


def test_generate_receipt_salt_format():
    salt = generate_receipt_salt()

    assert isinstance(salt, str)
    assert len(salt) == 64
    assert re.fullmatch(r"[0-9a-f]{64}", salt)
    assert len(bytes.fromhex(salt)) == 32


def test_decode_reference_salt():
    decoded = decode_receipt_salt(REFERENCE_SALT)

    assert len(decoded) == 32
    assert decoded == bytes(range(32))


def test_original_receipt_reference_vector():
    commitment = compute_receipt_commitment(
        REFERENCE_RECEIPT,
        REFERENCE_SALT,
    )

    assert commitment == REFERENCE_COMMITMENT


def test_verify_original_receipt_commitment():
    assert verify_receipt_commitment(
        REFERENCE_RECEIPT,
        REFERENCE_SALT,
        REFERENCE_COMMITMENT,
    ) is True



# ============================================================
# Step 73.3A - Salt validation and security
# ============================================================


def test_generated_salts_are_unique():
    salts = {
        generate_receipt_salt()
        for _ in range(100)
    }

    assert len(salts) == 100


def test_generated_salt_decodes_correctly():
    salt = generate_receipt_salt()

    decoded = decode_receipt_salt(salt)

    assert isinstance(decoded, bytes)
    assert len(decoded) == 32
    assert decoded.hex() == salt


@pytest.mark.parametrize(
    "invalid_salt",
    [
        "",
        "a" * 63,
        "a" * 65,
        "A" * 64,
        "g" * 64,
        " " + REFERENCE_SALT,
        REFERENCE_SALT + "\n",
        None,
        12345,
        bytes(range(32)),
    ],
    ids=[
        "empty-salt",
        "short-salt",
        "long-salt",
        "uppercase-hex",
        "non-hex-characters",
        "leading-whitespace",
        "trailing-newline",
        "null-salt",
        "integer-salt",
        "raw-bytes-instead-of-hex",
    ],
)
def test_reject_invalid_receipt_salt(invalid_salt):
    with pytest.raises(ValueError):
        decode_receipt_salt(invalid_salt)



# ============================================================
# Step 73.3B - Commitment integrity and tampering
# ============================================================


@pytest.mark.parametrize(
    "field, modified_value",
    [
        ("version", 2),
        (
            "receiptId",
            "rcpt_550e8400-e29b-41d4-a716-446655440099",
        ),
        (
            "requestId",
            "req_550e8400-e29b-41d4-a716-446655440099",
        ),
        ("requestHash", "b" * 64),
        ("outcome", "DIRECTLY_AUTHORISED"),
        ("policyVersion", 2),
        ("reasonCode", "SENDER_CONFIRMED"),
        ("evidence", [{"modified": True}]),
        ("createdAt", "2026-11-23T12:11:00Z"),
    ],
    ids=[
        "modified-version",
        "modified-receipt-id",
        "modified-request-id",
        "modified-request-hash",
        "modified-outcome",
        "modified-policy-version",
        "modified-reason-code",
        "modified-evidence",
        "modified-created-at",
    ],
)
def test_detect_receipt_field_tampering(
    field,
    modified_value,
):
    modified_receipt = deepcopy(REFERENCE_RECEIPT)

    modified_receipt[field] = modified_value

    modified_commitment = compute_receipt_commitment(
        modified_receipt,
        REFERENCE_SALT,
    )

    assert modified_commitment != REFERENCE_COMMITMENT

    assert verify_receipt_commitment(
        modified_receipt,
        REFERENCE_SALT,
        REFERENCE_COMMITMENT,
    ) is False


def test_detect_receipt_salt_tampering():
    modified_salt = "ff" + REFERENCE_SALT[2:]

    assert modified_salt != REFERENCE_SALT

    modified_commitment = compute_receipt_commitment(
        REFERENCE_RECEIPT,
        modified_salt,
    )

    assert modified_commitment != REFERENCE_COMMITMENT

    assert verify_receipt_commitment(
        REFERENCE_RECEIPT,
        modified_salt,
        REFERENCE_COMMITMENT,
    ) is False


# ============================================================
# Step 73.3C - Invalid inputs and canonicalisation
# ============================================================


def test_commitment_is_deterministic():
    first = compute_receipt_commitment(
        REFERENCE_RECEIPT,
        REFERENCE_SALT,
    )

    second = compute_receipt_commitment(
        REFERENCE_RECEIPT,
        REFERENCE_SALT,
    )

    assert first == second
    assert first == REFERENCE_COMMITMENT


def test_receipt_key_order_does_not_change_commitment():
    reordered_receipt = dict(
        reversed(list(REFERENCE_RECEIPT.items()))
    )

    assert list(reordered_receipt.keys()) != list(
        REFERENCE_RECEIPT.keys()
    )

    assert compute_receipt_commitment(
        reordered_receipt,
        REFERENCE_SALT,
    ) == REFERENCE_COMMITMENT


def test_nested_key_order_does_not_change_commitment():
    first_receipt = deepcopy(REFERENCE_RECEIPT)
    second_receipt = deepcopy(REFERENCE_RECEIPT)

    first_receipt["evidence"] = [
        {"a": 1, "b": 2}
    ]

    second_receipt["evidence"] = [
        {"b": 2, "a": 1}
    ]

    assert compute_receipt_commitment(
        first_receipt,
        REFERENCE_SALT,
    ) == compute_receipt_commitment(
        second_receipt,
        REFERENCE_SALT,
    )


def test_evidence_array_order_changes_commitment():
    first_receipt = deepcopy(REFERENCE_RECEIPT)
    second_receipt = deepcopy(REFERENCE_RECEIPT)

    first_receipt["evidence"] = [
        {"id": "first"},
        {"id": "second"},
    ]

    second_receipt["evidence"] = [
        {"id": "second"},
        {"id": "first"},
    ]

    first_commitment = compute_receipt_commitment(
        first_receipt,
        REFERENCE_SALT,
    )

    second_commitment = compute_receipt_commitment(
        second_receipt,
        REFERENCE_SALT,
    )

    assert first_commitment != second_commitment

    assert verify_receipt_commitment(
        second_receipt,
        REFERENCE_SALT,
        first_commitment,
    ) is False


def test_commitment_output_format():
    commitment = compute_receipt_commitment(
        REFERENCE_RECEIPT,
        REFERENCE_SALT,
    )

    assert isinstance(commitment, str)
    assert len(commitment) == 64
    assert re.fullmatch(r"[0-9a-f]{64}", commitment)


@pytest.mark.parametrize(
    "invalid_commitment",
    [
        "a" * 63,
        "g" * 64,
        REFERENCE_COMMITMENT.upper(),
    ],
    ids=[
        "incorrect-commitment-length",
        "non-hex-commitment",
        "uppercase-commitment",
    ],
)
def test_reject_invalid_expected_commitment(
    invalid_commitment,
):
    assert verify_receipt_commitment(
        REFERENCE_RECEIPT,
        REFERENCE_SALT,
        invalid_commitment,
    ) is False


def test_reject_invalid_receipt_type():
    invalid_receipt = ["not", "a", "receipt"]

    with pytest.raises(TypeError):
        compute_receipt_commitment(
            invalid_receipt,
            REFERENCE_SALT,
        )

    assert verify_receipt_commitment(
        invalid_receipt,
        REFERENCE_SALT,
        REFERENCE_COMMITMENT,
    ) is False


def test_verification_fails_with_invalid_salt():
    assert verify_receipt_commitment(
        REFERENCE_RECEIPT,
        "invalid-salt",
        REFERENCE_COMMITMENT,
    ) is False
