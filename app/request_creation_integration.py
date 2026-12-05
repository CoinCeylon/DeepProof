"""Authoritative Person 1 / Person 5 request creation integration."""

from app import database
from app.membership_service import get_circle_member

from request_management.app.services.request_creation_dependencies import (
    CreationDependencies,
    CreationMembership,
    CreationEligibility,
    CreationDependencyError,
)


def membership_lookup(*, circle_id, user_id, connection):
    record = get_circle_member(
        circle_id,
        user_id,
        connection=connection,
    )

    if record is None:
        return None

    if (
        record["circleId"] != circle_id
        or record["userId"] != user_id
    ):
        raise CreationDependencyError(
            "Inconsistent authoritative membership."
        )

    return CreationMembership(
        member_id=record["memberId"],
        user_id=record["userId"],
        circle_id=record["circleId"],
        active=record["status"] == "ACTIVE",
    )


def eligibility_lookup(
    *,
    circle_id,
    member_id,
    action,
    requester_id,
    policy_version,
    connection,
):
    from policy.services.eligibility_service import (
        check_eligibility,
    )

    if action != "SELECT_EXPECTED_SENDER":
        raise CreationDependencyError(
            "Unsupported request creation action."
        )

    result = check_eligibility(
        circle_id=circle_id,
        member_id=member_id,
        action=action,
        requester_id=requester_id,
        expected_policy_version=policy_version,
        connection=connection,
    )

    if type(result.eligible) is not bool:
        raise CreationDependencyError(
            "Malformed authoritative eligibility."
        )

    return CreationEligibility(
        eligible=result.eligible,
        reason_code=result.reason_code,
        policy_version=result.policy_version,
    )


def build_request_creation_dependencies(
    *,
    allowed_request_types,
    supported_currencies,
    recipient_required_types,
):
    def normalize(values):
        if isinstance(values, (str, bytes)):
            raise ValueError(
                "Configuration must be a collection."
            )

        try:
            entries = tuple(values)
        except TypeError:
            raise ValueError(
                "Configuration must be iterable."
            ) from None

        if any(
            not isinstance(value, str)
            or not value.strip()
            or value != value.strip()
            for value in entries
        ):
            raise ValueError(
                "Invalid configuration entry."
            )

        return frozenset(entries)

    types = normalize(allowed_request_types)
    currencies = normalize(supported_currencies)
    required = normalize(recipient_required_types)

    if not types:
        raise ValueError(
            "Allowed request types are required."
        )

    if "money" in types and not currencies:
        raise ValueError(
            "Supported currencies are required."
        )

    if not required.issubset(types & {"money"}):
        raise ValueError(
            "Invalid recipient requirements."
        )

    return CreationDependencies(
        connection_factory=database.get_connection,
        membership_lookup=membership_lookup,
        eligibility_lookup=eligibility_lookup,
        allowed_request_types=types,
        supported_currencies=currencies,
        recipient_required_types=required,
    )
