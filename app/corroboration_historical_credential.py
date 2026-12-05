"""Historical credential binding for accepted corroboration.

This module consumes authoritative credential history.
It does not issue credentials, derive commitments, verify
Midnight proofs, or authorize new corroborations.
"""

import sqlite3

from datetime import datetime, timedelta

from app import credential_registry


class HistoricalCredentialUnavailable(RuntimeError):
    """Historical credential binding cannot be established."""


def require_historical_credential(
    *,
    binding,
    verified_at,
    accepted_at,
    connection,
):
    """Validate the original version-one credential reference.

    The caller must own the historical read transaction.

    Legacy context-version-zero records are not assigned
    invented credential references.

    Returns the original credential record for version one,
    or None for a legacy version-zero context.
    """

    if (
        not isinstance(connection, sqlite3.Connection)
        or not connection.in_transaction
    ):
        raise HistoricalCredentialUnavailable(
            "Active historical transaction required"
        )

    try:
        version = binding.context_version

        if type(version) is not int:
            raise ValueError("Invalid context version")

        if version == 0:
            if any(
                getattr(binding, field) is not None
                for field in (
                    "credential_id",
                    "credential_commitment",
                    "commitment_version",
                    "credential_version",
                )
            ):
                raise ValueError(
                    "Unexpected legacy credential metadata"
                )

            return None

        if version != 1:
            raise ValueError(
                "Unsupported historical context version"
            )

        for instant in (verified_at, accepted_at):
            if (
                not isinstance(instant, datetime)
                or instant.utcoffset() != timedelta(0)
            ):
                raise ValueError(
                    "Invalid historical timestamp"
                )

        if verified_at > accepted_at:
            raise ValueError(
                "Invalid historical timestamp ordering"
            )

        expected = {
            "credentialId": binding.credential_id,
            "memberId": binding.member_id,
            "credentialCommitment": (
                binding.credential_commitment
            ),
            "commitmentVersion": (
                binding.commitment_version
            ),
            "credentialVersion": (
                binding.credential_version
            ),
        }

        for field in (
            "credentialId",
            "memberId",
            "credentialCommitment",
        ):
            value = expected[field]

            if (
                type(value) is not str
                or not value
                or value != value.strip()
            ):
                raise ValueError(
                    "Invalid historical credential identity"
                )

        for field in (
            "commitmentVersion",
            "credentialVersion",
        ):
            value = expected[field]

            if type(value) is not int or value < 1:
                raise ValueError(
                    "Invalid historical credential version"
                )

        record = credential_registry.get_credential_by_id(
            binding.credential_id,
            connection=connection,
        )

        if not isinstance(record, dict):
            raise ValueError(
                "Original credential record unavailable"
            )

        for field, value in expected.items():
            actual = record.get(field)

            if (
                type(actual) is not type(value)
                or actual != value
            ):
                raise ValueError(
                    "Historical credential binding mismatch: "
                    + field
                )

        for instant in (verified_at, accepted_at):
            valid = (
                credential_registry.is_credential_valid_at(
                    binding.credential_id,
                    instant,
                    connection=connection,
                )
            )

            if valid is not True:
                raise ValueError(
                    "Original credential validity "
                    "cannot be established"
                )

            historical = (
                credential_registry.get_member_credential_at(
                    binding.member_id,
                    instant,
                    connection=connection,
                )
            )

            if historical != record:
                raise ValueError(
                    "Historical credential identity "
                    "cannot be established uniquely"
                )

        if not connection.in_transaction:
            raise ValueError(
                "Historical transaction interrupted"
            )

        return dict(record)

    except Exception as exc:
        raise HistoricalCredentialUnavailable(
            "Historical credential binding unavailable"
        ) from exc