import json
import sqlite3

from app import database

from contextlib import closing, contextmanager
from datetime import datetime

from shared.schemas import (
    DecisionError,
    SignedDecisionPayload,
)

from decisions.validation import DecisionValidationException


# An explicit override is retained for isolated regression tests.
DATABASE_PATH = None


def open_connection(
    db_path: str | None = None,
) -> sqlite3.Connection:
    """
    Open an owned database connection.

    Production connections use Person 1's authoritative
    database configuration.

    Explicit database paths remain supported for
    isolated regression testing.
    """

    selected_path = (
        db_path if db_path is not None else DATABASE_PATH
    )

    if selected_path is None:
        return database.get_connection()

    connection = sqlite3.connect(
        selected_path,
        timeout=10,
    )

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


@contextmanager
def read_connection(
    connection: sqlite3.Connection | None = None,
    db_path: str | None = None,
):
    """
    Use a supplied connection without taking ownership.

    Otherwise, open and close an owned read connection.
    """

    if connection is not None:
        yield connection
        return

    with closing(
        open_connection(db_path or DATABASE_PATH)
    ) as owned_connection:
        yield owned_connection


@contextmanager
def write_connection(
    connection: sqlite3.Connection | None = None,
    db_path: str | None = None,
):
    """
    Use an existing caller-controlled transaction.

    Otherwise, manage a local transaction for testing.
    """

    if connection is not None:

        if not connection.in_transaction:
            raise RuntimeError(
                "Supplied connection requires an active transaction"
            )

        yield connection
        return

    with closing(
        open_connection(db_path or DATABASE_PATH)
    ) as owned_connection:

        try:
            owned_connection.execute("BEGIN IMMEDIATE")

            yield owned_connection

            owned_connection.commit()

        except BaseException:
            owned_connection.rollback()
            raise


def initialise_store(db_path: str) -> None:
    """
    Create provisional local tables for independent testing.

    This is not the final shared database schema.
    """

    with write_connection(db_path=db_path) as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS challenges (
                challenge_id TEXT PRIMARY KEY,
                request_id TEXT NOT NULL UNIQUE,
                state TEXT NOT NULL
                    CHECK (
                        state IN ('issued', 'used', 'expired')
                    )
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS decisions (
                request_id TEXT PRIMARY KEY,

                challenge_id TEXT NOT NULL UNIQUE,

                decision TEXT NOT NULL
                    CHECK (
                        decision IN ('CONFIRMED', 'REJECTED')
                    ),

                device_id TEXT NOT NULL,
                signed_at TEXT NOT NULL,
                signature TEXT NOT NULL,
                signed_payload TEXT NOT NULL,

                received_at TEXT NOT NULL,
                accepted_at TEXT NOT NULL,
                policy_decision_id TEXT NOT NULL,

                FOREIGN KEY (challenge_id)
                    REFERENCES challenges(challenge_id)
            )
        """)

        # Detect an outdated local database rather than
        # silently operating with an incompatible schema.

        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(decisions)"
            )
        }

        required_columns = {
            "received_at",
            "accepted_at",
            "policy_decision_id",
        }

        if not required_columns.issubset(columns):
            raise RuntimeError(
                "Outdated decision table. "
                "An explicit database migration is required."
            )


        from decisions.historical_trust_migrations import (
            apply_decision_migrations,
        )

        apply_decision_migrations(connection)


def save_challenge(
    *,
    challenge_id: str,
    request_id: str,
    db_path: str | None = None,
    connection: sqlite3.Connection | None = None,
) -> None:
    """Register a challenge in the provisional local store."""

    with write_connection(connection, db_path) as conn:

        conn.execute(
            """
            INSERT INTO challenges (
                challenge_id,
                request_id,
                state
            )
            VALUES (?, ?, 'issued')
            """,
            (challenge_id, request_id),
        )


def validate_evidence_metadata(
    *,
    signed_payload: dict,
    received_at: str,
    accepted_at: str,
    policy_decision_id: str,
) -> None:
    """Validate accepted evidence metadata."""

    SignedDecisionPayload.model_validate(signed_payload)

    if (
        not isinstance(policy_decision_id, str)
        or not policy_decision_id.strip()
    ):
        raise ValueError("Missing policy decision ID")

    timestamps = []

    for value in (
        signed_payload["signedAt"],
        received_at,
        accepted_at,
        signed_payload["expiresAt"],
    ):

        if not isinstance(value, str):
            raise ValueError("Timestamp must be a string")

        parsed = datetime.strptime(
            value,
            "%Y-%m-%dT%H:%M:%SZ",
        )

        if parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
            raise ValueError("Invalid timestamp format")

        timestamps.append(parsed)

    signed, received, accepted, expires = timestamps

    if not signed <= received <= accepted < expires:
        raise DecisionValidationException(
            DecisionError.CHALLENGE_EXPIRED
        )


def save_decision(
    *,
    request_id: str,
    challenge_id: str,
    decision: str,
    device_id: str,
    signed_at: str,
    signature: str,
    signed_payload: dict,
    received_at: str,
    accepted_at: str,
    policy_decision_id: str,
    db_path: str | None = None,
    connection: sqlite3.Connection | None = None,
    request_service=None,
) -> None:
    """
    Persist an already validated direct sender decision.

    When request_service is supplied, consume the
    challenge through the authoritative lifecycle service.

    Otherwise, use the provisional local challenge
    implementation for independent regression testing.

    Challenge consumption and decision persistence
    must belong to the same transaction.
    """

    validate_evidence_metadata(
        signed_payload=signed_payload,
        received_at=received_at,
        accepted_at=accepted_at,
        policy_decision_id=policy_decision_id,
    )

    if not isinstance(signature, str) or not signature:
        raise ValueError("Missing signature")

    # Prevent differences between database fields
    # and the original signed evidence.

    expected_fields = {
        "requestId": request_id,
        "challengeId": challenge_id,
        "decision": decision,
        "deviceId": device_id,
        "signedAt": signed_at,
    }

    for field, expected_value in expected_fields.items():

        if signed_payload[field] != expected_value:
            raise DecisionValidationException(
                DecisionError.INVALID_REQUEST
            )

    # Preserve the original signed field values.
    # Signature verification uses RFC 8785 separately.

    payload_json = json.dumps(
        signed_payload,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )

    with write_connection(connection, db_path) as conn:

        existing = conn.execute(
            """
            SELECT 1
            FROM decisions
            WHERE request_id = ?
            """,
            (request_id,),
        ).fetchone()

        if existing is not None:
            raise DecisionValidationException(
                DecisionError.DECISION_ALREADY_ACCEPTED
            )

        if request_service is not None:

            # Authoritative integration path.
            # Retrieve and consume the challenge using
            # the same caller-controlled transaction.

            challenge = request_service.get_challenge(
                challenge_id,
                connection=conn,
            )

            if challenge is None:
                raise DecisionValidationException(
                    DecisionError.CHALLENGE_NOT_FOUND
                )

            if (
                challenge.get("challengeId") != challenge_id
                or challenge.get("requestId") != request_id
            ):
                raise DecisionValidationException(
                    DecisionError.INVALID_REQUEST
                )

            if challenge.get("state") == "used":
                raise DecisionValidationException(
                    DecisionError.CHALLENGE_ALREADY_USED
                )

            if challenge.get("state") == "expired":
                raise DecisionValidationException(
                    DecisionError.CHALLENGE_EXPIRED
                )

            if challenge.get("state") != "issued":
                raise ValueError(
                    "CHALLENGE_NOT_AVAILABLE"
                )

            consumed = request_service.consume_challenge(
                challenge_id=challenge_id,
                connection=conn,
            )

            if consumed is not True:
                raise ValueError(
                    "CHALLENGE_NOT_AVAILABLE"
                )

        else:

            # Provisional local implementation retained
            # for existing independent regression tests.

            challenge = conn.execute(
                """
                SELECT request_id, state
                FROM challenges
                WHERE challenge_id = ?
                """,
                (challenge_id,),
            ).fetchone()

            if challenge is None:
                raise DecisionValidationException(
                    DecisionError.CHALLENGE_NOT_FOUND
                )

            if challenge[0] != request_id:
                raise DecisionValidationException(
                    DecisionError.INVALID_REQUEST
                )

            if challenge[1] == "used":
                raise DecisionValidationException(
                    DecisionError.CHALLENGE_ALREADY_USED
                )

            if challenge[1] == "expired":
                raise DecisionValidationException(
                    DecisionError.CHALLENGE_EXPIRED
                )

            cursor = conn.execute(
                """
                UPDATE challenges
                SET state = 'used'
                WHERE challenge_id = ?
                  AND request_id = ?
                  AND state = 'issued'
                """,
                (challenge_id, request_id),
            )

            if cursor.rowcount != 1:
                raise DecisionValidationException(
                    DecisionError.CHALLENGE_ALREADY_USED
                )

        conn.execute(
            """
            INSERT INTO decisions (
                request_id,
                challenge_id,
                decision,
                device_id,
                signed_at,
                signature,
                signed_payload,
                received_at,
                accepted_at,
                policy_decision_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request_id,
                challenge_id,
                decision,
                device_id,
                signed_at,
                signature,
                payload_json,
                received_at,
                accepted_at,
                policy_decision_id,
            ),
        )


