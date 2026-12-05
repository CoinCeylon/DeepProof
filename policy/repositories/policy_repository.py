# Storage for policy snapshots, accepted decisions, refusals and verified proofs.
#
# - Functions take a connection where they need one. Writes never commit or close a
#   connection the caller owns, since the caller runs the transaction (same idea as the
#   shared transaction() helper).
# - Reads that allow connection=None use the shared connection helper
#   (PolicyDependencies.get_connection) and only close connections they opened themselves.
# - Timestamps are saved as UTC ISO 8601 with whole seconds, e.g. 2026-11-28T10:00:00Z.
#   Old rows that have fractional seconds still read fine and are left alone.
# - policy_decisions only holds successful acceptances, inserted once with every field set.
# - policy_refusals holds refusals, for audit.
# - stored_proofs holds the original proof and its successful Stage 1 verification info.
# - All tables are immutable (triggers block update and delete).
from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Mapping
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator, List, Optional

from ..models.policy_models import (
    Action,
    PolicyAuditRecord,
    PolicyDecisionRecord,
    PolicyRefusalRecord,
    PolicyPreliminaryEvaluationRecord,
    PolicySnapshotRecord,
    Reason,
    _is_submission_id,
    StoredProofRecord,
    validate_action_outcome,
)

from ..services.policy_config_service import Policy, validate_policy
from ..models.proof import ProofContextBinding, bound_proof_digest


@contextmanager
def _read_connection(
    connection: Optional[sqlite3.Connection] = None,
) -> Iterator[sqlite3.Connection]:
    # Use the caller's connection, or open a shared one and close it afterwards.
    # A caller-owned connection is never committed, rolled back or closed here.
    if connection is not None:
        yield connection
        return

    # Imported here to avoid a circular import (the policy service imports this module).
    from ..services.eligibility_service import get_dependencies

    owned = get_dependencies().get_connection()
    try:
        yield owned
    finally:
        owned.close()


class PolicyVersionExists(Exception):
    pass


