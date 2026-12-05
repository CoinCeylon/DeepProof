"""
DeepProof - Request Validation Service

Owner: Person 2
Reference: Integration Specification v5.4

Performs business validation of structurally valid
request creation inputs.

Authoritative membership, policy and device checks
are handled separately during service integration.
"""

from collections.abc import Collection

from request_management.app.models.request import (
    CreateRequestInput,
)


# --------------------------------------------------
# 1. Business validation exception
# --------------------------------------------------

class RequestBusinessValidationError(ValueError):

    def __init__(
        self,
        field_errors: dict[str, str],
    ):

        self.field_errors = dict(field_errors)

        super().__init__(
            "Request business validation failed."
        )


# --------------------------------------------------
# 2. Monetary field definitions
# --------------------------------------------------

MONETARY_FIELDS = (
    "amountMinor",
    "currency",
    "recipientName",
    "destinationAccount",
)


REQUIRED_MONEY_FIELDS = (
    "amountMinor",
    "currency",
    "destinationAccount",
)


# --------------------------------------------------
# 3. Request validation service
# --------------------------------------------------

def validate_request_business_rules(
    request: CreateRequestInput,
    *,
    requester_id: str,
    allowed_request_types: Collection[str],
    supported_currencies: Collection[str],
    recipient_required_types: Collection[str],
) -> None:
    """
    Validate business rules without modifying the
    original request input.

    The requester identity and configuration must
    originate from trusted backend sources.

    Raises:
        RequestBusinessValidationError:
            When one or more business rules fail.

        ValueError:
            When backend identity or configuration
            is missing or invalid.
    """

    # ----------------------------------------------
    # 3.1 Validate backend identity
    # ----------------------------------------------

    if (
        not isinstance(requester_id, str)
        or not requester_id.strip()
    ):
        raise ValueError(
            "A valid backend requester identity "
            "is required."
        )

    # ----------------------------------------------
    # 3.2 Validate backend configuration
    # ----------------------------------------------

    configurations = {
        "allowed_request_types": allowed_request_types,
        "supported_currencies": supported_currencies,
        "recipient_required_types": recipient_required_types,
    }

    for name, values in configurations.items():

        if (
            isinstance(values, (str, bytes))
            or not isinstance(values, Collection)
            or any(
                not isinstance(value, str)
                or not value.strip()
                for value in values
            )
        ):
            raise ValueError(
                f"Invalid backend configuration: {name}."
            )

    if not allowed_request_types:
        raise ValueError(
            "Allowed request types must be configured."
        )

    if (
        "money" in allowed_request_types
        and not supported_currencies
    ):
        raise ValueError(
            "Supported currencies must be configured "
            "when money requests are enabled."
        )

    if not set(recipient_required_types).issubset(
        set(allowed_request_types) & {"money"}
    ):
        raise ValueError(
            "Recipient-required types must be supported "
            "monetary request types."
        )

    field_errors: dict[str, str] = {}

    # ----------------------------------------------
    # 3.3 Validate expected sender selection
    # ----------------------------------------------

    if request.expectedSenderId == requester_id:

        field_errors["expectedSenderId"] = (
            "The requester cannot select themselves "
            "as the expected sender."
        )

    # ----------------------------------------------
    # 3.4 Validate supported request type
    # ----------------------------------------------

    if request.requestType not in allowed_request_types:

        field_errors["requestType"] = (
            "Unsupported request type."
        )

    # ----------------------------------------------
    # 3.5 Validate monetary requests
    # ----------------------------------------------

    elif request.requestType == "money":

        for field in REQUIRED_MONEY_FIELDS:

            if getattr(request, field) is None:

                field_errors[field] = (
                    f"{field} is required "
                    "for money requests."
                )

        if (
            request.currency is not None
            and request.currency not in supported_currencies
        ):

            field_errors["currency"] = (
                "Unsupported currency."
            )

        if (
            request.requestType in recipient_required_types
            and request.recipientName is None
        ):

            field_errors["recipientName"] = (
                "Recipient name is required "
                "for this request type."
            )

    # ----------------------------------------------
    # 3.6 Validate non-monetary requests
    # ----------------------------------------------

    else:

        for field in MONETARY_FIELDS:

            if getattr(request, field) is not None:

                field_errors[field] = (
                    f"{field} must be null "
                    "for non-money requests."
                )

    # ----------------------------------------------
    # 3.7 Return validation result
    # ----------------------------------------------

    if field_errors:

        raise RequestBusinessValidationError(
            field_errors
        )