def has_accepted_sender_decision(
    request_id: str,
    connection: sqlite3.Connection | None = None,
) -> bool:
    """
    Return whether an accepted direct decision exists.

    Database failures propagate rather than returning False.
    """

    with read_connection(connection) as conn:

        result = conn.execute(
            """
            SELECT 1
            FROM decisions
            WHERE request_id = ?
              AND decision IN ('CONFIRMED', 'REJECTED')
            """,
            (request_id,),
        ).fetchone()

        return result is not None


def get_accepted_sender_decision(
    request_id: str,
    connection: sqlite3.Connection | None = None,
) -> dict | None:
    """
    Retrieve original accepted historical evidence.

    None represents a genuinely missing accepted decision.
    """

    with read_connection(connection) as conn:

        result = conn.execute(
            """
            SELECT
                signed_payload,
                signature,
                received_at,
                accepted_at,
                policy_decision_id
            FROM decisions
            WHERE request_id = ?
            """,
            (request_id,),
        ).fetchone()

        if result is None:
            return None

        return {
            "signedPayload": json.loads(result[0]),
            "signature": result[1],
            "receivedAt": result[2],
            "acceptedAt": result[3],
            "policyDecisionId": result[4],
        }


def get_decision(
    db_path: str,
    request_id: str,
) -> dict | None:
    """Retrieve a raw local decision record for testing."""

    with read_connection(db_path=db_path) as conn:

        result = conn.execute(
            """
            SELECT *
            FROM decisions
            WHERE request_id = ?
            """,
            (request_id,),
        ).fetchone()

        return dict(result) if result is not None else None


def get_challenge(
    db_path: str,
    challenge_id: str,
) -> dict | None:
    """Retrieve a provisional local challenge record."""

    with read_connection(db_path=db_path) as conn:

        result = conn.execute(
            """
            SELECT *
            FROM challenges
            WHERE challenge_id = ?
            """,
            (challenge_id,),
        ).fetchone()

        return dict(result) if result is not None else None