_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS policy_snapshots (
        circle_id TEXT NOT NULL,
        policy_version INTEGER NOT NULL,
        policy_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY (circle_id, policy_version)
    )""",
    """CREATE TABLE IF NOT EXISTS policy_decisions (
        policy_decision_id TEXT PRIMARY KEY,
        request_id TEXT NOT NULL,
        circle_id TEXT NOT NULL,
        member_id TEXT NOT NULL,
        device_id TEXT NOT NULL,
        action TEXT NOT NULL,
        eligible INTEGER NOT NULL CHECK (eligible = 1),
        reason_code TEXT NOT NULL,
        policy_version INTEGER NOT NULL,
        proof_status TEXT,
        verification_mode TEXT,
        proof_ref TEXT,
        proof_digest TEXT,
        request_hash TEXT NOT NULL,
        evaluated_at TEXT NOT NULL,
        received_at TEXT NOT NULL,
        accepted_at TEXT NOT NULL,
        submission_id TEXT,
        decision TEXT,
        response TEXT,
        UNIQUE (request_id, member_id, action)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_policy_decisions_request ON policy_decisions(request_id)",
    """CREATE TABLE IF NOT EXISTS policy_refusals (
        refusal_id TEXT PRIMARY KEY,
        evaluation_id TEXT NOT NULL UNIQUE,
        request_id TEXT,
        circle_id TEXT NOT NULL,
        member_id TEXT NOT NULL,
        device_id TEXT,
        action TEXT NOT NULL,
        reason_code TEXT NOT NULL,
        policy_version INTEGER,
        proof_status TEXT,
        verification_mode TEXT,
        request_hash TEXT,
        evaluated_at TEXT NOT NULL,
        received_at TEXT,
        submission_id TEXT,
        decision TEXT,
        response TEXT,
        proof_ref TEXT,
        proof_digest TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS policy_preliminary_evaluations (
        evaluation_id TEXT PRIMARY KEY,
        circle_id TEXT NOT NULL,
        member_id TEXT NOT NULL,
        action TEXT NOT NULL,
        eligible INTEGER NOT NULL CHECK (eligible IN (0, 1)),
        reason_code TEXT NOT NULL,
        policy_version INTEGER,
        request_id TEXT,
        device_id TEXT,
        request_hash TEXT,
        proof_status TEXT,
        verification_mode TEXT,
        proof_digest TEXT,
        evaluated_at TEXT NOT NULL,
        received_at TEXT,
        stage TEXT NOT NULL DEFAULT 'PRELIMINARY'
            CHECK (stage IN ('PRELIMINARY', 'TRANSACTIONAL')),
        transaction_outcome TEXT NOT NULL DEFAULT 'NOT_APPLICABLE'
            CHECK (transaction_outcome IN ('NOT_APPLICABLE', 'COMMITTED', 'ROLLED_BACK')),
        requester_id TEXT,
        expected_sender_id TEXT,
        submission_id TEXT,
        decision TEXT,
        response TEXT
    )""",
    "CREATE INDEX IF NOT EXISTS idx_preliminary_evaluations_request ON policy_preliminary_evaluations(request_id)",
    "CREATE INDEX IF NOT EXISTS idx_policy_refusals_request ON policy_refusals(request_id)",
    """CREATE TABLE IF NOT EXISTS policy_audit (
        audit_id TEXT PRIMARY KEY,
        circle_id TEXT NOT NULL,
        changed_by TEXT NOT NULL,
        previous_policy_version INTEGER,
        new_policy_version INTEGER NOT NULL,
        previous_settings_json TEXT,
        new_settings_json TEXT NOT NULL,
        changed_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS stored_proofs (
        submission_id TEXT NOT NULL UNIQUE,
        proof_ref TEXT NOT NULL UNIQUE,
        received_at TEXT NOT NULL,
        proof TEXT NOT NULL,
        proof_digest TEXT NOT NULL,
        verification_status TEXT NOT NULL CHECK (verification_status = 'VERIFIED'),
        verification_mode TEXT NOT NULL,
        verified_at TEXT NOT NULL,
        circle_id TEXT NOT NULL,
        action TEXT NOT NULL,
        request_id TEXT NOT NULL,
        request_hash TEXT NOT NULL,
        member_id TEXT NOT NULL,
        device_id TEXT NOT NULL,
        challenge_id TEXT NOT NULL,
        challenge_commitment TEXT NOT NULL,
        policy_version INTEGER NOT NULL,
        response TEXT,
        PRIMARY KEY (submission_id)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_stored_proofs_request ON stored_proofs(request_id)",
] + [
    f"""CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()}
        BEFORE {op} ON {t}
        BEGIN SELECT RAISE(ABORT, '{t} are immutable'); END"""
    for t in (
        "policy_snapshots",
        "policy_decisions",
        "policy_preliminary_evaluations",
        "policy_audit",
        "stored_proofs",
    )
    for op in ("UPDATE", "DELETE")
]


def _add_column_if_missing(
    connection: sqlite3.Connection,
    table: str,
    column: str,
    declaration: str,
) -> None:
    columns = {
        row[1]
        for row in connection.execute(
            f"PRAGMA table_info({table})"
        ).fetchall()
    }

    if column not in columns:
        connection.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {declaration}"
        )


def init_policy_tables(connection: sqlite3.Connection) -> None:
    # The update trigger gets dropped here only so old refusal rows can be given an
    # evaluation_id further down. It is created again before the function returns.
    connection.execute("DROP TRIGGER IF EXISTS policy_refusals_no_update")

    for statement in _SCHEMA:
        connection.execute(statement)

    # submission_id can be NULL: databases made before it existed keep NULL on old rows.
    # These run BEFORE the required-column checks below, which expect the column to exist.
    _add_column_if_missing(
        connection, "policy_decisions", "submission_id", "TEXT"
    )
    _add_column_if_missing(
        connection, "policy_refusals", "submission_id", "TEXT"
    )
    _add_column_if_missing(
        connection, "policy_preliminary_evaluations", "submission_id", "TEXT"
    )

    # Outcome columns on policy decisions.
    _add_column_if_missing(
        connection, "policy_decisions", "decision", "TEXT"
    )
    _add_column_if_missing(
        connection, "policy_decisions", "response", "TEXT"
    )

    # Outcome and proof reference columns on policy refusals.
    _add_column_if_missing(
        connection, "policy_refusals", "decision", "TEXT"
    )
    _add_column_if_missing(
        connection, "policy_refusals", "response", "TEXT"
    )
    _add_column_if_missing(
        connection, "policy_refusals", "proof_ref", "TEXT"
    )
    _add_column_if_missing(
        connection, "policy_refusals", "proof_digest", "TEXT"
    )

    # Outcome columns on preliminary evaluations.
    _add_column_if_missing(
        connection,
        "policy_preliminary_evaluations",
        "decision",
        "TEXT",
    )
    _add_column_if_missing(
        connection,
        "policy_preliminary_evaluations",
        "response",
        "TEXT",
    )

    # The response tied to the original verified corroboration proof. Nullable only so
    # existing databases can be migrated.
    _add_column_if_missing(
        connection,
        "stored_proofs",
        "response",
        "TEXT",
    )

    # One accepted decision per submission ID. The index is partial so old NULL rows are
    # not affected. The (request_id, member_id, action) constraint stays too, because the
    # two constraints catch different kinds of duplicates.
    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_policy_decisions_submission
        ON policy_decisions(submission_id)
        WHERE submission_id IS NOT NULL
        """
    )

    # Databases made before stage / transaction_outcome / requester_id existed.
    # ADD COLUMN is not an UPDATE, so the immutability triggers don't get in the way.
    prelim_columns = {
        row[1]
        for row in connection.execute(
            "PRAGMA table_info(policy_preliminary_evaluations)"
        ).fetchall()
    }
    if "stage" not in prelim_columns:
        connection.execute(
            "ALTER TABLE policy_preliminary_evaluations ADD COLUMN stage TEXT NOT NULL "
            "DEFAULT 'PRELIMINARY' CHECK (stage IN ('PRELIMINARY', 'TRANSACTIONAL'))"
        )
    if "transaction_outcome" not in prelim_columns:
        connection.execute(
            "ALTER TABLE policy_preliminary_evaluations ADD COLUMN transaction_outcome TEXT NOT NULL "
            "DEFAULT 'NOT_APPLICABLE' CHECK (transaction_outcome IN "
            "('NOT_APPLICABLE', 'COMMITTED', 'ROLLED_BACK'))"
        )

    if "requester_id" not in prelim_columns:
        connection.execute(
            "ALTER TABLE policy_preliminary_evaluations ADD COLUMN requester_id TEXT"
        )

    if "expected_sender_id" not in prelim_columns:
        connection.execute(
            "ALTER TABLE policy_preliminary_evaluations ADD COLUMN expected_sender_id TEXT"
        )
    # Re-read the column list now that the migrations have run.
    prelim_columns = {
        row[1]
        for row in connection.execute(
            "PRAGMA table_info(policy_preliminary_evaluations)"
        ).fetchall()
    }

    # Make sure every column this module needs is there.
    required_preliminary_columns = set(
        _PRELIMINARY_COLUMNS.split(", ")
    )

    missing_preliminary_columns = (
        required_preliminary_columns - prelim_columns
    )

    _add_column_if_missing(connection, "stored_proofs", "context_version", "INTEGER NOT NULL DEFAULT 0")
    _add_column_if_missing(connection, "stored_proofs", "requester_id", "TEXT")
    _add_column_if_missing(connection, "stored_proofs", "expected_sender_id", "TEXT")
    _add_column_if_missing(connection, "stored_proofs", "expires_at", "TEXT")
    _add_column_if_missing(connection, "stored_proofs", "credential_id", "TEXT")
    _add_column_if_missing(connection, "stored_proofs", "credential_commitment", "TEXT")
    _add_column_if_missing(connection, "stored_proofs", "commitment_version", "INTEGER")
    _add_column_if_missing(connection, "stored_proofs", "credential_version", "INTEGER")

    _add_column_if_missing(
        connection, "stored_proofs", "context_digest", "TEXT"
    )
    _add_column_if_missing(
        connection, "stored_proofs", "verifier_key_sha256", "TEXT"
    )

    stored_proof_columns = {
        row[1]
        for row in connection.execute(
            "PRAGMA table_info(stored_proofs)"
        ).fetchall()
    }

    required_stored_proof_columns = set(
        _STORED_PROOF_COLUMNS.split(", ")
    )

    missing_stored_proof_columns = (
        required_stored_proof_columns - stored_proof_columns
    )

    if missing_stored_proof_columns:
        raise RuntimeError(
            "stored_proofs is missing required columns: "
            + ", ".join(sorted(missing_stored_proof_columns))
        )

    if missing_preliminary_columns:
        raise RuntimeError(
            "policy_preliminary_evaluations is missing required columns: "
            + ", ".join(sorted(missing_preliminary_columns))
        )

    # policy_decisions made before proof_ref existed. proof_ref can be NULL, so old
    # decisions just keep NULL. After that, every column we read or write has to exist.
    decision_columns = {
        row[1]
        for row in connection.execute(
            "PRAGMA table_info(policy_decisions)"
        ).fetchall()
    }
    if "proof_ref" not in decision_columns:
        connection.execute(
            "ALTER TABLE policy_decisions ADD COLUMN proof_ref TEXT"
        )
        decision_columns.add("proof_ref")

    missing_decision_columns = set(_DECISION_COLUMNS.split(", ")) - decision_columns
    if missing_decision_columns:
        raise RuntimeError(
            "policy_decisions is missing required columns: "
            + ", ".join(sorted(missing_decision_columns))
        )

    columns = {
        row[1]
        for row in connection.execute(
            "PRAGMA table_info(policy_refusals)"
        ).fetchall()
    }

    if "evaluation_id" not in columns:
        connection.execute(
            "ALTER TABLE policy_refusals ADD COLUMN evaluation_id TEXT"
        )

    # After the migrations above, every column used by this module must exist.
    refusal_columns = {
        row[1]
        for row in connection.execute(
            "PRAGMA table_info(policy_refusals)"
        ).fetchall()
    }

    missing_refusal_columns = (
        set(_REFUSAL_COLUMNS.split(", ")) - refusal_columns
    )

    if missing_refusal_columns:
        raise RuntimeError(
            "policy_refusals is missing required columns: "
            + ", ".join(sorted(missing_refusal_columns))
        )

    rows = connection.execute(
        """
        SELECT refusal_id
        FROM policy_refusals
        WHERE evaluation_id IS NULL OR evaluation_id = ''
        """
    ).fetchall()

    for row in rows:
        connection.execute(
            """
            UPDATE policy_refusals
            SET evaluation_id = ?
            WHERE refusal_id = ?
            """,
            ("evaluation_migrated_" + uuid.uuid4().hex, row[0]),
        )

    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_policy_refusals_evaluation
        ON policy_refusals(evaluation_id)
        """
    )

    connection.execute(
        """
        CREATE TRIGGER IF NOT EXISTS policy_refusals_no_update
        BEFORE UPDATE ON policy_refusals
        BEGIN
            SELECT RAISE(ABORT, 'policy_refusals are immutable');
        END
        """
    )

    connection.execute(
        """
        CREATE TRIGGER IF NOT EXISTS policy_refusals_no_delete
        BEFORE DELETE ON policy_refusals
        BEGIN
            SELECT RAISE(ABORT, 'policy_refusals are immutable');
        END
        """
    )


initialize_policy_tables = init_policy_tables  # name the team uses in the thread


def _to_plain_data(value: Any) -> Any:
    # Turn read-only policy structures into plain containers that json can handle.
    if isinstance(value, Mapping):
        return {key: _to_plain_data(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_plain_data(item) for item in value]
    return value


def _ts(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None

    if not isinstance(value, datetime):
        raise ValueError("timestamp must be a datetime")

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")

    # Cut to whole seconds only when writing to the database. The datetime objects in
    # memory keep their full precision.
    return value.astimezone(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")


def _parse(value: Optional[str]) -> Optional[datetime]:
    if value is None:
        return None

    if not isinstance(value, str) or not value.strip():
        raise ValueError("Stored timestamp must be a non-empty string")

    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Stored timestamp is invalid") from exc

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("Stored timestamp must be timezone-aware")

    return parsed.astimezone(timezone.utc)


def _parse_required(value: Optional[str], field_name: str) -> datetime:
    parsed = _parse(value)

    if parsed is None:
        raise ValueError(f"{field_name} is required")

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")

    return parsed


# ---- policy snapshots ----
def _checked_settings(policy_json: str, circle_id: str, policy_version: int) -> dict:
    # Parse a stored snapshot and check it matches the key it was looked up with.
    settings = json.loads(policy_json)

    if (
        not isinstance(settings, dict)
        or settings.get("circle_id") != circle_id
        or settings.get("policy_version") != policy_version
    ):
        raise ValueError("Stored policy snapshot does not match its database identity.")

    return settings


def get_policy_version(connection: sqlite3.Connection, circle_id: str, policy_version: int) -> Optional[Policy]:
    row = connection.execute(
        "SELECT policy_json FROM policy_snapshots WHERE circle_id = ? AND policy_version = ?",
        (circle_id, policy_version),
    ).fetchone()

    if row is None:
        return None

    return Policy.from_settings(_checked_settings(row[0], circle_id, policy_version))


def get_current_policy(connection: sqlite3.Connection, circle_id: str) -> Optional[Policy]:
    row = connection.execute(
        "SELECT policy_version, policy_json FROM policy_snapshots "
        "WHERE circle_id = ? ORDER BY policy_version DESC LIMIT 1",
        (circle_id,),
    ).fetchone()

    if row is None:
        return None

    return Policy.from_settings(_checked_settings(row[1], circle_id, row[0]))


def fetch_policy_snapshot(
    connection: sqlite3.Connection,
    circle_id: str,
    policy_version: int,
) -> Optional[PolicySnapshotRecord]:
    # Get the immutable snapshot for one specific policy version.
    row = connection.execute(
        """
        SELECT policy_json, created_at
        FROM policy_snapshots
        WHERE circle_id = ? AND policy_version = ?
        """,
        (circle_id, policy_version),
    ).fetchone()

    if row is None:
        return None

    settings = _checked_settings(
        row[0],
        circle_id,
        policy_version,
    )

    return PolicySnapshotRecord(
        circle_id=circle_id,
        policy_version=policy_version,
        settings=settings,
        created_at=_parse_required(row[1], "created_at"),
    )


def fetch_current_policy_snapshot(
    connection: sqlite3.Connection,
    circle_id: str,
) -> Optional[PolicySnapshotRecord]:
    # Get the immutable snapshot of the newest policy version for a circle.
    row = connection.execute(
        """
        SELECT policy_version, policy_json, created_at
        FROM policy_snapshots
        WHERE circle_id = ?
        ORDER BY policy_version DESC
        LIMIT 1
        """,
        (circle_id,),
    ).fetchone()

    if row is None:
        return None

    settings = _checked_settings(
        row[1],
        circle_id,
        row[0],
    )

    return PolicySnapshotRecord(
        circle_id=circle_id,
        policy_version=row[0],
        settings=settings,
        created_at=_parse_required(row[2], "created_at"),
    )


def save_policy_snapshot(
    connection: sqlite3.Connection, settings: dict, created_at: datetime, changed_by: str = "system"
) -> Policy:
    # changed_by is the actor's membership ID, or "system" when seeding.

    # Policy objects hand out read-only structures (MappingProxyType), so convert to plain data first.
    settings_data = _to_plain_data(settings)
    if not isinstance(settings_data, dict):
        raise TypeError("Policy settings must be a dictionary")
    settings = settings_data
    validate_policy(settings)
    # Legacy snapshots remain readable, but newly saved
    # policies must follow the account membership contract.
    if settings["corroboration"]["required_role"] != "MEMBER":
        raise ValueError("New policies require MEMBER")
    if settings["membership"]["approval_permission"] != "APPROVE_MEMBERSHIP":
        raise ValueError("New policies require APPROVE_MEMBERSHIP")
    if not isinstance(changed_by, str) or not changed_by.strip():
        raise ValueError("changed_by must be a non-empty string")
    current = get_current_policy(connection, settings["circle_id"])
    if current is None:
        if settings["policy_version"] != 1:
            raise ValueError("Initial policy version must be 1")
    elif settings["policy_version"] != current.policy_version + 1:
        raise ValueError("New policy version must increment by exactly 1")
    try:
        connection.execute(
            "INSERT INTO policy_snapshots (circle_id, policy_version, policy_json, created_at) VALUES (?, ?, ?, ?)",
            (settings["circle_id"], settings["policy_version"], json.dumps(settings, sort_keys=True), _ts(created_at)),
        )
    except sqlite3.IntegrityError as exc:
        raise PolicyVersionExists(
            f"policy {settings['circle_id']} v{settings['policy_version']} already exists"
        ) from exc
    connection.execute(
        """INSERT INTO policy_audit (audit_id, circle_id, changed_by, previous_policy_version,
            new_policy_version, previous_settings_json, new_settings_json, changed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        ("audit_" + uuid.uuid4().hex, settings["circle_id"], changed_by,
         current.policy_version if current else None, settings["policy_version"],
         json.dumps(_to_plain_data(current.settings), sort_keys=True) if current else None,
         json.dumps(settings, sort_keys=True), _ts(created_at)),
    )
    return Policy.from_settings(settings)


