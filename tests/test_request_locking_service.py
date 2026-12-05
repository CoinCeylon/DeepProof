"""
DeepProof - Request Locking and Hashing Tests

Owner: Person 2
Reference: Integration Specification v5.4

Tests RFC 8785 canonicalisation, SHA-256 hashing,
locked request construction and integrity verification.
"""

import hashlib

import pytest
from pydantic import ValidationError

from request_management.app.models.request import (
    CanonicalRequest,
    LockedRequest,
    MAX_SAFE_INTEGER,
)

from request_management.app.services.canonicalisation_service import (
    canonical_serialize,
    sha256_hash,
)

from request_management.app.services.request_locking_service import (
    CANONICAL_REQUEST_FIELDS,
    get_canonical_payload,
    calculate_request_hash,
    lock_request,
    verify_request_integrity,
)


# --------------------------------------------------
# 1. Fixed test vector
# --------------------------------------------------

EXPECTED_HASH = (
    "ab1d301ab1f6e503e9a2257a3895e689"
    "bc2bbb5556d61b21e1be287e1b4d07c7"
)


EXPECTED_FIELDS = {
    "schemaVersion",
    "requestId",
    "circleId",
    "requesterId",
    "expectedSenderId",
    "channel",
    "requestType",
    "amountMinor",
    "currency",
    "recipientName",
    "destinationAccount",
    "description",
    "policyVersion",
    "createdAt",
}


# --------------------------------------------------
# 2. Test fixtures
# --------------------------------------------------

@pytest.fixture
def canonical_data():

    return {
        "schemaVersion": "1.1",
        "requestId": (
            "req_550e8400-e29b-41d4-a716-446655440000"
        ),
        "circleId": "circle_perera",
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "channel": "email",
        "requestType": "money",
        "amountMinor": 485000,
        "currency": "USD",
        "recipientName": "Northbridge Supplies",
        "destinationAccount": "example-account",
        "description": (
            "Please confirm the request to transfer "
            "USD 4,850.00 to Northbridge Supplies "
            "for invoice NB-208."
        ),
        "policyVersion": 1,
        "createdAt": "2026-11-23T12:00:00Z",
    }


@pytest.fixture
def canonical_request(canonical_data):

    return CanonicalRequest.model_validate(
        canonical_data
    )


@pytest.fixture
def locked_request(canonical_request):

    return lock_request(canonical_request)


@pytest.fixture
def non_money_request(canonical_data):

    canonical_data.update(
        {
            "requestType": "other",
            "channel": "text",
            "description": "Please confirm this message.",
            "amountMinor": None,
            "currency": None,
            "recipientName": None,
            "destinationAccount": None,
        }
    )

    return CanonicalRequest.model_validate(
        canonical_data
    )


# --------------------------------------------------
# 3. RFC 8785 canonicalisation tests
# --------------------------------------------------

def test_canonical_serialization_returns_bytes():

    result = canonical_serialize({"a": 1})

    assert isinstance(result, bytes)


def test_canonical_property_ordering():

    assert canonical_serialize(
        {"b": 2, "a": 1}
    ) == b'{"a":1,"b":2}'


def test_different_property_order_same_bytes():

    first = {"b": 2, "a": 1}
    second = {"a": 1, "b": 2}

    assert canonical_serialize(first) == (
        canonical_serialize(second)
    )


def test_nested_property_ordering():

    result = canonical_serialize(
        {
            "z": {"b": 2, "a": 1},
            "a": 0,
        }
    )

    assert result == (
        b'{"a":0,"z":{"a":1,"b":2}}'
    )


def test_explicit_null_preserved():

    assert canonical_serialize(
        {"value": None}
    ) == b'{"value":null}'


def test_boolean_serialization():

    assert canonical_serialize(
        {"b": False, "a": True}
    ) == b'{"a":true,"b":false}'


def test_array_order_preserved():

    assert canonical_serialize(
        {"values": [3, 1, 2]}
    ) == b'{"values":[3,1,2]}'


