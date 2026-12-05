import sqlite3
import os
from contextlib import contextmanager
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATABASE_PATH = Path(os.environ.get("DEEPPROOF_DB_PATH", str(BASE_DIR / "deepproof.db"))).resolve()


def get_connection():
    connection = sqlite3.connect(DATABASE_PATH, timeout=10.0)

    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")

    return connection


@contextmanager
def transaction():
    """Own one write transaction. Repositories must not commit it themselves."""
    connection = get_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_foundation_tables(connection):
    """Initialize foundation tables in a caller-owned transaction."""
    if not connection.in_transaction:
        raise RuntimeError("Active migration transaction required.")
    if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        raise RuntimeError("Foreign keys must be enabled before migration.")
    schema = """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS devices (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            device_name TEXT NOT NULL,
            device_type TEXT NOT NULL,
            trust_status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL,
            last_used TEXT,
            compromised_at TEXT,
            FOREIGN KEY (owner_id) REFERENCES users(id)
        );
        """
    for statement in schema.split(";"):
        if statement.strip():
            connection.execute(statement)
    # Additive migration: preserve existing device records.
    columns = {row['name'] for row in connection.execute('PRAGMA table_info(devices)')}
    if 'public_key' not in columns:
        connection.execute('ALTER TABLE devices ADD COLUMN public_key TEXT')

    connection.execute('''
        CREATE TABLE IF NOT EXISTS device_trust_history (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id TEXT NOT NULL REFERENCES devices(id),
            previous_status TEXT CHECK (previous_status IN ('ACTIVE', 'SUSPENDED', 'COMPROMISED', 'REVOKED')),
            new_status TEXT NOT NULL CHECK (new_status IN ('ACTIVE', 'SUSPENDED', 'COMPROMISED', 'REVOKED')),
            effective_at TEXT NOT NULL,
            reason TEXT
        )
    ''')
    connection.execute('''
        CREATE INDEX IF NOT EXISTS idx_device_trust_history
        ON device_trust_history(device_id, effective_at, event_id)
    ''')
    from app.membership_service import initialize_membership_tables
    initialize_membership_tables(connection)

    from app.credential_registry import initialize_credential_tables
    initialize_credential_tables(connection)

    from app.account_schema import initialize_account_tables
    initialize_account_tables(connection)

    from app.device_onboarding_schema import initialize_device_onboarding_tables
    initialize_device_onboarding_tables(connection)
    from app.circle_onboarding_schema import initialize_circle_onboarding_tables
    initialize_circle_onboarding_tables(connection)

    from app.foundation_migrations import (
        apply_foundation_migrations,
    )

    apply_foundation_migrations(connection)


def initialize_database():
    """Initialize the standalone foundation database atomically."""
    with transaction() as connection:
        initialize_foundation_tables(connection)