def fetch_policy_audit(connection: sqlite3.Connection, circle_id: str) -> List[PolicyAuditRecord]:
    rows = connection.execute(
        """SELECT audit_id, circle_id, changed_by, previous_policy_version, new_policy_version,
                  previous_settings_json, new_settings_json, changed_at
           FROM policy_audit WHERE circle_id = ? ORDER BY new_policy_version""", (circle_id,)
    ).fetchall()
    return [PolicyAuditRecord(r[0], r[1], r[2], r[3], r[4], json.loads(r[5]) if r[5] else None,
                              json.loads(r[6]), _parse_required(r[7], "changed_at")) for r in rows]


# ---- accepted decisions ----
_DECISION_COLUMNS = (
    "policy_decision_id, request_id, circle_id, member_id, device_id, action, eligible, "
    "reason_code, policy_version, proof_status, verification_mode, proof_ref, proof_digest, "
    "request_hash, evaluated_at, received_at, accepted_at, submission_id, decision, response"
)


PERSISTED_ACTIONS = (
    Action.CORROBORATE,
    Action.DIRECT_SENDER_RESPONSE,
    Action.CANCEL_REQUEST,
)


def _validate_decision(r: PolicyDecisionRecord) -> None:
    # Reject a bad accepted decision before any SQL runs.
    if not isinstance(r, PolicyDecisionRecord):
        raise TypeError("r must be a PolicyDecisionRecord")
    if r.eligible is not True:
        raise ValueError("an accepted decision must be eligible")
    if r.action not in PERSISTED_ACTIONS:
        raise ValueError("This action cannot be stored as an accepted policy decision.")
    expected_reason = {
        Action.DIRECT_SENDER_RESPONSE: Reason.ELIGIBLE_SENDER,
        Action.CORROBORATE: Reason.ELIGIBLE_CORROBORATOR,
        Action.CANCEL_REQUEST: Reason.ELIGIBLE_CANCELLATION,
    }
    if expected_reason.get(r.action) != r.reason_code:
        raise ValueError("Decision reason does not match the action")
    if type(r.policy_version) is not int or r.policy_version <= 0:
        raise ValueError("policy_version must be a positive integer")
    for name in ("policy_decision_id", "request_id", "circle_id", "member_id", "device_id", "reason_code"):
        value = getattr(r, name)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")
    # An accepted decision tied to a request has to carry that request's hash.
    if not isinstance(r.request_hash, str) or not r.request_hash.strip():
        raise ValueError("request_hash must be a non-empty string")
    for name in ("evaluated_at", "received_at", "accepted_at"):
        _ts(getattr(r, name))
        if getattr(r, name) is None:
            raise ValueError(f"{name} is required")

    proof_fields = (r.proof_status, r.verification_mode, r.proof_ref, r.proof_digest)
    if r.action in {Action.DIRECT_SENDER_RESPONSE, Action.CANCEL_REQUEST}:
        if any(field is not None for field in proof_fields):
            raise ValueError(
                "Direct sender and cancellation decisions must not contain proof fields"
            )
    elif r.action == Action.CORROBORATE:
        if (
            r.proof_status != "VERIFIED"
            or not isinstance(r.verification_mode, str)
            or not r.verification_mode.strip()
            or not isinstance(r.proof_ref, str)
            or not r.proof_ref.strip()
            or not isinstance(r.proof_digest, str)
            or len(r.proof_digest) != 64
            or any(c not in "0123456789abcdef" for c in r.proof_digest)
        ):
            raise ValueError(
                "A corroboration decision requires verified proof metadata, including proof_ref"
            )
    if r.received_at > r.evaluated_at:
        raise ValueError("received_at cannot be after evaluated_at")
    if r.accepted_at < r.received_at:
        raise ValueError("accepted_at cannot be before received_at")
    if r.accepted_at < r.evaluated_at:
        raise ValueError("accepted_at cannot be before evaluated_at")

    # Any newly accepted decision, cancellation included, needs the original submission ID.
    if not isinstance(r.submission_id, str) or not r.submission_id.strip():
        raise ValueError("Accepted decisions require a submission_id")
    if not _is_submission_id(r.submission_id):
        raise ValueError("Invalid submission_id")

    # New accepted decisions must also include the outcome that fits their action.
    validate_action_outcome(
        r.action,
        r.decision,
        r.response,
        required=True,
    )


