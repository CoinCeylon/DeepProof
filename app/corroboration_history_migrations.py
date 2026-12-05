
"""Immutable historical references for accepted corroboration evidence."""

from app.migrations import Migration, apply_migrations

MIGRATION_ID = "p4.0001.corroboration_historical_references"


def install_historical_corroboration_storage(connection):
    connection.execute("""
        CREATE TABLE corroboration_historical_references (
            policy_decision_id TEXT PRIMARY KEY NOT NULL,
            signing_reference TEXT NOT NULL,
            acceptance_reference TEXT NOT NULL,
            credential_reference TEXT NOT NULL,
            FOREIGN KEY (policy_decision_id)
                REFERENCES corroborations(policy_decision_id)
                ON UPDATE RESTRICT
                ON DELETE RESTRICT
        )
    """)

    for operation in ("UPDATE", "DELETE"):
        connection.execute(f"""
            CREATE TRIGGER
                corroboration_history_immutable_{operation.lower()}
            BEFORE {operation}
            ON corroboration_historical_references
            FOR EACH ROW
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Accepted corroboration history is immutable'
                );
            END
        """)

    connection.execute("""
        CREATE TRIGGER corroboration_history_no_replace
        BEFORE INSERT ON corroboration_historical_references
        FOR EACH ROW
        WHEN EXISTS (
            SELECT 1
            FROM corroboration_historical_references
            WHERE policy_decision_id = NEW.policy_decision_id
        )
        BEGIN
            SELECT RAISE(
                ABORT,
                'Corroboration history already recorded'
            );
        END
    """)

    for operation in ("UPDATE", "DELETE"):
        connection.execute(f"""
            CREATE TRIGGER
                accepted_corroboration_protected_{operation.lower()}
            BEFORE {operation} ON corroborations
            FOR EACH ROW
            WHEN EXISTS (
                SELECT 1
                FROM corroboration_historical_references
                WHERE policy_decision_id = OLD.policy_decision_id
            )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Accepted corroboration evidence is immutable'
                );
            END
        """)

    for operation in ("INSERT", "UPDATE"):
        connection.execute(f"""
            CREATE TRIGGER
                accepted_corroboration_collision_{operation.lower()}
            BEFORE {operation} ON corroborations
            FOR EACH ROW
            WHEN EXISTS (
                SELECT 1
                FROM corroborations AS evidence
                JOIN corroboration_historical_references AS history
                  ON history.policy_decision_id =
                     evidence.policy_decision_id
                WHERE
                    evidence.policy_decision_id =
                        NEW.policy_decision_id
                    OR (
                        evidence.request_id = NEW.request_id
                        AND evidence.corroborator_member_id =
                            NEW.corroborator_member_id
                    )
            )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Protected corroboration collision'
                );
            END
        """)


CORROBORATION_MIGRATIONS = (
    Migration(
        migration_id=MIGRATION_ID,
        description="Persist immutable corroboration historical references",
        apply=install_historical_corroboration_storage,
    ),
)


def apply_corroboration_history_migrations(connection):
    return apply_migrations(
        connection=connection,
        migrations=CORROBORATION_MIGRATIONS,
    )
