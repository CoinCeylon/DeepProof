"""Person 1 authoritative foundation migrations."""

from app.migrations import Migration, MigrationError

from app.identity_protection import (
    IDENTITY_IMMUTABILITY_MIGRATION_ID,
    install_identity_protection,
    verify_identity_protection,
)


HISTORY_TABLES = (
    "device_trust_history",
    "circle_device_trust_history",
    "membership_history",
)

HISTORY_IMMUTABILITY_MIGRATION_ID = (
    "p1.0001.history_immutability"
)


def install_history_protection(connection):
    """Protect existing authoritative history records.

    Ordinary inserts remain permitted.

    The migration does not rewrite existing records,
    regenerate event identifiers or modify timestamps.
    """

    if not connection.in_transaction:
        raise MigrationError(
            "Active migration transaction required."
        )

    for table in HISTORY_TABLES:
        columns = {
            row[1]
            for row in connection.execute(
                f"PRAGMA table_info({table})"
            )
        }

        required = {
            "event_id",
            "effective_at",
        }

        if table == "membership_history":
            required.add("member_id")

        if not required.issubset(columns):
            raise MigrationError(
                "Required history schema unavailable: "
                + table
            )

        # Refuse direct modifications and deletions.

        for operation in ("UPDATE", "DELETE"):
            trigger_name = (
                f"{table}_immutable_{operation.lower()}"
            )

            connection.execute(
                f"""
                CREATE TRIGGER {trigger_name}
                BEFORE {operation} ON {table}
                FOR EACH ROW
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Authoritative history is immutable'
                    );
                END
                """
            )

        # Protect existing event identifiers against
        # INSERT OR REPLACE and equivalent operations.

        connection.execute(
            f"""
            CREATE TRIGGER {table}_immutable_event_id
            BEFORE INSERT ON {table}
            FOR EACH ROW
            WHEN EXISTS (
                SELECT 1
                FROM {table}
                WHERE event_id = NEW.event_id
            )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Historical event identifier already exists'
                );
            END
            """
        )

    # Membership history also has a unique constraint
    # on member_id and effective_at.

    connection.execute(
        """
        CREATE TRIGGER membership_history_immutable_time
        BEFORE INSERT ON membership_history
        FOR EACH ROW
        WHEN EXISTS (
            SELECT 1
            FROM membership_history
            WHERE member_id = NEW.member_id
              AND effective_at = NEW.effective_at
        )
        BEGIN
            SELECT RAISE(
                ABORT,
                'Membership history timestamp already exists'
            );
        END
        """
    )


ONBOARDING_COMPLETION_MIGRATION_ID = "p1.0003.identity_immutability"


def install_onboarding_completion(connection):
    """Install completion storage in the caller-owned migration."""
    if not connection.in_transaction:
        raise RuntimeError("Active migration transaction required.")

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS account_onboarding_completion (
            user_id TEXT NOT NULL REFERENCES users(id),
            circle_id TEXT NOT NULL REFERENCES circles(id),
            member_id TEXT NOT NULL REFERENCES circle_members(member_id),
            completed_at TEXT NOT NULL,
            PRIMARY KEY (user_id, circle_id, member_id)
        )
        """
    )


FOUNDATION_MIGRATIONS = (
    Migration(
        migration_id=HISTORY_IMMUTABILITY_MIGRATION_ID,
        description="Protect authoritative foundation history",
        apply=install_history_protection,
    ),
    Migration(
        migration_id=IDENTITY_IMMUTABILITY_MIGRATION_ID,
        description="Protect authoritative identity bindings",
        apply=install_identity_protection,
        dependencies=(
            HISTORY_IMMUTABILITY_MIGRATION_ID,
        ),
    ),
    Migration(
        migration_id=ONBOARDING_COMPLETION_MIGRATION_ID,
        description="Persist authoritative onboarding acknowledgement",
        apply=install_onboarding_completion,
        dependencies=(
            IDENTITY_IMMUTABILITY_MIGRATION_ID,
        ),
    ),
)


def expected_history_triggers():
    names = set()

    for table in HISTORY_TABLES:
        names.update({
            f"{table}_immutable_update",
            f"{table}_immutable_delete",
            f"{table}_immutable_event_id",
        })

    names.add(
        "membership_history_immutable_time"
    )

    return frozenset(names)


def verify_history_protection(connection):
    """Refuse startup if required history protections are missing."""

    installed = {
        row[0]
        for row in connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'trigger'
            """
        )
    }

    missing = expected_history_triggers() - installed

    if missing:
        raise MigrationError(
            "Required history protection is missing: "
            + ", ".join(sorted(missing))
        )


def apply_foundation_migrations(connection):
    """Apply and verify authoritative foundation migrations."""

    from app.migrations import apply_migrations

    applied = apply_migrations(
        connection=connection,
        migrations=FOUNDATION_MIGRATIONS,
    )

    verify_history_protection(connection)
    verify_identity_protection(connection)

    return applied