def test_unicode_utf8_encoding():

    result = canonical_serialize(
        {"text": "සිංහල"}
    )

    assert result == (
        '{"text":"සිංහල"}'.encode("utf-8")
    )


def test_unicode_utf16_property_ordering():

    result = canonical_serialize(
        {
            "\ue000": 2,
            "\U00010000": 1,
        }
    )

    expected = (
        '{"\U00010000":1,"\ue000":2}'
        .encode("utf-8")
    )

    assert result == expected


def test_unicode_not_normalized():

    composed = {"text": "\u00e9"}
    decomposed = {"text": "e\u0301"}

    assert canonical_serialize(composed) != (
        canonical_serialize(decomposed)
    )


def test_string_whitespace_preserved():

    result = canonical_serialize(
        {"text": "  hello  "}
    )

    assert result == b'{"text":"  hello  "}'


def test_no_trailing_newline():

    result = canonical_serialize({"a": 1})

    assert not result.endswith(b"\n")


def test_number_serialization():

    result = canonical_serialize(
        {"a": 1.0, "b": -0.0}
    )

    assert result == b'{"a":1,"b":0}'


def test_safe_integer_boundary():

    result = canonical_serialize(
        {"amount": MAX_SAFE_INTEGER}
    )

    assert result == (
        b'{"amount":9007199254740991}'
    )


@pytest.mark.parametrize(
    "invalid_data",
    [
        None,
        [],
        "text",
        123,
        True,
        (1, 2),
    ],
)
def test_non_dictionary_input_rejected(
    invalid_data,
):

    with pytest.raises(TypeError):

        canonical_serialize(invalid_data)


@pytest.mark.parametrize(
    "invalid_value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        MAX_SAFE_INTEGER + 1,
        -(MAX_SAFE_INTEGER + 1),
        "\ud800",
    ],
)
def test_invalid_canonical_values_rejected(
    invalid_value,
):

    with pytest.raises(ValueError):

        canonical_serialize(
            {"value": invalid_value}
        )


# --------------------------------------------------
# 4. Generic SHA-256 hashing tests
# --------------------------------------------------

def test_hash_known_vector():

    expected = (
        "43258cff783fe7036d8a43033f830adfc"
        "60ec037382473548ac742b888292777"
    )

    assert sha256_hash(
        {"a": 1, "b": 2}
    ) == expected


def test_hash_length():

    assert len(sha256_hash({"a": 1})) == 64


def test_hash_lowercase_hexadecimal():

    result = sha256_hash({"a": 1})

    assert all(
        character in "0123456789abcdef"
        for character in result
    )


def test_hash_property_order_independence():

    assert sha256_hash(
        {"a": 1, "b": 2}
    ) == sha256_hash(
        {"b": 2, "a": 1}
    )


def test_hash_changes_when_value_changes():

    assert sha256_hash({"a": 1}) != (
        sha256_hash({"a": 2})
    )


def test_hash_changes_when_null_is_omitted():

    assert sha256_hash(
        {"a": None}
    ) != sha256_hash({})


def test_hash_preserves_array_order():

    assert sha256_hash(
        {"values": [1, 2]}
    ) != sha256_hash(
        {"values": [2, 1]}
    )


def test_hash_uses_canonical_bytes():

    payload = {"b": 2, "a": 1}

    expected = hashlib.sha256(
        b'{"a":1,"b":2}'
    ).hexdigest()

    assert sha256_hash(payload) == expected


# --------------------------------------------------
# 5. Canonical request field extraction
# --------------------------------------------------

def test_canonical_field_allowlist():

    assert CANONICAL_REQUEST_FIELDS == (
        EXPECTED_FIELDS
    )


def test_canonical_allowlist_matches_model():

    assert CANONICAL_REQUEST_FIELDS == set(
        CanonicalRequest.model_fields
    )


def test_canonical_payload_has_exact_fields(
    canonical_request,
):

    payload = get_canonical_payload(
        canonical_request
    )

    assert len(payload) == 14
    assert set(payload) == EXPECTED_FIELDS


def test_canonical_payload_preserves_values(
    canonical_request,
):

    assert get_canonical_payload(
        canonical_request
    ) == canonical_request.model_dump()


