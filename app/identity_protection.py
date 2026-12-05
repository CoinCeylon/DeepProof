"""Database protection for authoritative identity bindings."""

from app.migrations import MigrationError


IDENTITY_IMMUTABILITY_MIGRATION_ID = (
    "p1.0002.identity_immutability"
)


IMMUTABLE_FIELDS = {
    "devices": (
        "id",
        "owner_id",
        "created_at",
    ),
    "circle_members": (
        "member_id",
        "circle_id",
        "user_id",
        "joined_at",
    ),
    "circle_device_trust": (
        "circle_id",
        "device_id",
        "member_id",
    ),
    "account_devices": (
        "device_id",
        "registered_at",
    ),
}


IDENTITY_CONFLICTS = {
    "devices": (
        "id = NEW.id"
    ),
    "circle_members": (
        "member_id = NEW.member_id "
        "OR (circle_id = NEW.circle_id "
        "AND user_id = NEW.user_id)"
    ),
    "circle_device_trust": (
        "circle_id = NEW.circle_id "
        "AND device_id = NEW.device_id"
    ),
    "account_devices": (
        "device_id = NEW.device_id"
    ),
}


def expected_identity_triggers():
    names = {
        "account_device_public_key_immutable",
    }

    for table in IMMUTABLE_FIELDS:
        names.update({
            f"{table}_identity_immutable_update",
            f"{table}_identity_immutable_delete",
            f"{table}_identity_immutable_replace",
        })

    return frozenset(names)


def install_identity_protection(connection):
    """Install identity constraints without rewriting data."""

    if not connection.in_transaction:
        raise MigrationError(
            "Active migration transaction required."
        )

    for table, fields in IMMUTABLE_FIELDS.items():
        columns = {
            row[1]
            for row in connection.execute(
                f"PRAGMA table_info({table})"
            )
        }

        if not set(fields).issubset(columns):
            raise MigrationError(
                "Required identity schema unavailable: "
                + table
            )

        changed = " OR ".join(
            f"NEW.{field} IS NOT OLD.{field}"
            for field in fields
        )

        connection.execute(
            f"""
            CREATE TRIGGER
                {table}_identity_immutable_update
            BEFORE UPDATE ON {table}
            FOR EACH ROW
            WHEN {changed}
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Authoritative identity is immutable'
                );
            END
            """
        )

        connection.execute(
            f"""
            CREATE TRIGGER
                {table}_identity_immutable_delete
            BEFORE DELETE ON {table}
            FOR EACH ROW
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Authoritative identity cannot be deleted'
                );
            END
            """
        )

        # Seed callers must explicitly skip existing identities.
        # Existing identities cannot be replaced.

        connection.execute(
            f"""
            CREATE TRIGGER
                {table}_identity_immutable_replace
            BEFORE INSERT ON {table}
            FOR EACH ROW
            WHEN EXISTS (
                SELECT 1
                FROM {table}
                WHERE {IDENTITY_CONFLICTS[table]}
            )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Authoritative identity already exists'
                );
            END
            """
        )

    connection.execute(
        """
        CREATE TRIGGER
            account_device_public_key_immutable
        BEFORE UPDATE OF public_key ON devices
        FOR EACH ROW
        WHEN NEW.public_key IS NOT OLD.public_key
          AND OLD.public_key IS NOT NULL
          AND EXISTS (
              SELECT 1
              FROM account_devices
              WHERE device_id = OLD.id
          )
        BEGIN
            SELECT RAISE(
                ABORT,
                'Account device public key is immutable'
            );
        END
        """
    )


def verify_identity_protection(connection):
    """Refuse startup if required protection is missing."""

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

    missing = expected_identity_triggers() - installed

    if missing:
        raise MigrationError(
            "Required identity protection missing: "
            + ", ".join(sorted(missing))
        )
