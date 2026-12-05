"""Authoritative member credential registry.

Owner: Person 1

The registry stores public credential commitments
and their lifecycle information.

Credential secret generation, commitment derivation
and genuine Midnight proof verification are handled
outside this module.

No raw credential secrets are stored in this registry.
"""

from __future__ import annotations

import sqlite3


class CredentialRegistryError(RuntimeError):
    """Base credential registry exception."""


class CredentialConflictError(CredentialRegistryError):
    """A credential lifecycle operation conflicts with existing state."""


class CredentialHistoryUnavailable(CredentialRegistryError):
    """Required credential history is unavailable or inconsistent."""


class UnknownCredentialError(CredentialRegistryError):
    """The requested credential does not exist."""


def initialize_credential_tables(
    connection: sqlite3.Connection,
) -> None:
    """Initialize credential storage inside a caller-owned transaction.

    Membership tables must already exist.

    This function does not commit, roll back or close
    the supplied connection.
    """

    if not connection.in_transaction:
        raise CredentialRegistryError(
            "Credential initialization requires "
            "an active caller-owned transaction."
        )

    connection.execute(
        '''
        CREATE TABLE IF NOT EXISTS member_credentials (

            credential_id TEXT PRIMARY KEY NOT NULL,

            member_id TEXT NOT NULL
                REFERENCES circle_members(member_id)
                ON UPDATE RESTRICT
                ON DELETE RESTRICT,

            credential_commitment TEXT NOT NULL
                CHECK (
                    length(trim(credential_commitment)) > 0
                ),

            commitment_version INTEGER NOT NULL
                CHECK (commitment_version >= 1),

            credential_version INTEGER NOT NULL
                CHECK (credential_version >= 1),

            status TEXT NOT NULL
                CHECK (status IN ('ACTIVE', 'REVOKED')),

            created_at TEXT NOT NULL,

            expires_at TEXT NOT NULL,

            revoked_at TEXT,

            UNIQUE (member_id, credential_version),

            CHECK (expires_at > created_at),

            CHECK (
                revoked_at IS NULL
                OR revoked_at >= created_at
            ),

            CHECK (
                (status = 'ACTIVE' AND revoked_at IS NULL)
                OR
                (status = 'REVOKED' AND revoked_at IS NOT NULL)
            )
        ) STRICT
        '''
    )

    connection.execute(
        '''
        CREATE UNIQUE INDEX IF NOT EXISTS
            idx_member_credentials_one_active
        ON member_credentials(member_id)
        WHERE status = 'ACTIVE'
        '''
    )

    connection.execute(
        '''
        CREATE INDEX IF NOT EXISTS
            idx_member_credentials_history
        ON member_credentials(
            member_id,
            credential_version,
            created_at
        )
        '''
    )

    connection.execute(
        '''
        CREATE TRIGGER IF NOT EXISTS
            prevent_credential_identity_update

        BEFORE UPDATE ON member_credentials

        FOR EACH ROW

        WHEN
            NEW.credential_id IS NOT OLD.credential_id
            OR NEW.member_id IS NOT OLD.member_id
            OR NEW.credential_commitment
                IS NOT OLD.credential_commitment
            OR NEW.commitment_version
                IS NOT OLD.commitment_version
            OR NEW.credential_version
                IS NOT OLD.credential_version
            OR NEW.created_at IS NOT OLD.created_at
            OR NEW.expires_at IS NOT OLD.expires_at

        BEGIN
            SELECT RAISE(
                ABORT,
                'Original credential fields are immutable.'
            );
        END
        '''
    )

    connection.execute(
        '''
        CREATE TRIGGER IF NOT EXISTS
            prevent_revoked_credential_update

        BEFORE UPDATE ON member_credentials

        FOR EACH ROW

        WHEN OLD.status = 'REVOKED'

        BEGIN
            SELECT RAISE(
                ABORT,
                'Revoked credentials are immutable.'
            );
        END
        '''
    )

    connection.execute(
        '''
        CREATE TRIGGER IF NOT EXISTS
            prevent_credential_history_delete

        BEFORE DELETE ON member_credentials

        FOR EACH ROW

        BEGIN
            SELECT RAISE(
                ABORT,
                'Credential history cannot be deleted.'
            );
        END
        '''
    )

    connection.execute(
        '''
        CREATE TRIGGER IF NOT EXISTS
            prevent_credential_record_replacement

        BEFORE INSERT ON member_credentials

        FOR EACH ROW

        WHEN EXISTS (
            SELECT 1
            FROM member_credentials
            WHERE credential_id = NEW.credential_id
               OR (
                    member_id = NEW.member_id
                    AND credential_version =
                        NEW.credential_version
               )
               OR (
                    member_id = NEW.member_id
                    AND status = 'ACTIVE'
                    AND NEW.status = 'ACTIVE'
               )
        )

        BEGIN
            SELECT RAISE(
                ABORT,
                'Conflicting credential record.'
            );
        END
        '''
    )