def test_locked_payload_excludes_request_hash(
    locked_request,
):

    payload = get_canonical_payload(
        locked_request
    )

    assert "requestHash" not in payload
    assert len(payload) == 14


def test_non_money_payload_preserves_nulls(
    non_money_request,
):

    payload = get_canonical_payload(
        non_money_request
    )

    for field in (
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    ):

        assert field in payload
        assert payload[field] is None


def test_payload_mutation_does_not_modify_request(
    canonical_request,
):

    payload = get_canonical_payload(
        canonical_request
    )

    payload["amountMinor"] = 100

    assert canonical_request.amountMinor == 485000


def test_unchecked_extra_fields_excluded(
    canonical_request,
):

    modified = canonical_request.model_copy(
        update={
            "status": "delivered",
            "earlyCorroborationRequestedAt": None,
            "outcome": "UNVERIFIED",
            "isFinal": False,
        }
    )

    assert get_canonical_payload(modified) == (
        get_canonical_payload(canonical_request)
    )


# --------------------------------------------------
# 6. Canonical request hash test vector
# --------------------------------------------------

def test_agreed_request_hash_vector(
    canonical_request,
):

    assert calculate_request_hash(
        canonical_request
    ) == EXPECTED_HASH


def test_request_hash_is_deterministic(
    canonical_request,
):

    hashes = {
        calculate_request_hash(canonical_request)
        for _ in range(20)
    }

    assert hashes == {EXPECTED_HASH}


def test_reordered_request_fields_same_hash(
    canonical_data,
    canonical_request,
):

    reordered_data = dict(
        reversed(list(canonical_data.items()))
    )

    reordered = CanonicalRequest.model_validate(
        reordered_data
    )

    assert calculate_request_hash(reordered) == (
        calculate_request_hash(canonical_request)
    )


def test_locked_and_canonical_hashes_match(
    canonical_request,
    locked_request,
):

    assert calculate_request_hash(
        locked_request
    ) == calculate_request_hash(
        canonical_request
    )


def test_request_hash_field_excluded_from_hashing(
    locked_request,
):

    modified = locked_request.model_copy(
        update={"requestHash": "0" * 64}
    )

    assert calculate_request_hash(modified) == (
        EXPECTED_HASH
    )


def test_lifecycle_fields_do_not_affect_hash(
    canonical_request,
):

    modified = canonical_request.model_copy(
        update={
            "status": "expired",
            "earlyCorroborationRequestedAt": (
                "2026-11-23T12:01:00Z"
            ),
        }
    )

    assert calculate_request_hash(modified) == (
        EXPECTED_HASH
    )


# --------------------------------------------------
# 7. Locked request construction
# --------------------------------------------------

def test_lock_request_returns_locked_model(
    canonical_request,
):

    assert isinstance(
        lock_request(canonical_request),
        LockedRequest,
    )


def test_locked_request_has_fifteen_fields(
    locked_request,
):

    payload = locked_request.model_dump()

    assert len(payload) == 15
    assert set(payload) == (
        EXPECTED_FIELDS | {"requestHash"}
    )


def test_locked_request_preserves_original_fields(
    canonical_request,
    locked_request,
):

    assert get_canonical_payload(
        locked_request
    ) == canonical_request.model_dump()


def test_locked_request_stores_expected_hash(
    locked_request,
):

    assert locked_request.requestHash == (
        EXPECTED_HASH
    )


def test_lock_request_does_not_modify_original(
    canonical_request,
):

    original = canonical_request.model_dump()

    lock_request(canonical_request)

    assert canonical_request.model_dump() == original


def test_non_money_request_can_be_locked(
    non_money_request,
):

    locked = lock_request(non_money_request)

    assert locked.amountMinor is None
    assert locked.currency is None
    assert locked.recipientName is None
    assert locked.destinationAccount is None

    assert verify_request_integrity(locked) is True


def test_locked_request_cannot_be_relocked(
    locked_request,
):

    with pytest.raises(TypeError):

        lock_request(locked_request)


