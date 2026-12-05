"""Authoritative historical credential reference contracts.

References contain public credential metadata only.

The caller remains responsible for authenticated identity,
request binding, proof verification and atomic evidence
persistence.
"""

import re

from app import clock
from app import credential_registry as registry
from app import membership_service as membership


REFERENCE_SCHEMA_VERSION = 1

REFERENCE_FIELDS = frozenset({
    "schemaVersion",
    "memberId",
    "credentialId",
    "credentialCommitment",
    "commitmentVersion",
    "credentialVersion",
    "observedAt",
})


class HistoricalCredentialError(RuntimeError):
    """Base historical credential exception."""


class HistoricalCredentialUnavailable(
    HistoricalCredentialError
):
    """Required credential history is unavailable."""


class HistoricalCredentialNotEligible(
    HistoricalCredentialError
):
    """Credential or membership is not eligible."""


def _require_transaction(connection):
    if not connection.in_transaction:
        raise ValueError(
            "Active caller-owned transaction required."
        )


def _require_identifier(value):
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
    ):
        raise ValueError(
            "Invalid authoritative identifier."
        )


def _eligible_member(member):
    return (
        member is not None
        and member["status"] == "ACTIVE"
        and "MEMBER" in member["roles"]
        and "CORROBORATE_REQUEST"
            in member["permissions"]
    )


def _supported_credential(record):
    return (
        record is not None
        and type(record["commitmentVersion"]) is int
        and record["commitmentVersion"] == 1
        and type(record["credentialVersion"]) is int
        and record["credentialVersion"] >= 1
        and isinstance(
            record["credentialCommitment"], str
        )
        and re.fullmatch(
            r"[0-9a-f]{64}",
            record["credentialCommitment"],
        ) is not None
    )


def capture_historical_credential_reference(
    *,
    member_id,
    credential_id,
    connection,
):
    """Capture credential eligibility at the current observation.

    Call inside the protected acceptance transaction.
    """

    _require_transaction(connection)

    _require_identifier(member_id)
    _require_identifier(credential_id)

    observed = clock.now()

    try:
        member = membership.get_member_by_id(
            member_id,
            connection=connection,
        )

        historical_member = (
            _get_historical_member(
                member_id,
                observed,
                connection,
            )
        )

        if historical_member != member:
            raise HistoricalCredentialUnavailable(
                "Membership history is inconsistent."
            )

        if not _eligible_member(member):
            raise HistoricalCredentialNotEligible(
                "Membership is not eligible."
            )

        record = registry.get_credential_by_id(
            credential_id,
            connection=connection,
        )

        if record is None:
            raise HistoricalCredentialUnavailable(
                "Credential does not exist."
            )

        if (
            record["memberId"] != member_id
            or not _supported_credential(record)
            or record["status"] != "ACTIVE"
            or not registry.is_credential_valid_at(
                credential_id,
                observed,
                connection=connection,
            )
        ):
            raise HistoricalCredentialNotEligible(
                "Credential is not eligible."
            )

    except (
        registry.CredentialRegistryError,
        membership.MembershipHistoryUnavailable,
    ) as error:
        raise HistoricalCredentialUnavailable(
            "Authoritative credential history unavailable."
        ) from error

    return {
        "schemaVersion": REFERENCE_SCHEMA_VERSION,
        "memberId": member_id,
        "credentialId": credential_id,
        "credentialCommitment": (
            record["credentialCommitment"]
        ),
        "commitmentVersion": record["commitmentVersion"],
        "credentialVersion": record["credentialVersion"],
        "observedAt": clock.format_internal_timestamp(
            observed
        ),
    }


def validate_historical_credential_reference(
    *,
    reference,
    member_id,
    credential_id,
    connection,
):
    """Validate an already persisted historical reference.

    This validates historical eligibility, not whether
    the associated proof was cryptographically verified.
    """

    _require_transaction(connection)

    _require_identifier(member_id)
    _require_identifier(credential_id)

    if not isinstance(reference, dict):
        return False

    if set(reference) != REFERENCE_FIELDS:
        return False

    if (
        type(reference["schemaVersion"]) is not int
        or reference["schemaVersion"] !=
            REFERENCE_SCHEMA_VERSION
        or reference["memberId"] != member_id
        or reference["credentialId"] != credential_id
        or not _supported_credential(reference)
    ):
        return False

    try:
        observed = clock.parse_internal_timestamp(
            reference["observedAt"]
        )

        if (
            clock.format_internal_timestamp(observed)
            != reference["observedAt"]
        ):
            return False

        if observed > clock.now():
            return False

    except (TypeError, ValueError):
        return False

    try:
        record = registry.get_credential_by_id(
            credential_id,
            connection=connection,
        )

        if record is None:
            raise HistoricalCredentialUnavailable(
                "Referenced credential is missing."
            )

        for field in (
            "memberId",
            "credentialId",
            "credentialCommitment",
            "commitmentVersion",
            "credentialVersion",
        ):
            if reference[field] != record[field]:
                return False

        if not registry.is_credential_valid_at(
            credential_id,
            observed,
            connection=connection,
        ):
            return False

        historical_member = (
            _get_historical_member(
                member_id,
                observed,
                connection,
            )
        )

        return _eligible_member(
            historical_member
        )

    except (
        registry.CredentialRegistryError,
        membership.MembershipHistoryUnavailable,
    ) as error:
        raise HistoricalCredentialUnavailable(
            "Authoritative historical credential "
            "validation unavailable."
        ) from error



def _get_historical_member(
    member_id,
    observed,
    connection,
):
    """Resolve historical membership using canonical identity."""

    member = membership.get_member_by_id(
        member_id,
        connection=connection,
    )

    if member is None:
        raise HistoricalCredentialUnavailable(
            "Authoritative membership is missing."
        )

    historical = membership.get_membership_at(
        circle_id=member["circleId"],
        user_id=member["userId"],
        checked_at=observed,
        connection=connection,
    )

    if historical is not None:
        if (
            historical["memberId"] != member_id
            or historical["circleId"] != member["circleId"]
            or historical["userId"] != member["userId"]
        ):
            raise HistoricalCredentialUnavailable(
                "Historical membership binding is inconsistent."
            )

    return historical
