
"""
DeepProof - Canonical Request Tests

Owner: Person 2
Reference: Integration Specification v5.4

Tests the immutable canonical request model
and canonical request construction service.
"""

from uuid import UUID

import pytest
from pydantic import ValidationError

from request_management.app.models.request import (
    CanonicalRequest,
    CreateRequestInput,
    MAX_SAFE_INTEGER,
)

from request_management.app.services.canonical_request_service import (
    build_canonical_request,
    generate_request_id,
)

from request_management.app.services.request_validation_service import (
    RequestBusinessValidationError,
)


# --------------------------------------------------
# 1. Shared test constants
# --------------------------------------------------

EXPECTED_CANONICAL_FIELDS = {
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


FIXED_REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)


FIXED_CREATED_AT = "2026-11-23T12:00:00Z"


# --------------------------------------------------
# 2. Test fixtures
# --------------------------------------------------

@pytest.fixture
def money_input():

    return CreateRequestInput(
        circleId="circle_perera",
        expectedSenderId="mum",
        channel="email",
        requestType="money",
        amountMinor=485000,
        currency="USD",
        recipientName="Northbridge Supplies",
        destinationAccount="example-account",
        description=(
            "Please confirm the request to transfer "
            "USD 4,850.00 to Northbridge Supplies "
            "for invoice NB-208."
        ),
    )


@pytest.fixture
def non_money_input():

    return CreateRequestInput(
        circleId="circle_perera",
        expectedSenderId="mum",
        channel="text",
        requestType="other",
        description="Please confirm this message.",
    )


@pytest.fixture
def backend_arguments():

    return {
        "requester_id": "alex",
        "policy_version": 1,
        "created_at": FIXED_CREATED_AT,
        "allowed_request_types": {"money", "other"},
        "supported_currencies": {"USD", "LKR"},
        "recipient_required_types": {"money"},
    }


@pytest.fixture
def canonical_data(money_input):

    return {
        "schemaVersion": "1.1",
        "requestId": FIXED_REQUEST_ID,
        "requesterId": "alex",
        "policyVersion": 1,
        "createdAt": FIXED_CREATED_AT,
        **money_input.model_dump(),
    }


# --------------------------------------------------
# 3. Valid canonical request construction
# --------------------------------------------------

def test_build_valid_money_request(
    money_input,
    backend_arguments,
):

    result = build_canonical_request(
        money_input,
        **backend_arguments,
    )

    assert isinstance(result, CanonicalRequest)
    assert result.schemaVersion == "1.1"
    assert result.requesterId == "alex"
    assert result.expectedSenderId == "mum"
    assert result.amountMinor == 485000
    assert result.currency == "USD"
    assert result.policyVersion == 1
    assert result.createdAt == FIXED_CREATED_AT


def test_build_valid_non_money_request(
    non_money_input,
    backend_arguments,
):

    result = build_canonical_request(
        non_money_input,
        **backend_arguments,
    )

    assert result.requestType == "other"
    assert result.amountMinor is None
    assert result.currency is None
    assert result.recipientName is None
    assert result.destinationAccount is None


def test_exact_canonical_field_structure(
    money_input,
    backend_arguments,
):

    result = build_canonical_request(
        money_input,
        **backend_arguments,
    )

    payload = result.model_dump(mode="json")

    assert len(payload) == 14
    assert set(payload) == EXPECTED_CANONICAL_FIELDS


def test_all_client_fields_are_preserved(
    money_input,
    backend_arguments,
):

    result = build_canonical_request(
        money_input,
        **backend_arguments,
    )

    for field, value in money_input.model_dump().items():

        assert getattr(result, field) == value


def test_non_money_explicit_null_fields(
    non_money_input,
    backend_arguments,
):

    result = build_canonical_request(
        non_money_input,
        **backend_arguments,
    )

    payload = result.model_dump(mode="json")

    for field in (
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    ):

        assert field in payload
        assert payload[field] is None


def test_exact_fixed_canonical_request(
    monkeypatch,
    money_input,
    backend_arguments,
    canonical_data,
):

    monkeypatch.setattr(
        "request_management.app.services.canonical_request_service."
        "generate_request_id",
        lambda: FIXED_REQUEST_ID,
    )

    result = build_canonical_request(
        money_input,
        **backend_arguments,
    )

    assert result.model_dump() == canonical_data


