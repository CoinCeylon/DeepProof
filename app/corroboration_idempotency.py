
"""Independent corroboration submission identity persistence.

Candidate integration boundary only.

Authentication, HTTP parsing, authoritative context creation,
transaction ownership and production migration remain external.
"""

import hashlib
import re
import sqlite3

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

import rfc8785


class IdempotencyConflict(ValueError):
    """An existing key is bound to a different submission."""


class IdempotencyUnavailable(RuntimeError):
    """Submission identity persistence is unavailable."""


@dataclass(frozen=True)
class SubmissionIdentity:
    submission_id: str
    received_at: datetime


_KEY_PATTERN = re.compile(
    r"[A-Za-z0-9._~-]{16,128}"
)

_PROOF_FIELDS = frozenset({
    "proof",
    "circle_id",
    "action",
    "request_id",
    "request_hash",
    "challenge_id",
    "challenge_commitment",
    "policy_version",
    "response",
})


def _require_transaction(connection):
    if not isinstance(connection, sqlite3.Connection):
        raise IdempotencyUnavailable(
            "SQLite connection required"
        )

    if not connection.in_transaction:
        raise IdempotencyUnavailable(
            "Active caller-owned transaction required"
        )


def _require_identifier(value):
    if (
        type(value) is not str
        or not value
        or value != value.strip()
        or len(value) > 256
    ):
        raise ValueError("Invalid submission identity field")

    return value


def _require_key(value):
    if (
        type(value) is not str
        or _KEY_PATTERN.fullmatch(value) is None
    ):
        raise ValueError("Invalid idempotency key")

    return value


def _require_submission_id(value):
    if type(value) is not str or not value.startswith("sub_"):
        raise ValueError("Invalid submission identifier")

    try:
        parsed = UUID(value[4:])

    except (ValueError, AttributeError) as exc:
        raise ValueError(
            "Invalid submission identifier"
        ) from exc

    if parsed.version != 4 or value != "sub_" + str(parsed):
        raise ValueError("Invalid submission identifier")

    return value


def _timestamp_text(value):
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timedelta(0)
        or value.microsecond != 0
    ):
        raise ValueError(
            "UTC second-precision timestamp required"
        )

    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_timestamp(value):
    parsed = datetime.strptime(
        value,
        "%Y-%m-%dT%H:%M:%SZ",
    ).replace(tzinfo=timezone.utc)

    if _timestamp_text(parsed) != value:
        raise ValueError("Noncanonical stored timestamp")

    return parsed


def submission_digest(*, request_id, response, proof):
    _require_identifier(request_id)

    if response not in {
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    }:
        raise ValueError("Invalid corroboration response")

    if type(proof) is not dict:
        raise ValueError("Proof object required")

    if set(proof) != _PROOF_FIELDS:
        raise ValueError("Invalid proof fields")

    if (
        proof["request_id"] != request_id
        or proof["response"] != response
        or proof["action"] != "CORROBORATE"
    ):
        raise ValueError("Submission binding mismatch")

    for field in _PROOF_FIELDS - {"policy_version"}:
        value = proof[field]

        if (
            type(value) is not str
            or not value
            or value != value.strip()
        ):
            raise ValueError("Invalid proof field")

    if len(proof["proof"]) > 87384:
        raise ValueError("Proof exceeds submission limit")

    if (
        type(proof["policy_version"]) is not int
        or proof["policy_version"] < 1
    ):
        raise ValueError("Invalid policy version")

    payload = {
        "version": 1,
        "operation": "CORROBORATE",
        "requestId": request_id,
        "response": response,
        "proof": proof,
    }

    return hashlib.sha256(
        rfc8785.dumps(payload)
    ).hexdigest()