def insert_policy_decision(
    connection: sqlite3.Connection,
    r: PolicyDecisionRecord,
) -> None:
    _validate_decision(r)
    connection.execute(
        f"INSERT INTO policy_decisions ({_DECISION_COLUMNS}) "
        f"VALUES ({', '.join('?' * 20)})",
        (
            r.policy_decision_id,
            r.request_id,
            r.circle_id,
            r.member_id,
            r.device_id,
            r.action,
            1 if r.eligible else 0,
            r.reason_code,
            r.policy_version,
            r.proof_status,
            r.verification_mode,
            r.proof_ref,
            r.proof_digest,
            r.request_hash,
            _ts(r.evaluated_at),
            _ts(r.received_at),
            _ts(r.accepted_at),
            r.submission_id,
            r.decision,
            r.response,
        ),
    )


def _row_to_decision(row) -> PolicyDecisionRecord:
    return PolicyDecisionRecord(
        policy_decision_id=row[0],
        request_id=row[1],
        circle_id=row[2],
        member_id=row[3],
        device_id=row[4],
        action=row[5],
        eligible=bool(row[6]),
        reason_code=row[7],
        policy_version=row[8],
        proof_status=row[9],
        verification_mode=row[10],
        proof_ref=row[11],
        proof_digest=row[12],
        request_hash=row[13],
        evaluated_at=_parse_required(row[14], "evaluated_at"),
        received_at=_parse_required(row[15], "received_at"),
        accepted_at=_parse_required(row[16], "accepted_at"),
        submission_id=row[17],
        decision=row[18],
        response=row[19],
    )