def test_locked_request_requires_hash(
    canonical_data,
):

    with pytest.raises(ValidationError):

        LockedRequest.model_validate(
            canonical_data
        )


# --------------------------------------------------
# 8. Locked request hash format validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "invalid_hash",
    [
        "",
        "a" * 63,
        "a" * 65,
        "A" * 64,
        "g" * 64,
        " " + ("a" * 63),
        ("a" * 63) + "\n",
        None,
        123,
        True,
        b"a" * 64,
    ],
)
def test_invalid_hash_format_rejected(
    canonical_data,
    invalid_hash,
):

    canonical_data["requestHash"] = invalid_hash

    with pytest.raises(ValidationError):

        LockedRequest.model_validate(
            canonical_data
        )


@pytest.mark.parametrize(
    "valid_hash",
    [
        "0" * 64,
        "a" * 64,
        "f" * 64,
        EXPECTED_HASH,
    ],
)
def test_valid_hash_format_accepted(
    canonical_data,
    valid_hash,
):

    canonical_data["requestHash"] = valid_hash

    result = LockedRequest.model_validate(
        canonical_data
    )

    assert result.requestHash == valid_hash


# --------------------------------------------------
# 9. Locked request immutability
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,new_value",
    [
        ("schemaVersion", "2.0"),
        ("requestId", "req_modified"),
        ("circleId", "circle_other"),
        ("requesterId", "kamal"),
        ("expectedSenderId", "dilini"),
        ("channel", "voice"),
        ("requestType", "other"),
        ("amountMinor", 100),
        ("currency", "LKR"),
        ("recipientName", "Different Recipient"),
        ("destinationAccount", "different-account"),
        ("description", "Modified request"),
        ("policyVersion", 2),
        ("createdAt", "2026-11-23T12:01:00Z"),
        ("requestHash", "0" * 64),
    ],
)
def test_locked_field_reassignment_rejected(
    locked_request,
    field,
    new_value,
):

    original = getattr(locked_request, field)

    with pytest.raises(ValidationError) as exc_info:

        setattr(locked_request, field, new_value)

    assert exc_info.value.errors()[0]["type"] == (
        "frozen_instance"
    )

    assert getattr(locked_request, field) == original


# --------------------------------------------------
# 10. Request integrity verification
# --------------------------------------------------

def test_original_locked_request_is_valid(
    locked_request,
):

    assert verify_request_integrity(
        locked_request
    ) is True


@pytest.mark.parametrize(
    "field,new_value",
    [
        (
            "requestId",
            "req_650e8400-e29b-41d4-a716-446655440000",
        ),
        ("circleId", "circle_other"),
        ("requesterId", "kamal"),
        ("expectedSenderId", "dilini"),
        ("channel", "voice"),
        ("requestType", "other"),
        ("amountMinor", 100),
        ("currency", "LKR"),
        ("recipientName", "Different Recipient"),
        ("destinationAccount", "different-account"),
        ("description", "Modified request"),
        ("policyVersion", 2),
        ("createdAt", "2026-11-23T12:01:00Z"),
    ],
)
def test_modified_canonical_field_detected(
    locked_request,
    field,
    new_value,
):

    modified = locked_request.model_copy(
        update={field: new_value}
    )

    assert calculate_request_hash(modified) != (
        locked_request.requestHash
    )

    assert verify_request_integrity(
        modified
    ) is False


def test_incorrect_stored_hash_detected(
    locked_request,
):

    modified = locked_request.model_copy(
        update={"requestHash": "0" * 64}
    )

    assert verify_request_integrity(
        modified
    ) is False


def test_integrity_verification_does_not_modify_request(
    locked_request,
):

    original = locked_request.model_dump()

    verify_request_integrity(locked_request)

    assert locked_request.model_dump() == original


def test_original_remains_valid_after_modified_copy(
    locked_request,
):

    modified = locked_request.model_copy(
        update={"amountMinor": 100}
    )

    assert verify_request_integrity(modified) is False

    assert verify_request_integrity(
        locked_request
    ) is True