# --------------------------------------------------
# Credential lifecycle and authoritative retrieval
# --------------------------------------------------

from contextlib import closing, contextmanager
from datetime import datetime, timezone
from uuid import uuid4

from app import database, clock
from app import membership_service
from app.credential_commitment import (
    COMMITMENT_VERSION,
    calculate_credential_commitment,
)


def _require_text(value, name):

    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
    ):
        raise ValueError(f"Invalid {name}.")

    return value


def _timestamp(value):
    """Canonical precise UTC lifecycle timestamp."""

    return clock.format_internal_timestamp(value)


def _parse_timestamp(value):
    """Read canonical legacy and precise UTC timestamps."""

    try:
        return clock.parse_internal_timestamp(value)

    except (TypeError, ValueError) as error:
        raise CredentialHistoryUnavailable(
            "Invalid persisted credential timestamp."
        ) from error


def _now():
    return clock.now().astimezone(timezone.utc)


@contextmanager
def _read(connection=None):

    if connection is not None:

        yield connection
        return

    with closing(database.get_connection()) as conn:

        conn.execute("BEGIN")

        yield conn


@contextmanager
def _write(connection=None):

    if connection is None:

        with database.transaction() as conn:
            yield conn

        return

    if not connection.in_transaction:
        raise CredentialRegistryError(
            "An active caller-owned transaction "
            "is required for credential mutations."
        )

    savepoint = "credential_" + uuid4().hex

    connection.execute(
        f"SAVEPOINT {savepoint}"
    )

    try:

        yield connection

    except BaseException:

        connection.execute(
            f"ROLLBACK TO SAVEPOINT {savepoint}"
        )

        connection.execute(
            f"RELEASE SAVEPOINT {savepoint}"
        )

        raise

    else:

        connection.execute(
            f"RELEASE SAVEPOINT {savepoint}"
        )


def _record(row):

    if row is None:
        return None

    record = {
        "credentialId": row["credential_id"],
        "memberId": row["member_id"],
        "credentialCommitment": row[
            "credential_commitment"
        ],
        "commitmentVersion": row[
            "commitment_version"
        ],
        "credentialVersion": row[
            "credential_version"
        ],
        "status": row["status"],
        "createdAt": row["created_at"],
        "expiresAt": row["expires_at"],
        "revokedAt": row["revoked_at"],
    }

    created = _parse_timestamp(
        record["createdAt"]
    )

    expires = _parse_timestamp(
        record["expiresAt"]
    )

    revoked = (
        _parse_timestamp(record["revokedAt"])
        if record["revokedAt"] is not None
        else None
    )

    if expires <= created:
        raise CredentialHistoryUnavailable(
            "Invalid credential validity period."
        )

    if record["status"] not in (
        "ACTIVE", "REVOKED"
    ):
        raise CredentialHistoryUnavailable(
            "Invalid credential status."
        )

    if (
        record["status"] == "ACTIVE"
        and revoked is not None
    ) or (
        record["status"] == "REVOKED"
        and revoked is None
    ):
        raise CredentialHistoryUnavailable(
            "Inconsistent revocation state."
        )

    if revoked is not None and revoked < created:
        raise CredentialHistoryUnavailable(
            "Invalid credential revocation time."
        )

    return record


def get_member_credential(
    member_id,
    connection=None,
):
    """Return the latest credential from validated history."""

    _require_text(member_id, "member ID")

    with _read(connection) as conn:

        history = get_member_credential_history(
            member_id,
            connection=conn,
        )

        return history[-1] if history else None