def fetch_policy_decision(connection: sqlite3.Connection, policy_decision_id: str) -> Optional[PolicyDecisionRecord]:
    row = connection.execute(
        f"SELECT {_DECISION_COLUMNS} FROM policy_decisions WHERE policy_decision_id = ?", (policy_decision_id,)
    ).fetchone()
    return _row_to_decision(row) if row else None


def fetch_policy_decision_by_submission_id(
    connection: sqlite3.Connection,
    submission_id: str,
) -> Optional[PolicyDecisionRecord]:
    # Return the accepted decision for an original submission, if there is one.
    # This lets the service spot a retry of something already accepted. The caller still has
    # to compare the stored decision's request, member, action, device and original
    # received_at with the retry. If any of them differ, treat it as an integrity error, not
    # as a harmless repeat.
    if not _is_submission_id(submission_id):
        raise ValueError("Invalid submission_id")

    row = connection.execute(
        f"""
        SELECT {_DECISION_COLUMNS}
        FROM policy_decisions
        WHERE submission_id = ?
        """,
        (submission_id,),
    ).fetchone()

    return _row_to_decision(row) if row else None


def get_accepted_policy_decision_by_submission_id(
    submission_id: str,
    connection: Optional[sqlite3.Connection] = None,
) -> Optional[PolicyDecisionRecord]:
    # Look up an accepted policy decision by its original submission ID.
    if not _is_submission_id(submission_id):
        raise ValueError("Invalid submission_id")

    with _read_connection(connection) as conn:
        return fetch_policy_decision_by_submission_id(
            conn,
            submission_id,
        )