def test_recomputed_hash_only_proves_consistency(
    locked_request,
):

    modified = locked_request.model_copy(
        update={"amountMinor": 100}
    )

    replacement_hash = calculate_request_hash(
        modified
    )

    modified = modified.model_copy(
        update={"requestHash": replacement_hash}
    )

    # An unkeyed hash cannot independently prove
    # authenticity when both values are replaced.

    assert verify_request_integrity(modified) is True

    assert modified.requestHash != (
        locked_request.requestHash
    )


# --------------------------------------------------
# 11. Defensive structural validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("schemaVersion", "2.0"),
        ("requestId", "invalid"),
        ("circleId", ""),
        ("requesterId", " "),
        ("expectedSenderId", None),
        ("channel", "unsupported"),
        ("requestType", ""),
        ("amountMinor", -100),
        ("amountMinor", "485000"),
        ("amountMinor", True),
        ("amountMinor", MAX_SAFE_INTEGER + 1),
        ("currency", " "),
        ("recipientName", 123),
        ("destinationAccount", ""),
        ("description", "a" * 281),
        ("policyVersion", 0),
        ("policyVersion", True),
        ("createdAt", "invalid"),
    ],
)
def test_invalid_canonical_values_rejected(
    locked_request,
    field,
    value,
):

    modified = locked_request.model_copy(
        update={field: value}
    )

    with pytest.raises(ValidationError):

        verify_request_integrity(modified)


@pytest.mark.parametrize(
    "invalid_hash",
    [
        "",
        "invalid-hash",
        "A" * 64,
        None,
        123,
    ],
)
def test_unchecked_invalid_hash_rejected(
    locked_request,
    invalid_hash,
):

    modified = locked_request.model_copy(
        update={"requestHash": invalid_hash}
    )

    with pytest.raises(ValidationError):

        verify_request_integrity(modified)


def test_invalid_canonical_request_cannot_be_locked(
    canonical_request,
):

    modified = canonical_request.model_copy(
        update={"amountMinor": -100}
    )

    with pytest.raises(ValidationError):

        lock_request(modified)


# --------------------------------------------------
# 12. Incorrect model types
# --------------------------------------------------

@pytest.mark.parametrize(
    "invalid_request",
    [None, {}, [], "request", 123],
)
def test_invalid_payload_input_type_rejected(
    invalid_request,
):

    with pytest.raises(TypeError):

        get_canonical_payload(invalid_request)


@pytest.mark.parametrize(
    "invalid_request",
    [None, {}, [], "request", 123],
)
def test_invalid_hash_input_type_rejected(
    invalid_request,
):

    with pytest.raises(TypeError):

        calculate_request_hash(invalid_request)


@pytest.mark.parametrize(
    "invalid_request",
    [None, {}, [], "request", 123],
)
def test_invalid_lock_input_type_rejected(
    invalid_request,
):

    with pytest.raises(TypeError):

        lock_request(invalid_request)


@pytest.mark.parametrize(
    "invalid_request",
    [None, {}, [], "request", 123],
)
def test_invalid_integrity_input_type_rejected(
    invalid_request,
):

    with pytest.raises(TypeError):

        verify_request_integrity(invalid_request)


def test_integrity_requires_locked_request(
    canonical_request,
):

    with pytest.raises(TypeError):

        verify_request_integrity(
            canonical_request
        )


# --------------------------------------------------
# 13. Unexpected locked request fields
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "delivered"),
        ("earlyCorroborationRequestedAt", None),
        ("challengeId", "ch_example"),
        ("challengeCommitment", "a" * 64),
        ("expiresAt", "2026-11-23T12:10:00Z"),
        ("outcome", "UNVERIFIED"),
        ("isFinal", False),
        ("receiptId", "rcpt_example"),
        ("unexpectedField", "unexpected"),
    ],
)
def test_unexpected_locked_fields_rejected(
    locked_request,
    field,
    value,
):

    payload = locked_request.model_dump()

    payload[field] = value

    with pytest.raises(ValidationError):

        LockedRequest.model_validate(payload)
