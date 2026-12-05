"""
DeepProof - Request Input Model Tests

Owner: Person 2
Reference: Integration Specification v5.4

Tests structural validation of request creation inputs.
All request data in this file is synthetic test data.
"""

import pytest

from pydantic import ValidationError

from request_management.app.models.request import (
    CreateRequestInput,
    MAX_SAFE_INTEGER,
)


# --------------------------------------------------
# 1. Sample request fixtures
# --------------------------------------------------

@pytest.fixture
def sample_money_request():

    return {
        "circleId": "circle_perera",
        "expectedSenderId": "mum",
        "channel": "email",
        "requestType": "money",
        "description": (
            "Please confirm the request to transfer "
            "USD 4,850.00 to Northbridge Supplies "
            "for invoice NB-208."
        ),
        "amountMinor": 485000,
        "currency": "USD",
        "recipientName": "Northbridge Supplies",
        "destinationAccount": "example-account",
    }


# --------------------------------------------------
# 2. Valid request input tests
# --------------------------------------------------

def test_valid_money_request(sample_money_request):

    result = CreateRequestInput.model_validate(
        sample_money_request
    )

    assert result.circleId == "circle_perera"
    assert result.expectedSenderId == "mum"
    assert result.channel == "email"
    assert result.requestType == "money"
    assert result.amountMinor == 485000
    assert result.currency == "USD"
    assert result.recipientName == "Northbridge Supplies"
    assert result.destinationAccount == "example-account"


def test_request_input_preserved(sample_money_request):

    result = CreateRequestInput.model_validate(
        sample_money_request
    )

    assert result.model_dump() == sample_money_request


# --------------------------------------------------
# 3. Required field validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "circleId",
        "expectedSenderId",
        "channel",
        "requestType",
        "description",
    ],
)
def test_missing_required_field(
    sample_money_request,
    field,
):

    del sample_money_request[field]

    with pytest.raises(ValidationError):
        CreateRequestInput.model_validate(
            sample_money_request
        )


@pytest.mark.parametrize(
    "field",
    [
        "circleId",
        "expectedSenderId",
        "channel",
        "requestType",
        "description",
    ],
)
def test_null_required_field(
    sample_money_request,
    field,
):

    sample_money_request[field] = None

    with pytest.raises(ValidationError):
        CreateRequestInput.model_validate(
            sample_money_request
        )


# --------------------------------------------------
# 4. Request channel validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "channel",
    [
        "voice",
        "video",
        "text",
        "email",
    ],
)
def test_valid_request_channel(
    sample_money_request,
    channel,
):

    sample_money_request["channel"] = channel

    result = CreateRequestInput.model_validate(
        sample_money_request
    )

    assert result.channel == channel


@pytest.mark.parametrize(
    "channel",
    [
        "unknown",
        "EMAIL",
        "Email",
        "",
        " ",
        123,
        True,
        None,
    ],
)
def test_invalid_request_channel(
    sample_money_request,
    channel,
):

    sample_money_request["channel"] = channel

    with pytest.raises(ValidationError):
        CreateRequestInput.model_validate(
            sample_money_request
        )


# --------------------------------------------------
# 5. Empty and whitespace-only string validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "circleId",
        "expectedSenderId",
        "requestType",
        "description",
        "currency",
        "recipientName",
        "destinationAccount",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        "   ",
        "\t",
        "\n",
    ],
)
def test_blank_string_fields(
    sample_money_request,
    field,
    value,
):

    sample_money_request[field] = value

    with pytest.raises(ValidationError):
        CreateRequestInput.model_validate(
            sample_money_request
        )


# --------------------------------------------------
# 6. Description length validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "length",
    [1, 100, 279, 280],
)
def test_valid_description_length(
    sample_money_request,
    length,
):

    sample_money_request["description"] = "a" * length

    result = CreateRequestInput.model_validate(
        sample_money_request
    )

    assert len(result.description) == length


@pytest.mark.parametrize(
    "length",
    [281, 500, 1000],
)
def test_invalid_description_length(
    sample_money_request,
    length,
):

    sample_money_request["description"] = "a" * length

    with pytest.raises(ValidationError):
        CreateRequestInput.model_validate(
            sample_money_request
        )


def test_description_preserves_original_content(
    sample_money_request,
):

    description = "  Please confirm this request.  "

    sample_money_request["description"] = description

    result = CreateRequestInput.model_validate(
        sample_money_request
    )

    assert result.description == description


# --------------------------------------------------
# 7. Monetary amount validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "amount",
    [
        1,
        100,
        485000,
        MAX_SAFE_INTEGER,
    ],
)
def test_valid_amount_minor(
    sample_money_request,
    amount,
):

    sample_money_request["amountMinor"] = amount

    result = CreateRequestInput.model_validate(
        sample_money_request
    )

    assert result.amountMinor == amount
    assert type(result.amountMinor) is int


@pytest.mark.parametrize(
    "amount",
    [
        0,
        -1,
        -485000,
        MAX_SAFE_INTEGER + 1,
        485000.0,
        4850.50,
        "485000",
        True,
        False,
        [],
        {},
    ],
)
def test_invalid_amount_minor(
    sample_money_request,
    amount,
):

    sample_money_request["amountMinor"] = amount

    with pytest.raises(ValidationError):
        CreateRequestInput.model_validate(
            sample_money_request
        )


# --------------------------------------------------
# 8. Optional monetary field structure
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    ],
)
def test_optional_monetary_field_defaults_to_none(
    sample_money_request,
    field,
):

    # Structural validation only.
    # Conditional monetary requirements are tested
    # separately in the business validation layer.

    del sample_money_request[field]

    result = CreateRequestInput.model_validate(
        sample_money_request
    )

    assert getattr(result, field) is None


@pytest.mark.parametrize(
    "field",
    [
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    ],
)
def test_optional_monetary_field_accepts_null(
    sample_money_request,
    field,
):

    sample_money_request[field] = None

    result = CreateRequestInput.model_validate(
        sample_money_request
    )

    assert getattr(result, field) is None


# --------------------------------------------------
# 9. Strict string type validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "circleId",
        "expectedSenderId",
        "requestType",
        "description",
        "currency",
        "recipientName",
        "destinationAccount",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        123,
        1.5,
        True,
        [],
        {},
    ],
)
def test_invalid_string_field_type(
    sample_money_request,
    field,
    value,
):

    sample_money_request[field] = value

    with pytest.raises(ValidationError):
        CreateRequestInput.model_validate(
            sample_money_request
        )


# --------------------------------------------------
# 10. Backend-owned field protection
# --------------------------------------------------

@pytest.mark.parametrize(
    "field, value",
    [
        ("schemaVersion", "1.1"),
        (
            "requestId",
            "req_550e8400-e29b-41d4-a716-446655440000",
        ),
        ("requesterId", "alex"),
        ("policyVersion", 1),
        ("createdAt", "2026-11-23T12:00:00Z"),
        ("requestHash", "a" * 64),
        ("status", "confirmed"),
        ("earlyCorroborationRequestedAt", None),
        (
            "challengeId",
            "ch_550e8400-e29b-41d4-a716-446655440001",
        ),
        ("challengeCommitment", "b" * 64),
        ("expiresAt", "2026-11-23T12:10:00Z"),
        ("outcome", "DIRECTLY_AUTHORISED"),
        ("isFinal", True),
        ("unexpectedField", "test"),
    ],
)
def test_reject_backend_owned_and_unexpected_fields(
    sample_money_request,
    field,
    value,
):

    sample_money_request[field] = value

    with pytest.raises(ValidationError):
        CreateRequestInput.model_validate(
            sample_money_request
        )