# --------------------------------------------------
# 4. Request identifier generation
# --------------------------------------------------

def test_generated_request_id_prefix():

    assert generate_request_id().startswith("req_")


def test_generated_request_id_uuid_format():

    request_id = generate_request_id()

    uuid_value = UUID(request_id.removeprefix("req_"))

    assert request_id == f"req_{uuid_value}"


def test_generated_request_id_uuid_version():

    request_id = generate_request_id()

    uuid_value = UUID(request_id.removeprefix("req_"))

    assert uuid_value.version == 4


def test_generated_request_ids_are_distinct():

    request_ids = {
        generate_request_id()
        for _ in range(100)
    }

    assert len(request_ids) == 100


def test_separate_requests_receive_distinct_ids(
    money_input,
    backend_arguments,
):

    first = build_canonical_request(
        money_input,
        **backend_arguments,
    )

    second = build_canonical_request(
        money_input,
        **backend_arguments,
    )

    assert first.requestId != second.requestId


@pytest.mark.parametrize(
    "invalid_id",
    [
        "",
        "req_123",
        "request_550e8400-e29b-41d4-a716-446655440000",
        "550e8400-e29b-41d4-a716-446655440000",
        "req_zzzzzzzz-e29b-41d4-a716-446655440000",
        FIXED_REQUEST_ID + "extra",
        " " + FIXED_REQUEST_ID,
        None,
        123,
    ],
)
def test_invalid_request_id_rejected(
    canonical_data,
    invalid_id,
):

    canonical_data["requestId"] = invalid_id

    with pytest.raises(ValidationError):

        CanonicalRequest.model_validate(canonical_data)


# --------------------------------------------------
# 5. Required canonical fields
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    sorted(EXPECTED_CANONICAL_FIELDS),
)
def test_missing_canonical_field_rejected(
    canonical_data,
    field,
):

    canonical_data.pop(field)

    with pytest.raises(ValidationError) as exc_info:

        CanonicalRequest.model_validate(canonical_data)

    assert any(
        error["loc"] == (field,)
        and error["type"] == "missing"
        for error in exc_info.value.errors()
    )


@pytest.mark.parametrize(
    "field",
    sorted(
        EXPECTED_CANONICAL_FIELDS
        - {
            "amountMinor",
            "currency",
            "recipientName",
            "destinationAccount",
        }
    ),
)
def test_required_non_nullable_field_rejects_null(
    canonical_data,
    field,
):

    canonical_data[field] = None

    with pytest.raises(ValidationError):

        CanonicalRequest.model_validate(canonical_data)


# --------------------------------------------------
# 6. Schema version validation
# --------------------------------------------------

def test_valid_schema_version(canonical_data):

    result = CanonicalRequest.model_validate(
        canonical_data
    )

    assert result.schemaVersion == "1.1"


@pytest.mark.parametrize(
    "invalid_version",
    [
        "1.0",
        "2.0",
        "1",
        "",
        " 1.1 ",
        1,
        1.1,
        True,
        None,
    ],
)
def test_invalid_schema_version_rejected(
    canonical_data,
    invalid_version,
):

    canonical_data["schemaVersion"] = invalid_version

    with pytest.raises(ValidationError):

        CanonicalRequest.model_validate(canonical_data)


# --------------------------------------------------
# 7. Policy version validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "version",
    [1, 2, 100, MAX_SAFE_INTEGER],
)
def test_valid_policy_version(
    canonical_data,
    version,
):

    canonical_data["policyVersion"] = version

    result = CanonicalRequest.model_validate(
        canonical_data
    )

    assert result.policyVersion == version


@pytest.mark.parametrize(
    "invalid_version",
    [
        0,
        -1,
        MAX_SAFE_INTEGER + 1,
        1.0,
        1.5,
        "1",
        True,
        False,
        None,
        [],
        {},
    ],
)
def test_invalid_policy_version_rejected(
    canonical_data,
    invalid_version,
):

    canonical_data["policyVersion"] = invalid_version

    with pytest.raises(ValidationError):

        CanonicalRequest.model_validate(canonical_data)


