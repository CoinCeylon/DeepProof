"""Additive account device and circle trust schema."""


def initialize_device_onboarding_tables(connection):
    if not connection.in_transaction:
        raise RuntimeError(
            "An active caller-owned transaction is required."
        )

    connection.execute("""
        CREATE TABLE IF NOT EXISTS account_devices (
            device_id TEXT PRIMARY KEY
                REFERENCES devices(id),

            registered_at TEXT NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS account_session_devices (
            token_hash TEXT PRIMARY KEY
                REFERENCES account_sessions(token_hash),

            device_id TEXT NOT NULL
                REFERENCES account_devices(device_id),

            bound_at TEXT NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS circle_device_trust (
            circle_id TEXT NOT NULL
                REFERENCES circles(id),

            device_id TEXT NOT NULL
                REFERENCES devices(id),

            member_id TEXT NOT NULL
                REFERENCES circle_members(member_id),

            status TEXT NOT NULL CHECK (
                status IN (
                    'PENDING_APPROVAL',
                    'TRUSTED',
                    'REJECTED',
                    'REVOKED'
                )
            ),

            requested_at TEXT NOT NULL,

            updated_at TEXT NOT NULL,

            decided_by_member_id TEXT
                REFERENCES circle_members(member_id),

            PRIMARY KEY (circle_id, device_id)
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS circle_device_trust_history (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,

            circle_id TEXT NOT NULL,

            device_id TEXT NOT NULL,

            previous_status TEXT CHECK (
                previous_status IN (
                    'PENDING_APPROVAL',
                    'TRUSTED',
                    'REJECTED',
                    'REVOKED'
                )
            ),

            new_status TEXT NOT NULL CHECK (
                new_status IN (
                    'PENDING_APPROVAL',
                    'TRUSTED',
                    'REJECTED',
                    'REVOKED'
                )
            ),

            effective_at TEXT NOT NULL,

            decided_by_member_id TEXT
                REFERENCES circle_members(member_id),

            reason TEXT NOT NULL,

            FOREIGN KEY (circle_id, device_id)
                REFERENCES circle_device_trust(circle_id, device_id)
        )
    """)

    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_circle_device_trust_history
        ON circle_device_trust_history(
            circle_id,
            device_id,
            effective_at,
            event_id
        )
    """)

    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_account_session_device
        ON account_session_devices(device_id)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS account_device_credentials (
            device_id TEXT PRIMARY KEY
                REFERENCES account_devices(device_id),

            credential_hash TEXT NOT NULL UNIQUE
                CHECK (length(credential_hash) = 64),

            created_at TEXT NOT NULL,

            revoked_at TEXT
        )
    """)
