import re
import sqlite3

from datetime import datetime

from shared.schemas import OutcomeResponse

from decisions.decision_store import (
    read_connection,
    write_connection,
)


class FinalisationConflictError(Exception):
    """An existing finalisation cannot be replaced."""


def initialise_finalisation_store(db_path: str) -> None:
    """
    Create the provisional local finalisation table.

    The physical schema will be aligned with Person 1's
    shared database during integration.
    """

    with write_connection(db_path=db_path) as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS finalisations (
                request_id TEXT PRIMARY KEY,
                request_hash TEXT NOT NULL,
                outcome TEXT NOT NULL,
                reason_code TEXT NOT NULL,
                policy_version INTEGER NOT NULL
                    CHECK (policy_version >= 1),
                is_final INTEGER NOT NULL
                    CHECK (is_final = 1),
                finalised_at TEXT NOT NULL
            )
        """)


def validate_finalisation(
    *,
    request_id: str,
    request_hash: str,
    outcome: str,
    reason_code: str,
    policy_version: int,
    finalised_at: str,
) -> None:
    """Validate the finalisation record structure."""

    if not isinstance(request_id, str):
        raise ValueError("Invalid request ID")

    if not re.fullmatch(
        r"req_[0-9a-f]{8}-"
        r"[0-9a-f]{4}-"
        r"[0-9a-f]{4}-"
        r"[0-9a-f]{4}-"
        r"[0-9a-f]{12}",
        request_id,
    ):
        raise ValueError("Invalid request ID format")

    if (
        not isinstance(request_hash, str)
        or not re.fullmatch(
            r"[0-9a-f]{64}",
            request_hash,
        )
    ):
        raise ValueError("Invalid request hash")

    # Reuse the existing outcome consistency validation.
    OutcomeResponse.model_validate({
        "requestId": request_id,
        "outcome": outcome,
        "reason": reason_code,
        "reasonCode": reason_code,
        "policyVersion": policy_version,
        "isFinal": True,
    })

    if (
        not isinstance(finalised_at, str)
        or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
            r"T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
            finalised_at,
        )
    ):
        raise ValueError("Invalid finalisation timestamp")

    datetime.strptime(
        finalised_at,
        "%Y-%m-%dT%H:%M:%SZ",
    )


def get_finalisation_record(
    request_id: str,
    connection: sqlite3.Connection | None = None,
) -> dict | None:
    """
    Retrieve the authoritative persisted finalisation.

    None means no finalisation exists.

    Database failures must propagate to the caller.
    """

    with read_connection(connection) as conn:

        result = conn.execute(
            """
            SELECT
                request_id,
                request_hash,
                outcome,
                reason_code,
                policy_version,
                is_final,
                finalised_at
            FROM finalisations
            WHERE request_id = ?
            """,
            (request_id,),
        ).fetchone()

        if result is None:
            return None

        return {
            "requestId": result[0],
            "requestHash": result[1],
            "outcome": result[2],
            "reasonCode": result[3],
            "policyVersion": result[4],
            "isFinal": bool(result[5]),
            "finalisedAt": result[6],
        }


def save_finalisation(
    *,
    request_id: str,
    request_hash: str,
    outcome: str,
    reason_code: str,
    policy_version: int,
    finalised_at: str,
    connection: sqlite3.Connection | None = None,
    db_path: str | None = None,
) -> dict:
    """
    Persist an already validated final outcome.

    An identical retry returns the original record.

    Conflicting finalisations are rejected.

    The caller must establish that finalisation is
    permitted using authoritative request, policy,
    evidence and shared-clock information.
    """

    validate_finalisation(
        request_id=request_id,
        request_hash=request_hash,
        outcome=outcome,
        reason_code=reason_code,
        policy_version=policy_version,
        finalised_at=finalised_at,
    )

    with write_connection(connection, db_path) as conn:

        existing = get_finalisation_record(
            request_id,
            conn,
        )

        if existing is not None:

            expected_fields = {
                "requestHash": request_hash,
                "outcome": outcome,
                "reasonCode": reason_code,
                "policyVersion": policy_version,
            }

            for field, value in expected_fields.items():

                if existing[field] != value:
                    raise FinalisationConflictError(
                        f"Cannot change finalised {field}"
                    )

            # Preserve the original finalisedAt timestamp,
            # even when a retry supplies a newer timestamp.
            return existing

        conn.execute(
            """
            INSERT INTO finalisations (
                request_id,
                request_hash,
                outcome,
                reason_code,
                policy_version,
                is_final,
                finalised_at
            )
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (
                request_id,
                request_hash,
                outcome,
                reason_code,
                policy_version,
                finalised_at,
            ),
        )

        return get_finalisation_record(
            request_id,
            conn,
        )