# --------------------------------------------------
# 8. UTC timestamp validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "timestamp",
    [
        "2026-11-23T12:00:00Z",
        "2028-02-29T12:00:00Z",
        "2026-01-01T00:00:00Z",
        "2026-12-31T23:59:59Z",
    ],
)
def test_valid_created_at(
    canonical_data,
    timestamp,
):

    canonical_data["createdAt"] = timestamp

    result = CanonicalRequest.model_validate(
        canonical_data
    )

    assert result.createdAt == timestamp


@pytest.mark.parametrize(
    "timestamp",
    [
        "2026-02-29T12:00:00Z",
        "2026-13-01T12:00:00Z",
        "2026-04-31T12:00:00Z",
        "2026-11-23T24:00:00Z",
        "2026-11-23T12:60:00Z",
        "2026-11-23T12:00:60Z",
        "2026-11-23T12:00:00+00:00",
        "2026-11-23T12:00:00.123Z",
        "2026-11-23 12:00:00Z",
        "2026-11-23T12:00:00",
        "2026-11-23T12:00:00z",
        "2026-11-23",
        "",
        None,
        123,
    ],
)
def test_invalid_created_at_rejected(
    canonical_data,
    timestamp,
):

    canonical_data["createdAt"] = timestamp

    with pytest.raises(ValidationError):

        CanonicalRequest.model_validate(canonical_data)


# --------------------------------------------------
# 9. Canonical request immutability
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
        ("description", "Modified description"),
        ("policyVersion", 2),
        ("createdAt", "2026-11-23T12:01:00Z"),
    ],
)
def test_canonical_field_reassignment_rejected(
    canonical_data,
    field,
    new_value,
):

    result = CanonicalRequest.model_validate(
        canonical_data
    )

    original_value = getattr(result, field)

    with pytest.raises(ValidationError) as exc_info:

        setattr(result, field, new_value)

    assert exc_info.value.errors()[0]["type"] == (
        "frozen_instance"
    )

    assert getattr(result, field) == original_value


def test_dump_mutation_does_not_modify_model(
    canonical_data,
):

    result = CanonicalRequest.model_validate(
        canonical_data
    )

    payload = result.model_dump()

    payload["amountMinor"] = 100

    assert result.amountMinor == 485000


# --------------------------------------------------
# 10. Unexpected canonical fields
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("requestHash", "a" * 64),
        ("status", "delivered"),
        ("earlyCorroborationRequestedAt", None),
        ("challengeId", "ch_example"),
        ("challengeCommitment", "a" * 64),
        ("issuedAt", FIXED_CREATED_AT),
        ("expiresAt", "2026-11-23T12:10:00Z"),
        ("outcome", "UNVERIFIED"),
        ("isFinal", False),
        ("finalisedAt", None),
        ("receiptId", "rcpt_example"),
        ("cardanoCommitment", "a" * 64),
        ("unexpectedField", "unexpected"),
    ],
)
def test_unexpected_canonical_field_rejected(
    canonical_data,
    field,
    value,
):

    canonical_data[field] = value

    with pytest.raises(ValidationError) as exc_info:

        CanonicalRequest.model_validate(canonical_data)

    assert any(
        error["loc"] == (field,)
        and error["type"] == "extra_forbidden"
        for error in exc_info.value.errors()
    )


# --------------------------------------------------
# 11. Business validation enforcement
# --------------------------------------------------

def test_self_selection_rejected(
    money_input,
    backend_arguments,
):

    backend_arguments["requester_id"] = "mum"

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        build_canonical_request(
            money_input,
            **backend_arguments,
        )

    assert "expectedSenderId" in (
        exc_info.value.field_errors
    )


def test_unsupported_request_type_rejected(
    money_input,
    backend_arguments,
):

    money_input.requestType = "unsupported"

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        build_canonical_request(
            money_input,
            **backend_arguments,
        )

    assert "requestType" in (
        exc_info.value.field_errors
    )


@pytest.mark.parametrize(
    "field",
    [
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    ],
)
def test_missing_required_money_value_rejected(
    money_input,
    backend_arguments,
    field,
):

    setattr(money_input, field, None)

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        build_canonical_request(
            money_input,
            **backend_arguments,
        )

    assert field in exc_info.value.field_errors


def test_unsupported_currency_rejected(
    money_input,
    backend_arguments,
):

    money_input.currency = "EUR"

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        build_canonical_request(
            money_input,
            **backend_arguments,
        )

    assert "currency" in exc_info.value.field_errors


