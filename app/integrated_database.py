"""Shared P1, P2, P3 and P4 database initialization."""

from app import database

from app.corroboration_store import (
    initialize_corroboration_tables,
)

from app.request_integration import (
    configure_request_dependencies,
)

from backend.app.repositories.request_repository import (
    initialize_request_tables,
)

from backend.app.repositories.challenge_repository import (
    initialize_challenge_tables,
)


def initialize_integrated_tables(connection):

    if not connection.in_transaction:
        raise RuntimeError(
            "An active caller-owned transaction is required"
        )

    initialize_request_tables(connection)
    initialize_challenge_tables(connection)
    initialize_corroboration_tables(connection)

    challenge_columns = {
        row[1]
        for row in connection.execute(
            "PRAGMA table_info(challenges)"
        )
    }

    if not {"challengeId", "requestId", "state"}.issubset(
        challenge_columns
    ):
        raise RuntimeError(
            "Incompatible challenge schema. "
            "An explicit migration is required."
        )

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
                REFERENCES challenges(challengeId)
        )
    """)

    foreign_keys = list(
        connection.execute(
            "PRAGMA foreign_key_list(decisions)"
        )
    )

    if not any(
        row[2] == "challenges"
        and row[3] == "challenge_id"
        and row[4] == "challengeId"
        for row in foreign_keys
    ):
        raise RuntimeError(
            "Incompatible decision foreign key. "
            "An explicit migration is required."
        )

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

    from decisions.durable_receipt_recovery import initialize_recovery_table
    initialize_recovery_table(connection)


def initialize_integrated_database():

    database.initialize_database()

    with database.transaction() as connection:
        initialize_integrated_tables(connection)

    configure_request_dependencies()