def fetch_request_policy_decisions(connection: sqlite3.Connection, request_id: str) -> List[PolicyDecisionRecord]:
    rows = connection.execute(
        f"SELECT {_DECISION_COLUMNS} FROM policy_decisions WHERE request_id = ? "
        "ORDER BY accepted_at, policy_decision_id",
        (request_id,),
    ).fetchall()
    return [_row_to_decision(r) for r in rows]


# ---- refusals (audit) ----
_REFUSAL_COLUMNS = (
    "refusal_id, evaluation_id, request_id, circle_id, member_id, device_id, action, "
    "reason_code, policy_version, proof_status, verification_mode, request_hash, "
    "evaluated_at, received_at, submission_id, decision, response, proof_ref, proof_digest"
)


def insert_policy_refusal(
    connection: sqlite3.Connection,
    r: PolicyRefusalRecord,
) -> PolicyRefusalRecord:
    # Insert a refusal, safe to repeat, keyed on evaluation_id.
    # If a row already exists for that evaluation, it is only returned when its data is the
    # same (ignoring the generated refusal_id). Different data under the same evaluation_id
    # raises IntegrityError instead of quietly handing back the older row.

    if not isinstance(r, PolicyRefusalRecord):
        raise TypeError("r must be a PolicyRefusalRecord")

    # New refusals tied to a request need the original submission ID. Old rows (NULL) still
    # read fine, and SELECT_EXPECTED_SENDER isn't an HTTP decision submission.
    if r.action != Action.SELECT_EXPECTED_SENDER:
        if not _is_submission_id(r.submission_id):
            raise ValueError(
                "Request-specific refusals require a valid submission_id"
            )

    validate_action_outcome(
        r.action,
        r.decision,
        r.response,
        required=False,
    )

    connection.execute(
        f"""
        INSERT INTO policy_refusals ({_REFUSAL_COLUMNS})
        VALUES ({', '.join('?' * 19)})
        ON CONFLICT(evaluation_id) DO NOTHING
        """,
        (
            r.refusal_id,
            r.evaluation_id,
            r.request_id,
            r.circle_id,
            r.member_id,
            r.device_id,
            r.action,
            r.reason_code,
            r.policy_version,
            r.proof_status,
            r.verification_mode,
            r.request_hash,
            _ts(r.evaluated_at),
            _ts(r.received_at),
            r.submission_id,
            r.decision,
            r.response,
            r.proof_ref,
            r.proof_digest,
        ),
    )

    row = connection.execute(
        f"SELECT {_REFUSAL_COLUMNS} FROM policy_refusals WHERE evaluation_id = ?",
        (r.evaluation_id,),
    ).fetchone()

    if row is None:
        raise sqlite3.IntegrityError(
            "Policy refusal could not be retrieved after insertion."
        )

    expected = (
        r.evaluation_id, r.request_id, r.circle_id, r.member_id, r.device_id, r.action,
        r.reason_code, r.policy_version, r.proof_status, r.verification_mode, r.request_hash,
        _ts(r.evaluated_at), _ts(r.received_at), r.submission_id,
        r.decision, r.response, r.proof_ref, r.proof_digest,
    )

    if tuple(row[1:]) != expected:
        raise sqlite3.IntegrityError(
            "An evaluation_id already exists with a different refusal."
        )

    return _row_to_refusal(row)


def _row_to_refusal(row) -> PolicyRefusalRecord:
    return PolicyRefusalRecord(
        refusal_id=row[0],
        evaluation_id=row[1],
        request_id=row[2],
        circle_id=row[3],
        member_id=row[4],
        device_id=row[5],
        action=row[6],
        reason_code=row[7],
        policy_version=row[8],
        proof_status=row[9],
        verification_mode=row[10],
        request_hash=row[11],
        evaluated_at=_parse_required(row[12], "evaluated_at"),
        # received_at is allowed to be NULL for SELECT_EXPECTED_SENDER refusals.
        received_at=_parse(row[13]),
        submission_id=row[14],
        decision=row[15],
        response=row[16],
        proof_ref=row[17],
        proof_digest=row[18],
    )


def fetch_request_policy_refusals(connection: sqlite3.Connection, request_id: str) -> List[PolicyRefusalRecord]:
    rows = connection.execute(
        f"""
        SELECT {_REFUSAL_COLUMNS}
        FROM policy_refusals
        WHERE request_id = ?
        ORDER BY evaluated_at, refusal_id
        """,
        (request_id,),
    ).fetchall()

    return [_row_to_refusal(r) for r in rows]


# ---- preliminary / transactional sender-selection evaluations ----
_PRELIMINARY_COLUMNS = (
    "evaluation_id, circle_id, member_id, action, eligible, reason_code, policy_version, "
    "request_id, device_id, request_hash, proof_status, verification_mode, proof_digest, "
    "evaluated_at, received_at, stage, transaction_outcome, requester_id, expected_sender_id, "
    "submission_id, decision, response"
)


def _preliminary_values(
    r: PolicyPreliminaryEvaluationRecord,
) -> tuple:
    return (
        r.evaluation_id,
        r.circle_id,
        r.member_id,
        r.action,
        1 if r.eligible else 0,
        r.reason_code,
        r.policy_version,
        r.request_id,
        r.device_id,
        r.request_hash,
        r.proof_status,
        r.verification_mode,
        r.proof_digest,
        _ts(r.evaluated_at),
        _ts(r.received_at),
        r.stage,
        r.transaction_outcome,
        r.requester_id,
        r.expected_sender_id,
        r.submission_id,
        r.decision,
        r.response,
    )


