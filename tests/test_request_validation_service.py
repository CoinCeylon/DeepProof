
"""
DeepProof - Request Business Validation Tests

Owner: Person 2
Reference: Integration Specification v5.4

Tests conditional request validation, backend
configuration, field-specific errors and preservation
of original request content.

All request data and configurations are synthetic
and intended for local testing only.
"""

from copy import deepcopy

import pytest

from request_management.app.models.request import (
    CreateRequestInput,
)

from request_management.app.services.request_validation_service import (
    RequestBusinessValidationError,
    validate_request_business_rules,
)


# --------------------------------------------------
# 1. Sample fixtures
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


@pytest.fixture
def sample_non_money_request():

    return {
        "circleId": "circle_perera",
        "expectedSenderId": "mum",
        "channel": "text",
        "requestType": "other",
        "description": "Please confirm this message.",
        "amountMinor": None,
        "currency": None,
        "recipientName": None,
        "destinationAccount": None,
    }


@pytest.fixture
def validation_config():

    # Temporary test configuration.
    # Not the final agreed production configuration.

    return {
        "requester_id": "alex",
        "allowed_request_types": {"money", "other"},
        "supported_currencies": {"USD", "LKR"},
        "recipient_required_types": {"money"},
    }


# --------------------------------------------------
# 2. Successful business validation
# --------------------------------------------------

def test_valid_money_request(
    sample_money_request,
    validation_config,
):

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    result = validate_request_business_rules(
        request,
        **validation_config,
    )

    assert result is None


def test_valid_non_money_request(
    sample_non_money_request,
    validation_config,
):

    request = CreateRequestInput.model_validate(
        sample_non_money_request
    )

    result = validate_request_business_rules(
        request,
        **validation_config,
    )

    assert result is None


def test_non_money_request_with_omitted_fields(
    sample_non_money_request,
    validation_config,
):

    for field in (
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    ):
        del sample_non_money_request[field]

    request = CreateRequestInput.model_validate(
        sample_non_money_request
    )

    result = validate_request_business_rules(
        request,
        **validation_config,
    )

    assert result is None


# --------------------------------------------------
# 3. Expected sender validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "request_type",
    ["money", "other"],
)
def test_requester_cannot_select_themselves(
    sample_money_request,
    sample_non_money_request,
    validation_config,
    request_type,
):

    data = (
        sample_money_request
        if request_type == "money"
        else sample_non_money_request
    )

    data["expectedSenderId"] = "alex"

    request = CreateRequestInput.model_validate(data)

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        validate_request_business_rules(
            request,
            **validation_config,
        )

    assert set(exc_info.value.field_errors) == {
        "expectedSenderId"
    }


# --------------------------------------------------
# 4. Request type validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "request_type",
    [
        "unknown",
        "MONEY",
        "Money",
        "bank_transfer",
        "unsupported",
    ],
)
def test_unsupported_request_type(
    sample_money_request,
    validation_config,
    request_type,
):

    sample_money_request["requestType"] = request_type

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        validate_request_business_rules(
            request,
            **validation_config,
        )

    assert set(exc_info.value.field_errors) == {
        "requestType"
    }


def test_request_type_configuration_is_respected(
    sample_non_money_request,
    validation_config,
):

    sample_non_money_request["requestType"] = "message"

    validation_config["allowed_request_types"] = {
        "money",
        "message",
    }

    request = CreateRequestInput.model_validate(
        sample_non_money_request
    )

    assert validate_request_business_rules(
        request,
        **validation_config,
    ) is None


# --------------------------------------------------
# 5. Required monetary fields
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "amountMinor",
        "currency",
        "destinationAccount",
        "recipientName",
    ],
)
@pytest.mark.parametrize(
    "missing_mode",
    ["null", "omitted"],
)
def test_required_money_fields(
    sample_money_request,
    validation_config,
    field,
    missing_mode,
):

    if missing_mode == "null":
        sample_money_request[field] = None
    else:
        del sample_money_request[field]

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        validate_request_business_rules(
            request,
            **validation_config,
        )

    assert set(exc_info.value.field_errors) == {field}


