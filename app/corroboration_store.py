
"""Persistent storage for accepted DeepProof corroboration evidence."""

import json
import sqlite3
from contextlib import contextmanager

from app.database import get_connection, transaction


class DuplicateCorroborationError(Exception):
    """A circle member has already corroborated this request."""


@contextmanager
def _read_connection(connection=None):
    """Reuse a caller-owned connection or open a local read connection."""
    if connection is not None:
        yield connection
        return

    local_connection = get_connection()

    try:
        yield local_connection
    finally:
        local_connection.close()


def initialize_corroboration_tables(
    connection: sqlite3.Connection,
) -> None:
    """Create corroboration storage within the caller's transaction."""

    connection.execute("""
        CREATE TABLE IF NOT EXISTS corroborations (
            request_id TEXT NOT NULL
                REFERENCES requests(requestId)
                ON UPDATE RESTRICT
                ON DELETE RESTRICT,
            corroborator_member_id TEXT NOT NULL
                REFERENCES circle_members(member_id),
            device_id TEXT NOT NULL
                REFERENCES devices(id),
            signed_payload_json TEXT NOT NULL,
            signature TEXT NOT NULL,
            received_at TEXT NOT NULL,
            accepted_at TEXT NOT NULL,
            policy_decision_id TEXT NOT NULL UNIQUE,

            PRIMARY KEY (
                request_id,
                corroborator_member_id
            ),

            CHECK (received_at <= accepted_at)
        )
    """)


def initialize_corroboration_storage() -> None:
    """Initialize storage using the shared database transaction."""

    with transaction() as connection:
        initialize_corroboration_tables(connection)


def has_accepted_corroboration(
    request_id: str,
    corroborator_member_id: str,
    connection: sqlite3.Connection | None = None,
) -> bool:
    """Check whether a member has already corroborated a request."""

    with _read_connection(connection) as conn:
        row = conn.execute("""
            SELECT 1
            FROM corroborations
            WHERE request_id = ?
              AND corroborator_member_id = ?
        """, (
            request_id,
            corroborator_member_id,
        )).fetchone()

        return row is not None


def save_accepted_corroboration(
    *,
    corroborator_member_id: str,
    signed_payload: dict,
    signature: str,
    received_at: str,
    accepted_at: str,
    policy_decision_id: str,
    connection: sqlite3.Connection,
) -> None:
    """
    Persist evidence already validated by the acceptance workflow.

    The caller owns the transaction and must complete signature,
    request, device, membership and policy validation before calling.
    """

    if not connection.in_transaction:
        raise RuntimeError(
            "Corroboration acceptance requires an active transaction"
        )

    request_id = signed_payload["requestId"]
    device_id = signed_payload["deviceId"]

    if signed_payload["corroboratorId"] != corroborator_member_id:
        raise ValueError("Corroborator identity mismatch")

    if signed_payload["decision"] != "CORROBORATED":
        raise ValueError("Invalid corroboration decision")

    if signed_payload["response"] not in (
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    ):
        raise ValueError("Invalid corroboration response")

    if not (
        signed_payload["signedAt"]
        <= received_at
        <= accepted_at
        < signed_payload["expiresAt"]
    ):
        raise ValueError("Invalid corroboration timestamp ordering")

    if not signature or not policy_decision_id:
        raise ValueError("Missing required evidence information")

    payload_json = json.dumps(
        signed_payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )

    cursor = connection.execute("""
        INSERT INTO corroborations (
            request_id,
            corroborator_member_id,
            device_id,
            signed_payload_json,
            signature,
            received_at,
            accepted_at,
            policy_decision_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (
            request_id,
            corroborator_member_id
        ) DO NOTHING
    """, (
        request_id,
        corroborator_member_id,
        device_id,
        payload_json,
        signature,
        received_at,
        accepted_at,
        policy_decision_id,
    ))

    if cursor.rowcount != 1:
        raise DuplicateCorroborationError(
            "Member has already corroborated this request"
        )


def get_verified_corroborations(
    request_id: str,
    connection: sqlite3.Connection | None = None,
) -> list[dict]:
    """Retrieve historically accepted corroboration evidence."""

    with _read_connection(connection) as conn:
        rows = conn.execute("""
            SELECT
                signed_payload_json,
                signature,
                received_at,
                accepted_at,
                policy_decision_id
            FROM corroborations
            WHERE request_id = ?
            ORDER BY corroborator_member_id COLLATE BINARY
        """, (request_id,)).fetchall()

        return [
            {
                "signedPayload": json.loads(
                    row["signed_payload_json"]
                ),
                "signature": row["signature"],
                "verified": True,
                "eligible": True,
                "receivedAt": row["received_at"],
                "acceptedAt": row["accepted_at"],
                "policyDecisionId": row["policy_decision_id"],
            }
            for row in rows
        ]


# --------------------------------------------------
# 67E.5B: Accepted evidence retrieval for internal retry
# --------------------------------------------------

def get_corroboration_by_policy_decision_id(
    policy_decision_id: str,
    connection: sqlite3.Connection | None = None,
) -> dict | None:
    """
    Retrieve original accepted evidence by its unique policy ID.

    None means no matching evidence exists.
    Database and malformed-record failures must propagate.

    A supplied connection remains owned by the caller.
    """

    if (
        not isinstance(policy_decision_id, str)
        or not policy_decision_id.strip()
    ):
        raise ValueError("Invalid policy decision identifier")

    with _read_connection(connection) as conn:

        row = conn.execute("""
            SELECT
                request_id,
                corroborator_member_id,
                device_id,
                signed_payload_json,
                signature,
                received_at,
                accepted_at,
                policy_decision_id
            FROM corroborations
            WHERE policy_decision_id = ?
        """, (policy_decision_id,)).fetchone()

        if row is None:
            return None

        payload = json.loads(row["signed_payload_json"])

        if not isinstance(payload, dict):
            raise ValueError("Invalid stored corroboration payload")

        if (
            payload.get("requestId") != row["request_id"]
            or payload.get("corroboratorId")
                != row["corroborator_member_id"]
            or payload.get("deviceId") != row["device_id"]
            or row["policy_decision_id"] != policy_decision_id
        ):
            raise ValueError(
                "Stored corroboration identity mismatch"
            )

        return {
            "signedPayload": payload,
            "signature": row["signature"],
            "verified": True,
            "eligible": True,
            "receivedAt": row["received_at"],
            "acceptedAt": row["accepted_at"],
            "policyDecisionId": row["policy_decision_id"],
        }


def get_accepted_corroborator_ids(
    request_id: str,
    connection: sqlite3.Connection | None = None,
) -> frozenset[str]:
    """Retrieve distinct authoritative corroborator membership IDs."""

    with _read_connection(connection) as conn:
        rows = conn.execute("""
            SELECT corroborator_member_id
            FROM corroborations
            WHERE request_id = ?
        """, (request_id,)).fetchall()

        return frozenset(
            row["corroborator_member_id"]
            for row in rows
        )