def _row_to_preliminary(row) -> PolicyPreliminaryEvaluationRecord:
    return PolicyPreliminaryEvaluationRecord(
        evaluation_id=row[0],
        circle_id=row[1],
        member_id=row[2],
        action=row[3],
        eligible=bool(row[4]),
        reason_code=row[5],
        policy_version=row[6],
        request_id=row[7],
        device_id=row[8],
        request_hash=row[9],
        proof_status=row[10],
        verification_mode=row[11],
        proof_digest=row[12],
        evaluated_at=_parse_required(row[13], "evaluated_at"),
        received_at=_parse(row[14]),
        stage=row[15],
        transaction_outcome=row[16],
        requester_id=row[17],
        expected_sender_id=row[18],
        submission_id=row[19],
        decision=row[20],
        response=row[21],
    )


def insert_preliminary_evaluations(
    connection: sqlite3.Connection,
    records: List[PolicyPreliminaryEvaluationRecord],
) -> List[PolicyPreliminaryEvaluationRecord]:
    # Insert a batch of preliminary evaluation records, safe to repeat.
    # The caller owns the transaction. This never commits or closes it.

    for record in records:
        if not isinstance(record, PolicyPreliminaryEvaluationRecord):
            raise TypeError("record must be a PolicyPreliminaryEvaluationRecord")

        if (
            not isinstance(record.evaluation_id, str)
            or not record.evaluation_id.strip()
        ):
            raise ValueError(
                "evaluation_id must be a non-empty string"
            )

        for name in ("circle_id", "member_id", "action", "reason_code"):
            value = getattr(record, name)

            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"{name} must be a non-empty string"
                )

        if type(record.eligible) is not bool:
            raise ValueError("eligible must be a boolean")

        # New evaluations tied to a request need the original submission ID.
        if record.action != Action.SELECT_EXPECTED_SENDER and record.submission_id is None:
            raise ValueError("Request-specific evaluations require a submission_id")

        # If an ID is given at all, it has to be well formed, whatever the action is.
        if record.submission_id is not None and not _is_submission_id(
            record.submission_id
        ):
            raise ValueError("Invalid submission_id")

        validate_action_outcome(
            record.action,
            record.decision,
            record.response,
            required=False,
        )

        if record.policy_version is not None and (
            type(record.policy_version) is not int or record.policy_version <= 0
        ):
            raise ValueError("policy_version must be a positive integer")

        # Check the evaluation stage.
        if not isinstance(record.stage, str) or record.stage not in {
            "PRELIMINARY",
            "TRANSACTIONAL",
        }:
            raise ValueError("Invalid evaluation stage")

        # Check the transaction outcome.
        if not isinstance(record.transaction_outcome, str) or record.transaction_outcome not in {
            "NOT_APPLICABLE",
            "COMMITTED",
            "ROLLED_BACK",
        }:
            raise ValueError("Invalid transaction outcome")

        # A preliminary evaluation can't have a transaction outcome.
        if record.stage == "PRELIMINARY":
            if record.transaction_outcome != "NOT_APPLICABLE":
                raise ValueError(
                    "Preliminary evaluations must use NOT_APPLICABLE."
                )

        # A transactional evaluation has to say how its transaction ended.
        if record.stage == "TRANSACTIONAL":
            if record.transaction_outcome not in {
                "COMMITTED",
                "ROLLED_BACK",
            }:
                raise ValueError(
                    "Transactional evaluations must have a transaction outcome."
                )

        # The optional string fields.
        for name in (
            "requester_id",
            "expected_sender_id",
            "request_id",
            "device_id",
            "request_hash",
            "proof_status",
            "verification_mode",
            "proof_digest",
            "submission_id",
        ):
            value = getattr(record, name)

            if value is not None and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValueError(
                    f"{name} must be None or a non-empty string"
                )

        _ts(record.evaluated_at)
        _ts(record.received_at)

    if not records:
        return []

    evaluation_ids = [r.evaluation_id for r in records]

    if len(evaluation_ids) != len(set(evaluation_ids)):
        raise ValueError("Duplicate evaluation_id values in the input batch.")

    connection.executemany(
        f"""
        INSERT INTO policy_preliminary_evaluations ({_PRELIMINARY_COLUMNS})
        VALUES ({', '.join('?' * 22)})
        ON CONFLICT(evaluation_id) DO NOTHING
        """,
        [_preliminary_values(r) for r in records],
    )

    placeholders = ", ".join("?" for _ in evaluation_ids)

    rows = connection.execute(
        f"""
        SELECT {_PRELIMINARY_COLUMNS}
        FROM policy_preliminary_evaluations
        WHERE evaluation_id IN ({placeholders})
        """,
        evaluation_ids,
    ).fetchall()

    rows_by_id = {row[0]: row for row in rows}

    if len(rows_by_id) != len(set(evaluation_ids)):
        raise sqlite3.IntegrityError(
            "One or more preliminary evaluations could not be retrieved."
        )

    for record in records:
        if tuple(rows_by_id[record.evaluation_id]) != _preliminary_values(record):
            raise sqlite3.IntegrityError(
                "An evaluation_id already exists with different evaluation data."
            )

    return [_row_to_preliminary(rows_by_id[evaluation_id]) for evaluation_id in evaluation_ids]


def insert_preliminary_evaluation(
    connection: sqlite3.Connection,
    record: PolicyPreliminaryEvaluationRecord,
) -> PolicyPreliminaryEvaluationRecord:
    # Wrapper around insert_preliminary_evaluations() for a single record.
    return insert_preliminary_evaluations(connection, [record])[0]


def fetch_preliminary_evaluations(
    connection: sqlite3.Connection, circle_id: str
) -> List[PolicyPreliminaryEvaluationRecord]:
    rows = connection.execute(
        f"""
        SELECT {_PRELIMINARY_COLUMNS}
        FROM policy_preliminary_evaluations
        WHERE circle_id = ?
        ORDER BY evaluated_at, evaluation_id
        """,
        (circle_id,),
    ).fetchall()
    return [_row_to_preliminary(r) for r in rows]