def test_all_required_money_fields_missing(
    sample_money_request,
    validation_config,
):

    monetary_fields = {
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    }

    for field in monetary_fields:
        sample_money_request[field] = None

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        validate_request_business_rules(
            request,
            **validation_config,
        )

    assert set(
        exc_info.value.field_errors
    ) == monetary_fields


def test_recipient_can_be_optional_by_configuration(
    sample_money_request,
    validation_config,
):

    sample_money_request["recipientName"] = None

    validation_config["recipient_required_types"] = set()

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    assert validate_request_business_rules(
        request,
        **validation_config,
    ) is None


# --------------------------------------------------
# 6. Supported currency validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "currency",
    ["USD", "LKR"],
)
def test_supported_currency(
    sample_money_request,
    validation_config,
    currency,
):

    sample_money_request["currency"] = currency

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    assert validate_request_business_rules(
        request,
        **validation_config,
    ) is None


@pytest.mark.parametrize(
    "currency",
    [
        "EUR",
        "GBP",
        "usd",
        "lkr",
        "INVALID",
        " USD ",
    ],
)
def test_unsupported_currency(
    sample_money_request,
    validation_config,
    currency,
):

    sample_money_request["currency"] = currency

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        validate_request_business_rules(
            request,
            **validation_config,
        )

    assert set(exc_info.value.field_errors) == {
        "currency"
    }

    assert exc_info.value.field_errors["currency"] == (
        "Unsupported currency."
    )


def test_currency_configuration_is_respected(
    sample_money_request,
    validation_config,
):

    sample_money_request["currency"] = "EUR"

    validation_config["supported_currencies"] = {
        "EUR"
    }

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    assert validate_request_business_rules(
        request,
        **validation_config,
    ) is None


# --------------------------------------------------
# 7. Non-monetary request validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field, value",
    [
        ("amountMinor", 100),
        ("currency", "USD"),
        ("recipientName", "Example Recipient"),
        ("destinationAccount", "example-account"),
    ],
)
def test_non_money_rejects_monetary_fields(
    sample_non_money_request,
    validation_config,
    field,
    value,
):

    sample_non_money_request[field] = value

    request = CreateRequestInput.model_validate(
        sample_non_money_request
    )

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        validate_request_business_rules(
            request,
            **validation_config,
        )

    assert set(exc_info.value.field_errors) == {field}


def test_non_money_rejects_all_monetary_fields(
    sample_non_money_request,
    validation_config,
):

    sample_non_money_request.update({
        "amountMinor": 100,
        "currency": "USD",
        "recipientName": "Example Recipient",
        "destinationAccount": "example-account",
    })

    request = CreateRequestInput.model_validate(
        sample_non_money_request
    )

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        validate_request_business_rules(
            request,
            **validation_config,
        )

    assert set(exc_info.value.field_errors) == {
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    }


# --------------------------------------------------
# 8. Multiple simultaneous validation errors
# --------------------------------------------------

def test_multiple_business_errors(
    sample_money_request,
    validation_config,
):

    sample_money_request.update({
        "expectedSenderId": "alex",
        "amountMinor": None,
        "currency": "INVALID",
        "recipientName": None,
        "destinationAccount": None,
    })

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        validate_request_business_rules(
            request,
            **validation_config,
        )

    assert set(exc_info.value.field_errors) == {
        "expectedSenderId",
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    }


def test_invalid_type_and_self_selection(
    sample_money_request,
    validation_config,
):

    sample_money_request.update({
        "requestType": "unknown",
        "expectedSenderId": "alex",
    })

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    with pytest.raises(
        RequestBusinessValidationError
    ) as exc_info:

        validate_request_business_rules(
            request,
            **validation_config,
        )

    assert set(exc_info.value.field_errors) == {
        "requestType",
        "expectedSenderId",
    }


# --------------------------------------------------
# 9. Invalid backend requester identity
# --------------------------------------------------

