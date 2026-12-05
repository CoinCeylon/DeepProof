"""Durable corroboration submission identity migration."""

from app.migrations import Migration, apply_migrations
from app.corroboration_idempotency import initialize_idempotency_table


def install_idempotency_storage(connection):
    initialize_idempotency_table(connection=connection)

    connection.execute("""
        CREATE TRIGGER IF NOT EXISTS
        corroboration_submission_identity_no_update
        BEFORE UPDATE ON corroboration_submission_identities
        BEGIN
            SELECT RAISE(ABORT, 'Immutable submission identity');
        END
    """)

    connection.execute("""
        CREATE TRIGGER IF NOT EXISTS
        corroboration_submission_identity_no_delete
        BEFORE DELETE ON corroboration_submission_identities
        BEGIN
            SELECT RAISE(ABORT, 'Immutable submission identity');
        END
    """)

    connection.execute("""
        CREATE TRIGGER IF NOT EXISTS
        corroboration_submission_identity_no_replace
        BEFORE INSERT ON corroboration_submission_identities
        WHEN EXISTS (
            SELECT 1
            FROM corroboration_submission_identities AS existing
            WHERE existing.submission_id = NEW.submission_id
               OR (
                   existing.authenticated_user_id =
                       NEW.authenticated_user_id
                   AND existing.authenticated_device_id =
                       NEW.authenticated_device_id
                   AND existing.request_id = NEW.request_id
                   AND existing.idempotency_key = NEW.idempotency_key
               )
        )
        BEGIN
            SELECT RAISE(ABORT, 'Submission identity already exists');
        END
    """)


IDEMPOTENCY_MIGRATIONS = (
    Migration(
        migration_id="p4.0002.corroboration_submission_identity",
        description="Preserve original corroboration submission identities",
        apply=install_idempotency_storage,
    ),
)


def apply_corroboration_idempotency_migrations(connection):
    apply_migrations(
        connection=connection,
        migrations=IDEMPOTENCY_MIGRATIONS,
    )