@pytest.mark.parametrize(
    "field,value",
    [
        ("amountMinor", 100),
        ("currency", "USD"),
        ("recipientName", "Example Recipient"),
        ("destinationAccount", "example-account"),
    ],
)
def test_non_money_request_rejects_monetary_values(
    non_money_input,
    backend_arguments,
    field,
    value,
):

    setattr(non_money_input, field, value)

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        build_canonical_request(
            non_money_input,
            **backend_arguments,
        )

    assert field in exc_info.value.field_errors


# --------------------------------------------------
# 12. Defensive input revalidation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("amountMinor", -1),
        ("amountMinor", 0),
        ("amountMinor", "485000"),
        ("amountMinor", True),
        ("amountMinor", MAX_SAFE_INTEGER + 1),
        ("description", ""),
        ("description", "   "),
        ("description", "a" * 281),
        ("channel", "unsupported"),
        ("circleId", ""),
        ("expectedSenderId", None),
        ("currency", "   "),
    ],
)
def test_modified_invalid_input_rejected(
    money_input,
    backend_arguments,
    field,
    value,
):

    setattr(money_input, field, value)

    with pytest.raises(ValidationError):

        build_canonical_request(
            money_input,
            **backend_arguments,
        )


# --------------------------------------------------
# 13. Backend-owned value validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "requester_id",
    [
        None,
        "",
        " ",
        123,
        True,
        [],
        {},
    ],
)
def test_invalid_backend_requester_rejected(
    money_input,
    backend_arguments,
    requester_id,
):

    backend_arguments["requester_id"] = requester_id

    with pytest.raises(ValueError):

        build_canonical_request(
            money_input,
            **backend_arguments,
        )


@pytest.mark.parametrize(
    "policy_version",
    [0, -1, "1", True, None, MAX_SAFE_INTEGER + 1],
)
def test_invalid_backend_policy_version_rejected(
    money_input,
    backend_arguments,
    policy_version,
):

    backend_arguments["policy_version"] = policy_version

    with pytest.raises(ValidationError):

        build_canonical_request(
            money_input,
            **backend_arguments,
        )


@pytest.mark.parametrize(
    "created_at",
    [
        "",
        None,
        "2026-02-29T12:00:00Z",
        "2026-11-23T12:00:00+00:00",
    ],
)
def test_invalid_backend_timestamp_rejected(
    money_input,
    backend_arguments,
    created_at,
):

    backend_arguments["created_at"] = created_at

    with pytest.raises(ValidationError):

        build_canonical_request(
            money_input,
            **backend_arguments,
        )


# --------------------------------------------------
# 14. Original input preservation
# --------------------------------------------------

def test_original_input_not_modified(
    money_input,
    backend_arguments,
):

    original = money_input.model_dump()

    build_canonical_request(
        money_input,
        **backend_arguments,
    )

    assert money_input.model_dump() == original


def test_original_input_preserved_after_failure(
    money_input,
    backend_arguments,
):

    money_input.currency = "EUR"

    original = money_input.model_dump()

    with pytest.raises(
        RequestBusinessValidationError
    ):

        build_canonical_request(
            money_input,
            **backend_arguments,
        )

    assert money_input.model_dump() == original


def test_description_whitespace_preserved(
    money_input,
    backend_arguments,
):

    money_input.description = "  Please confirm.  "

    result = build_canonical_request(
        money_input,
        **backend_arguments,
    )

    assert result.description == "  Please confirm.  "


def test_recipient_name_preserved(
    money_input,
    backend_arguments,
):

    money_input.recipientName = "Northbridge  Supplies"

    result = build_canonical_request(
        money_input,
        **backend_arguments,
    )

    assert result.recipientName == "Northbridge  Supplies"


def test_input_mutation_after_construction(
    money_input,
    backend_arguments,
):

    result = build_canonical_request(
        money_input,
        **backend_arguments,
    )

    money_input.amountMinor = 100
    money_input.description = "Modified request"

    assert result.amountMinor == 485000
    assert result.description != "Modified request"


def test_backend_configuration_not_modified(
    money_input,
    backend_arguments,
):

    original = {
        key: value.copy()
        if isinstance(value, set)
        else value
        for key, value in backend_arguments.items()
    }

    build_canonical_request(
        money_input,
        **backend_arguments,
    )

    assert backend_arguments == original