def get_credential_by_id(
    credential_id,
    connection=None,
):
    """Return an exact credential from validated history."""

    _require_text(
        credential_id,
        "credential ID",
    )

    with _read(connection) as conn:

        row = conn.execute(
            """
            SELECT member_id
            FROM member_credentials
            WHERE credential_id = ?
            """,
            (credential_id,),
        ).fetchone()

        if row is None:
            return None

        history = get_member_credential_history(
            row["member_id"],
            connection=conn,
        )

        for record in history:

            if record["credentialId"] == credential_id:
                return record

        raise CredentialHistoryUnavailable(
            "Credential missing from member history."
        )


def get_member_credential_history(
    member_id,
    connection=None,
):

    """Return all credentials in issuance order."""

    _require_text(member_id, "member ID")

    with _read(connection) as conn:

        rows = conn.execute(
            """
            SELECT *
            FROM member_credentials
            WHERE member_id = ?
            ORDER BY credential_version
            """,
            (member_id,),
        ).fetchall()

        records = [_record(row) for row in rows]

        for index, record in enumerate(
            records,
            start=1,
        ):

            if record["credentialVersion"] != index:
                raise CredentialHistoryUnavailable(
                    "Credential version history "
                    "is incomplete."
                )

            if index > 1:

                previous = records[index - 2]

                if (
                    previous["status"] != "REVOKED"
                    or _parse_timestamp(previous["revokedAt"])
                        > _parse_timestamp(record["createdAt"])
                    or _parse_timestamp(previous["createdAt"])
                        >= _parse_timestamp(record["createdAt"])
                ):
                    raise CredentialHistoryUnavailable(
                        "Inconsistent credential history."
                    )

        return records


def _valid_at(record, instant):
    if record is None:
        return False

    created = _parse_timestamp(
        record["createdAt"]
    )

    expires = _parse_timestamp(
        record["expiresAt"]
    )

    revoked = (
        _parse_timestamp(record["revokedAt"])
        if record["revokedAt"] is not None
        else None
    )

    if not created <= instant < expires:
        return False

    return revoked is None or instant < revoked


def is_credential_valid_at(
    credential_id,
    checked_at,
    connection=None,
):

    """Check validity using the original timestamps."""

    instant = clock.parse_internal_timestamp(
        clock.format_internal_timestamp(checked_at)
    )

    with _read(connection) as conn:

        record = get_credential_by_id(
            credential_id,
            connection=conn,
        )

        return _valid_at(record, instant)


def get_member_credential_at(
    member_id,
    checked_at,
    connection=None,
):

    """Return the credential valid at the given time.

    None means no credential was valid at that time.
    """

    instant = clock.parse_internal_timestamp(
        clock.format_internal_timestamp(checked_at)
    )

    with _read(connection) as conn:

        history = get_member_credential_history(
            member_id,
            connection=conn,
        )

        valid = [
            record
            for record in history
            if _valid_at(record, instant)
        ]

        if len(valid) > 1:

            raise CredentialHistoryUnavailable(
                "Overlapping credential validity."
            )

        return valid[0] if valid else None


def _require_active_member(
    member_id,
    connection,
):

    member = membership_service.get_member_by_id(
        member_id,
        connection=connection,
    )

    if member is None:
        raise CredentialRegistryError(
            "Canonical member does not exist."
        )

    if member["status"] != "ACTIVE":
        raise CredentialConflictError(
            "Member is not active."
        )


def _validate_issuance(
    member_id,
    credential_commitment,
    commitment_version,
    expires_at,
):

    _require_text(member_id, "member ID")

    _require_text(
        credential_commitment,
        "public credential commitment",
    )

    if (
        type(commitment_version) is not int
        or commitment_version < 1
    ):
        raise ValueError(
            "Invalid commitment version."
        )

    return _timestamp(expires_at)


def _insert_credential(
    *,
    connection,
    member_id,
    credential_commitment,
    commitment_version,
    credential_version,
    created_at,
    expires_at,
    credential_id=None,
):

    if credential_id is None:
        credential_id = "cred_" + str(uuid4())

    connection.execute(
        """
        INSERT INTO member_credentials (
            credential_id,
            member_id,
            credential_commitment,
            commitment_version,
            credential_version,
            status,
            created_at,
            expires_at,
            revoked_at
        )
        VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?, ?, NULL)
        """,
        (
            credential_id,
            member_id,
            credential_commitment,
            commitment_version,
            credential_version,
            created_at,
            expires_at,
        ),
    )

    return get_credential_by_id(
        credential_id,
        connection=connection,
    )