# ---- durable Midnight proof storage ----
_STORED_PROOF_COLUMNS = (
    "submission_id, proof_ref, received_at, proof, proof_digest, "
    "verification_status, verification_mode, verified_at, "
    "circle_id, action, request_id, request_hash, member_id, "
    "device_id, challenge_id, challenge_commitment, policy_version, "
    "response, context_version, requester_id, expected_sender_id, "
    "expires_at, credential_id, credential_commitment, "
    "commitment_version, credential_version, "
    "context_digest, verifier_key_sha256"
)


def _stored_proof_values(record: StoredProofRecord) -> tuple:
    # Check the stored proof info and turn it into values for the database.

    if not isinstance(record, StoredProofRecord):
        raise TypeError("record must be a StoredProofRecord")

    if record.verification_status != "VERIFIED":
        raise ValueError(
            "Only successfully verified proofs can be stored"
        )

    if not isinstance(record.proof, str) or not record.proof:
        raise ValueError("proof must be a non-empty string")

    expected_digest = bound_proof_digest(record.proof, record.context_binding)

    if record.proof_digest != expected_digest:
        raise ValueError(
            "proof_digest does not match the original proof"
        )

    binding = record.context_binding

    if not isinstance(binding, ProofContextBinding):
        raise ValueError("context_binding must be a ProofContextBinding")

    return (
        record.submission_id,
        record.proof_ref,
        _ts(record.received_at),
        record.proof,
        record.proof_digest,
        record.verification_status,
        record.verification_mode,
        _ts(record.verified_at),
        binding.circle_id,
        binding.action,
        binding.request_id,
        binding.request_hash,
        binding.member_id,
        binding.device_id,
        binding.challenge_id,
        binding.challenge_commitment,
        binding.policy_version,
        binding.response,
        binding.context_version,
        binding.requester_id,
        binding.expected_sender_id,
        binding.expires_at,
        binding.credential_id,
        binding.credential_commitment,
        binding.commitment_version,
        binding.credential_version,
        record.context_digest,
        record.verifier_key_sha256,
    )


def _row_to_stored_proof(row) -> StoredProofRecord:
    binding = ProofContextBinding(
        circle_id=row[8],
        action=row[9],
        request_id=row[10],
        request_hash=row[11],
        member_id=row[12],
        device_id=row[13],
        challenge_id=row[14],
        challenge_commitment=row[15],
        policy_version=row[16],
        response=row[17],
        context_version=row[18],
        requester_id=row[19],
        expected_sender_id=row[20],
        expires_at=row[21],
        credential_id=row[22],
        credential_commitment=row[23],
        commitment_version=row[24],
        credential_version=row[25],
    )

    return StoredProofRecord(
        submission_id=row[0],
        proof_ref=row[1],
        received_at=_parse_required(row[2], "received_at"),
        proof=row[3],
        proof_digest=row[4],
        verification_status=row[5],
        verification_mode=row[6],
        verified_at=_parse_required(row[7], "verified_at"),
        context_binding=binding,
        context_digest=row[26],
        verifier_key_sha256=row[27],
    )


def save_stored_proof(
    connection: sqlite3.Connection,
    record: StoredProofRecord,
) -> StoredProofRecord:
    # Save the original proof and its successful Stage 1 verification info.
    #
    # Safe to repeat per submission_id: if a row already exists, it is returned only when it
    # holds exactly the same data (at whole-second precision). Different data under the same
    # submission_id raises IntegrityError. A proof_ref already used by another submission also
    # raises IntegrityError (UNIQUE constraint).
    #
    # Only call this after the real verifier returned VERIFIED and the service checked that
    # result against the exact submission and the authoritative context. The caller owns the
    # transaction. This never commits, rolls back or closes it, and it always needs an
    # explicit connection.
    if not isinstance(record, StoredProofRecord):
        raise TypeError("record must be a StoredProofRecord")

    values = _stored_proof_values(record)

    connection.execute(
        f"""
        INSERT INTO stored_proofs ({_STORED_PROOF_COLUMNS})
        VALUES ({', '.join('?' * len(values))})
        ON CONFLICT(submission_id) DO NOTHING
        """,
        values,
    )

    row = connection.execute(
        f"SELECT {_STORED_PROOF_COLUMNS} FROM stored_proofs WHERE submission_id = ?",
        (record.submission_id,),
    ).fetchone()

    if row is None:
        raise sqlite3.IntegrityError(
            "Stored proof could not be retrieved after insertion."
        )

    if tuple(row) != values:
        raise sqlite3.IntegrityError(
            "A submission_id already has a different stored proof."
        )

    return _row_to_stored_proof(row)


def get_proof_by_submission_id(
    submission_id: str,
    connection: Optional[sqlite3.Connection] = None,
) -> Optional[StoredProofRecord]:
    # Get the stored proof for an original submission, or None if there isn't one.
    if not _is_submission_id(submission_id):
        raise ValueError("Invalid submission_id")

    with _read_connection(connection) as conn:
        row = conn.execute(
            f"SELECT {_STORED_PROOF_COLUMNS} "
            "FROM stored_proofs WHERE submission_id = ?",
            (submission_id,),
        ).fetchone()

        return _row_to_stored_proof(row) if row else None


def get_proof_by_ref(
    proof_ref: str,
    connection: Optional[sqlite3.Connection] = None,
) -> Optional[StoredProofRecord]:
    # Get the stored proof for a proof_ref, or None if there isn't one.
    if not isinstance(proof_ref, str) or not proof_ref.strip():
        raise ValueError("proof_ref must be a non-empty string")

    with _read_connection(connection) as conn:
        row = conn.execute(
            f"SELECT {_STORED_PROOF_COLUMNS} "
            "FROM stored_proofs WHERE proof_ref = ?",
            (proof_ref,),
        ).fetchone()

        return _row_to_stored_proof(row) if row else None