@pytest.mark.parametrize(
    "requester_id",
    [
        None,
        "",
        " ",
        "\t",
        123,
        True,
        [],
        {},
    ],
)
def test_invalid_backend_requester_identity(
    sample_money_request,
    validation_config,
    requester_id,
):

    validation_config["requester_id"] = requester_id

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    with pytest.raises(ValueError) as exc_info:

        validate_request_business_rules(
            request,
            **validation_config,
        )

    assert not isinstance(
        exc_info.value,
        RequestBusinessValidationError,
    )


# --------------------------------------------------
# 10. Invalid backend configuration
# --------------------------------------------------

@pytest.mark.parametrize(
    "configuration_field",
    [
        "allowed_request_types",
        "supported_currencies",
        "recipient_required_types",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        "money",
        b"money",
        123,
        True,
        [123],
        [None],
        [""],
        [" "],
    ],
)
def test_invalid_backend_configuration(
    sample_money_request,
    validation_config,
    configuration_field,
    invalid_value,
):

    validation_config[
        configuration_field
    ] = invalid_value

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    with pytest.raises(ValueError) as exc_info:

        validate_request_business_rules(
            request,
            **validation_config,
        )

    assert not isinstance(
        exc_info.value,
        RequestBusinessValidationError,
    )


def test_empty_allowed_request_types(
    sample_money_request,
    validation_config,
):

    validation_config["allowed_request_types"] = set()

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    with pytest.raises(
        ValueError,
        match="Allowed request types must be configured",
    ):

        validate_request_business_rules(
            request,
            **validation_config,
        )


def test_empty_currencies_when_money_enabled(
    sample_money_request,
    validation_config,
):

    validation_config["supported_currencies"] = set()

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    with pytest.raises(
        ValueError,
        match="Supported currencies must be configured",
    ):

        validate_request_business_rules(
            request,
            **validation_config,
        )


@pytest.mark.parametrize(
    "recipient_types",
    [
        {"other"},
        {"unknown"},
        {"money", "other"},
    ],
)
def test_invalid_recipient_required_configuration(
    sample_money_request,
    validation_config,
    recipient_types,
):

    validation_config[
        "recipient_required_types"
    ] = recipient_types

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    with pytest.raises(
        ValueError,
        match="Recipient-required types",
    ):

        validate_request_business_rules(
            request,
            **validation_config,
        )


def test_non_money_only_configuration(
    sample_non_money_request,
    validation_config,
):

    validation_config.update({
        "allowed_request_types": {"other"},
        "supported_currencies": set(),
        "recipient_required_types": set(),
    })

    request = CreateRequestInput.model_validate(
        sample_non_money_request
    )

    assert validate_request_business_rules(
        request,
        **validation_config,
    ) is None


# --------------------------------------------------
# 11. Request content preservation
# --------------------------------------------------

def test_successful_validation_preserves_request(
    sample_money_request,
    validation_config,
):

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    original = deepcopy(request.model_dump())

    validate_request_business_rules(
        request,
        **validation_config,
    )

    assert request.model_dump() == original


def test_failed_validation_preserves_request(
    sample_money_request,
    validation_config,
):

    sample_money_request["currency"] = "INVALID"

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    original = deepcopy(request.model_dump())

    with pytest.raises(RequestBusinessValidationError):

        validate_request_business_rules(
            request,
            **validation_config,
        )

    assert request.model_dump() == original


def test_validation_preserves_configuration(
    sample_money_request,
    validation_config,
):

    original = deepcopy(validation_config)

    request = CreateRequestInput.model_validate(
        sample_money_request
    )

    validate_request_business_rules(
        request,
        **validation_config,
    )

    assert validation_config == original


# --------------------------------------------------
# 12. Business validation exception behaviour
# --------------------------------------------------

def test_business_error_preserves_field_errors():

    errors = {
        "currency": "Unsupported currency."
    }

    exception = RequestBusinessValidationError(errors)

    assert exception.field_errors == errors

    assert str(exception) == (
        "Request business validation failed."
    )


def test_business_error_copies_original_dictionary():

    errors = {
        "currency": "Unsupported currency."
    }

    exception = RequestBusinessValidationError(errors)

    errors["amountMinor"] = "Amount required."

    assert exception.field_errors == {
        "currency": "Unsupported currency."
    }
