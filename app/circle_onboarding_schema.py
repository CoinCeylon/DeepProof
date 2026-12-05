"""Persistent invitation and membership application registry."""


def initialize_circle_onboarding_tables(connection):
    """Initialize onboarding tables inside the caller transaction."""

    if not connection.in_transaction:
        raise ValueError(
            "Active caller transaction required."
        )

    statements = (
        """
        CREATE TABLE IF NOT EXISTS circle_invitations (
            invitation_id TEXT PRIMARY KEY,

            circle_id TEXT NOT NULL
                REFERENCES circles(id),

            created_by_member_id TEXT NOT NULL
                REFERENCES circle_members(member_id),

            code_hash TEXT NOT NULL UNIQUE
                CHECK(length(code_hash) = 64),

            created_at TEXT NOT NULL,

            expires_at TEXT NOT NULL,

            consumed_at TEXT,

            consumed_by_user_id TEXT
                REFERENCES users(id),

            revoked_at TEXT,

            CHECK(expires_at > created_at),

            CHECK(
                (consumed_at IS NULL
                    AND consumed_by_user_id IS NULL)
                OR
                (consumed_at IS NOT NULL
                    AND consumed_by_user_id IS NOT NULL)
            ),

            CHECK(
                consumed_at IS NULL
                OR (
                    consumed_at >= created_at
                    AND consumed_at < expires_at
                )
            ),

            CHECK(
                revoked_at IS NULL
                OR revoked_at >= created_at
            ),

            CHECK(
                consumed_at IS NULL
                OR revoked_at IS NULL
            )
        )
        """,

        """
        CREATE TABLE IF NOT EXISTS membership_applications (
            application_id TEXT PRIMARY KEY,

            invitation_id TEXT NOT NULL UNIQUE
                REFERENCES circle_invitations(invitation_id),

            circle_id TEXT NOT NULL
                REFERENCES circles(id),

            user_id TEXT NOT NULL
                REFERENCES users(id),

            device_id TEXT NOT NULL
                REFERENCES account_devices(device_id),

            status TEXT NOT NULL
                CHECK(status IN (
                    'PENDING_APPROVAL',
                    'APPROVED',
                    'REJECTED'
                )),

            submitted_at TEXT NOT NULL,

            updated_at TEXT NOT NULL,

            decided_at TEXT,

            decided_by_member_id TEXT
                REFERENCES circle_members(member_id),

            approved_member_id TEXT
                REFERENCES circle_members(member_id),

            CHECK(updated_at >= submitted_at),

            CHECK(
                decided_at IS NULL
                OR decided_at >= submitted_at
            ),

            CHECK(
                (
                    status = 'PENDING_APPROVAL'
                    AND decided_at IS NULL
                    AND decided_by_member_id IS NULL
                    AND approved_member_id IS NULL
                )
                OR
                (
                    status = 'APPROVED'
                    AND decided_at IS NOT NULL
                    AND decided_by_member_id IS NOT NULL
                    AND approved_member_id IS NOT NULL
                )
                OR
                (
                    status = 'REJECTED'
                    AND decided_at IS NOT NULL
                    AND decided_by_member_id IS NOT NULL
                    AND approved_member_id IS NULL
                )
            )
        )
        """,

        """
        CREATE INDEX IF NOT EXISTS
            idx_circle_invitations_circle
        ON circle_invitations (
            circle_id,
            created_at
        )
        """,

        """
        CREATE INDEX IF NOT EXISTS
            idx_membership_applications_circle
        ON membership_applications (
            circle_id,
            status,
            submitted_at
        )
        """,

        """
        CREATE INDEX IF NOT EXISTS
            idx_membership_applications_user
        ON membership_applications (
            user_id,
            submitted_at
        )
        """,

        """
        CREATE UNIQUE INDEX IF NOT EXISTS
            idx_one_pending_membership_application
        ON membership_applications(user_id)
        WHERE status = 'PENDING_APPROVAL'
        """,
    )

    for statement in statements:
        connection.execute(statement)
