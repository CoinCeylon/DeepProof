"""Persistent account authentication schema.

Existing seeded users remain independent of password-based accounts.
All schema operations use the caller-owned SQLite transaction.
"""


def initialize_account_tables(connection):
    if not connection.in_transaction:
        raise RuntimeError(
            "An active caller-owned transaction is required"
        )

    connection.execute("""
        CREATE TABLE IF NOT EXISTS account_credentials (
            user_id TEXT PRIMARY KEY
                REFERENCES users(id),

            email TEXT NOT NULL
                COLLATE NOCASE UNIQUE,

            password_hash TEXT NOT NULL,

            email_verified INTEGER NOT NULL DEFAULT 0
                CHECK (email_verified IN (0, 1)),

            auth_version INTEGER NOT NULL DEFAULT 1
                CHECK (auth_version >= 1),

            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS account_sessions (
            token_hash TEXT PRIMARY KEY
                CHECK (length(token_hash) = 64),

            user_id TEXT NOT NULL
                REFERENCES account_credentials(user_id),

            auth_version INTEGER NOT NULL
                CHECK (auth_version >= 1),

            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,

            revoked_at TEXT,

            CHECK (expires_at > created_at)
        )
    """)

    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_account_sessions_user
        ON account_sessions(user_id)
    """)