def _require_new_commitment(
    history,
    commitment,
    commitment_version,
):

    if any(
        record["credentialCommitment"] == commitment
        and record["commitmentVersion"]
            == commitment_version
        for record in history
    ):
        raise CredentialConflictError(
            "Previous credential commitment cannot "
            "be reused for this member."
        )


def issue_credential(
    *,
    member_id,
    credential_commitment,
    commitment_version,
    expires_at,
    connection=None,
):

    """Backward-compatible trusted credential issuance."""

    return _issue_credential(
        member_id=member_id,
        credential_commitment=credential_commitment,
        commitment_version=commitment_version,
        expires_at=expires_at,
        connection=connection,
    )


def issue_credential_v1(
    *,
    member_id,
    secret,
    expires_at,
    connection=None,
):

    """Issue a Midnight-compatible credential.

    Trusted provisioning code supplies a fresh 32-byte
    private witness and remains responsible for its
    secure management.

    Only the public commitment and credential metadata
    are persisted by this registry.

    This function is not a public API endpoint.
    """

    credential_id = "cred_" + str(uuid4())

    commitment = calculate_credential_commitment(
        member_id=member_id,
        credential_id=credential_id,
        secret=secret,
    )

    return _issue_credential(
        member_id=member_id,
        credential_commitment=commitment,
        commitment_version=COMMITMENT_VERSION,
        expires_at=expires_at,
        connection=connection,
        credential_id=credential_id,
    )


def _issue_credential(
    *,
    member_id,
    credential_commitment,
    commitment_version,
    expires_at,
    connection=None,
    credential_id=None,
):

    """Shared authoritative issuance implementation."""

    expiry = _validate_issuance(
        member_id,
        credential_commitment,
        commitment_version,
        expires_at,
    )

    with _write(connection) as conn:

        _require_active_member(member_id, conn)

        history = get_member_credential_history(
            member_id,
            connection=conn,
        )

        created = _timestamp(_now())

        if (
            _parse_timestamp(expiry)
            <= _parse_timestamp(created)
        ):
            raise ValueError(
                "Expiry must be after issuance."
            )

        if history:

            latest = history[-1]

            if latest["status"] == "ACTIVE":
                raise CredentialConflictError(
                    "Use credential replacement "
                    "for an existing active record."
                )

            if (
                _parse_timestamp(created)
                    <= _parse_timestamp(latest["createdAt"])
                or _parse_timestamp(created)
                    < _parse_timestamp(latest["revokedAt"])
            ):
                raise CredentialConflictError(
                    "Credential issuance time "
                    "conflicts with history."
                )

        _require_new_commitment(
            history,
            credential_commitment,
            commitment_version,
        )

        return _insert_credential(
            connection=conn,
            member_id=member_id,
            credential_commitment=credential_commitment,
            commitment_version=commitment_version,
            credential_version=len(history) + 1,
            created_at=created,
            expires_at=expiry,
            credential_id=credential_id,
        )


def replace_credential(
    *,
    member_id,
    expected_credential_id,
    credential_commitment,
    commitment_version,
    expires_at,
    connection=None,
):

    """Backward-compatible atomic credential replacement."""

    return _replace_credential(
        member_id=member_id,
        expected_credential_id=expected_credential_id,
        credential_commitment=credential_commitment,
        commitment_version=commitment_version,
        expires_at=expires_at,
        connection=connection,
    )


def replace_credential_v1(
    *,
    member_id,
    expected_credential_id,
    secret,
    expires_at,
    connection=None,
):

    """Replace a credential using the Midnight v1 commitment.

    Trusted provisioning code must supply a fresh private
    witness and manage it securely.

    The registry stores only public commitments and
    credential lifecycle metadata.

    This function is not a public API endpoint.
    """

    credential_id = "cred_" + str(uuid4())

    commitment = calculate_credential_commitment(
        member_id=member_id,
        credential_id=credential_id,
        secret=secret,
    )

    return _replace_credential(
        member_id=member_id,
        expected_credential_id=expected_credential_id,
        credential_commitment=commitment,
        commitment_version=COMMITMENT_VERSION,
        expires_at=expires_at,
        connection=connection,
        credential_id=credential_id,
    )