def initialize_idempotency_table(*, connection):
    _require_transaction(connection)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS
        corroboration_submission_identities (
            authenticated_user_id TEXT NOT NULL,
            authenticated_device_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            idempotency_key TEXT NOT NULL,
            submission_digest TEXT NOT NULL
                CHECK(length(submission_digest) = 64),
            submission_id TEXT NOT NULL UNIQUE,
            received_at TEXT NOT NULL,
            PRIMARY KEY (
                authenticated_user_id,
                authenticated_device_id,
                request_id,
                idempotency_key
            )
        )
    """)


def resolve_submission_identity(
    *,
    connection,
    authenticated_user_id,
    authenticated_device_id,
    request_id,
    idempotency_key,
    response,
    proof,
    candidate_identity,
):
    """Return the original identity or reserve a new identity.

    Caller must authenticate the actual session and own the
    write transaction. Commit the reservation before invoking
    the independent proof preparation transaction.

    This function never authorizes acceptance or retrieves
    accepted evidence.
    """

    _require_transaction(connection)

    scope = (
        _require_identifier(authenticated_user_id),
        _require_identifier(authenticated_device_id),
        _require_identifier(request_id),
        _require_key(idempotency_key),
    )

    digest = submission_digest(
        request_id=request_id,
        response=response,
        proof=proof,
    )

    try:
        row = connection.execute("""
            SELECT submission_digest, submission_id, received_at
            FROM corroboration_submission_identities
            WHERE authenticated_user_id = ?
              AND authenticated_device_id = ?
              AND request_id = ?
              AND idempotency_key = ?
        """, scope).fetchone()

        if row is not None:
            if row[0] != digest:
                raise IdempotencyConflict(
                    "Idempotency key already bound"
                )

            try:
                return SubmissionIdentity(
                    submission_id=_require_submission_id(row[1]),
                    received_at=_parse_timestamp(row[2]),
                )

            except (ValueError, TypeError) as exc:
                raise IdempotencyUnavailable(
                    "Invalid stored submission identity"
                ) from exc

        if type(candidate_identity) is not SubmissionIdentity:
            raise ValueError(
                "Backend-owned submission identity required"
            )

        submission_id = _require_submission_id(
            candidate_identity.submission_id
        )

        received_at = _timestamp_text(
            candidate_identity.received_at
        )

        connection.execute("""
            INSERT INTO corroboration_submission_identities (
                authenticated_user_id,
                authenticated_device_id,
                request_id,
                idempotency_key,
                submission_digest,
                submission_id,
                received_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, scope + (
            digest,
            submission_id,
            received_at,
        ))

        return candidate_identity

    except sqlite3.Error as exc:
        raise IdempotencyUnavailable(
            "Submission identity persistence unavailable"
        ) from exc


def lookup_submission_identity(
    *,
    connection,
    authenticated_user_id,
    authenticated_device_id,
    request_id,
    idempotency_key,
    response,
    proof,
):
    """Retrieve an existing bound identity without reserving one.

    The caller must authenticate the actual session and own
    an active read-only transaction.

    None means that no matching reservation was observed.
    It does not establish that acceptance failed or that a
    new submission is safe.
    """

    _require_transaction(connection)

    if connection.execute("PRAGMA query_only").fetchone()[0] != 1:
        raise IdempotencyUnavailable(
            "Read-only recovery transaction required"
        )

    scope = (
        _require_identifier(authenticated_user_id),
        _require_identifier(authenticated_device_id),
        _require_identifier(request_id),
        _require_key(idempotency_key),
    )

    digest = submission_digest(
        request_id=request_id,
        response=response,
        proof=proof,
    )

    try:
        row = connection.execute("""
            SELECT submission_digest, submission_id, received_at
            FROM corroboration_submission_identities
            WHERE authenticated_user_id = ?
              AND authenticated_device_id = ?
              AND request_id = ?
              AND idempotency_key = ?
        """, scope).fetchone()

        if row is None:
            return None

        stored_digest = row[0]

        if (
            type(stored_digest) is not str
            or re.fullmatch(r"[0-9a-f]{64}", stored_digest) is None
        ):
            raise IdempotencyUnavailable(
                "Invalid stored submission digest"
            )

        if stored_digest != digest:
            raise IdempotencyConflict(
                "Idempotency key already bound"
            )

        try:
            identity = SubmissionIdentity(
                submission_id=_require_submission_id(row[1]),
                received_at=_parse_timestamp(row[2]),
            )

        except (ValueError, TypeError) as exc:
            raise IdempotencyUnavailable(
                "Invalid stored submission identity"
            ) from exc

        if (
            not connection.in_transaction
            or connection.execute(
                "PRAGMA query_only"
            ).fetchone()[0] != 1
        ):
            raise IdempotencyUnavailable(
                "Recovery transaction boundary lost"
            )

        return identity

    except sqlite3.Error as exc:
        raise IdempotencyUnavailable(
            "Submission identity recovery unavailable"
        ) from exc
