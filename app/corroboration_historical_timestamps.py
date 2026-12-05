"""Internal historical timestamp validation.

Public evidence timestamps retain canonical whole-second precision.
Authoritative observations retain microsecond precision.
"""

from datetime import datetime, timedelta

from . import clock


class HistoricalTimestampError(ValueError):
    """Historical timestamp binding cannot be established."""


def require_utc_datetime(value):
    if (
        not isinstance(value, datetime)
        or value.utcoffset() != timedelta(0)
    ):
        raise HistoricalTimestampError(
            "Authoritative UTC datetime required"
        )

    return value


def require_public_timestamp(value):
    try:
        parsed = clock.parse_internal_timestamp(value)

        if clock.format_timestamp(parsed) != value:
            raise ValueError("Noncanonical public timestamp")

        return parsed

    except (ValueError, TypeError) as exc:
        raise HistoricalTimestampError(
            "Invalid public timestamp"
        ) from exc


def require_precise_observation(reference):
    if not isinstance(reference, dict):
        raise HistoricalTimestampError(
            "Historical reference required"
        )

    try:
        value = reference["observedAt"]
        parsed = clock.parse_internal_timestamp(value)

        if clock.format_internal_timestamp(parsed) != value:
            raise ValueError("Noncanonical observation")

        return parsed

    except (KeyError, ValueError, TypeError) as exc:
        raise HistoricalTimestampError(
            "Invalid historical observation"
        ) from exc


def require_timestamp_binding(
    *,
    public_timestamp,
    reference,
):
    public = require_public_timestamp(public_timestamp)
    observed = require_precise_observation(reference)

    if clock.format_timestamp(observed) != public_timestamp:
        raise HistoricalTimestampError(
            "Historical observation does not match public timestamp"
        )

    return public, observed


def validate_historical_timestamp_order(
    *,
    http_received_at,
    proof_verified_at,
    policy_evaluated_at,
    signed_at,
    evidence_received_at,
    accepted_at,
    expires_at,
    signing_reference,
    credential_reference,
    acceptance_reference,
):
    http_received = require_utc_datetime(http_received_at)
    proof_verified = require_utc_datetime(proof_verified_at)
    policy_evaluated = require_utc_datetime(policy_evaluated_at)

    signed, signing_observed = require_timestamp_binding(
        public_timestamp=signed_at,
        reference=signing_reference,
    )

    accepted, acceptance_observed = require_timestamp_binding(
        public_timestamp=accepted_at,
        reference=acceptance_reference,
    )

    credential_observed = require_precise_observation(
        credential_reference
    )

    received = require_public_timestamp(evidence_received_at)
    expires = require_public_timestamp(expires_at)

    if not (
        http_received
        <= proof_verified
        <= policy_evaluated
        <= signing_observed
        <= credential_observed
        <= acceptance_observed
        < expires
    ):
        raise HistoricalTimestampError(
            "Invalid authoritative observation ordering"
        )

    if not (
        signed <= received <= accepted < expires
    ):
        raise HistoricalTimestampError(
            "Invalid public evidence timestamp ordering"
        )

    if clock.format_timestamp(http_received) > signed_at:
        raise HistoricalTimestampError(
            "Signing precedes original submission"
        )

    if acceptance_observed > clock.now():
        raise HistoricalTimestampError(
            "Historical acceptance is in the future"
        )

    return {
        "signingObservedAt": signing_observed,
        "credentialObservedAt": credential_observed,
        "acceptanceObservedAt": acceptance_observed,
    }