def _replace_credential(
    *,
    member_id,
    expected_credential_id,
    credential_commitment,
    commitment_version,
    expires_at,
    connection=None,
    credential_id=None,
):

    """Shared authoritative atomic replacement."""

    expiry = _validate_issuance(
        member_id,
        credential_commitment,
        commitment_version,
        expires_at,
    )

    _require_text(
        expected_credential_id,
        "expected credential ID",
    )

    with _write(connection) as conn:

        _require_active_member(member_id, conn)

        history = get_member_credential_history(
            member_id,
            connection=conn,
        )

        if not history:
            raise UnknownCredentialError(member_id)

        previous = history[-1]

        if (
            previous["credentialId"]
                != expected_credential_id
            or previous["status"] != "ACTIVE"
        ):
            raise CredentialConflictError(
                "Credential has changed or is revoked."
            )

        created = _timestamp(_now())

        if (
            _parse_timestamp(expiry)
            <= _parse_timestamp(created)
        ):
            raise ValueError(
                "Expiry must be after issuance."
            )

        _require_compatible_lifecycle_transition(
            previous["createdAt"],
            created,
        )

        _require_new_commitment(
            history,
            credential_commitment,
            commitment_version,
        )

        cursor = conn.execute(
            """
            UPDATE member_credentials
            SET status = 'REVOKED',
                revoked_at = ?
            WHERE credential_id = ?
              AND status = 'ACTIVE'
            """,
            (
                created,
                expected_credential_id,
            ),
        )

        if cursor.rowcount != 1:
            raise CredentialConflictError(
                "Credential replacement conflict."
            )

        return _insert_credential(
            connection=conn,
            member_id=member_id,
            credential_commitment=credential_commitment,
            commitment_version=commitment_version,
            credential_version=len(history) + 1,
            created_at=created,
            expires_at=expiry,
            credential_id=credential_id,
        )


def revoke_credential(
    *,
    credential_id,
    connection=None,
):

    """Revoke a credential without deleting its history."""

    _require_text(
        credential_id,
        "credential ID",
    )

    with _write(connection) as conn:

        previous = get_credential_by_id(
            credential_id,
            connection=conn,
        )

        if previous is None:
            raise UnknownCredentialError(
                credential_id
            )

        if previous["status"] == "REVOKED":
            return previous

        revoked_at = _timestamp(_now())

        _require_compatible_lifecycle_transition(
            previous["createdAt"],
            revoked_at,
        )

        cursor = conn.execute(
            """
            UPDATE member_credentials
            SET status = 'REVOKED',
                revoked_at = ?
            WHERE credential_id = ?
              AND status = 'ACTIVE'
            """,
            (
                revoked_at,
                credential_id,
            ),
        )

        if cursor.rowcount != 1:
            raise CredentialConflictError(
                "Credential revocation conflict."
            )

        return get_credential_by_id(
            credential_id,
            connection=conn,
        )



def _require_compatible_lifecycle_transition(
    previous_created_at,
    transition_at,
):
    """Preserve compatibility with legacy SQLite constraints.

    Existing whole-second records are never rewritten.
    A transition within their original creation second
    is refused if the existing textual database constraint
    cannot represent it safely.
    """

    previous = _parse_timestamp(
        previous_created_at
    )

    transition = _parse_timestamp(
        transition_at
    )

    if transition <= previous:
        raise CredentialConflictError(
            "Credential transition requires a later timestamp."
        )

    if transition_at < previous_created_at:
        raise CredentialConflictError(
            "Legacy credential timestamp boundary requires retry."
        )

def revoke_member_credential(
    *,
    member_id,
    connection,
):
    """Revoke the current credential on permanent removal.

    The caller is responsible for authorizing the
    membership removal and owns the surrounding transaction.

    Existing credential history must remain available.
    An absent or previously revoked credential is not
    an error.
    """

    _require_text(member_id, "member ID")

    if not connection.in_transaction:
        raise CredentialRegistryError(
            "Active caller-owned transaction required."
        )

    member = membership_service.get_member_by_id(
        member_id,
        connection=connection,
    )

    if member is None:
        raise CredentialRegistryError(
            "Canonical member does not exist."
        )

    if member["status"] != "REMOVED":
        raise CredentialConflictError(
            "Permanent membership removal required."
        )

    current = get_member_credential(
        member_id,
        connection=connection,
    )

    if current is None:
        return None

    if current["status"] == "REVOKED":
        return current

    return revoke_credential(
        credential_id=current["credentialId"],
        connection=connection,
    )
