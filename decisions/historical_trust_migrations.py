"""Person 3 historical decision trust migration."""

from app.migrations import Migration, apply_migrations

MIGRATION_ID = "p3.0001.decision_historical_trust"


def install_historical_trust_storage(connection):
    connection.execute("""
        CREATE TABLE decision_historical_trust (
            request_id TEXT PRIMARY KEY,
            signing_reference TEXT NOT NULL,
            acceptance_reference TEXT NOT NULL,
            FOREIGN KEY (request_id)
                REFERENCES decisions(request_id)
        )
    """)

    for operation in ("UPDATE", "DELETE"):
        connection.execute(f"""
            CREATE TRIGGER
                decision_historical_trust_immutable_{operation.lower()}
            BEFORE {operation} ON decision_historical_trust
            FOR EACH ROW
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Accepted historical trust is immutable'
                );
            END
        """)

    connection.execute("""
        CREATE TRIGGER decision_historical_trust_no_replace
        BEFORE INSERT ON decision_historical_trust
        FOR EACH ROW
        WHEN EXISTS (
            SELECT 1
            FROM decision_historical_trust
            WHERE request_id = NEW.request_id
        )
        BEGIN
            SELECT RAISE(
                ABORT,
                'Historical trust already recorded'
            );
        END
    """)


EVIDENCE_PROTECTION_MIGRATION_ID = (
    "p3.0002.accepted_decision_protection"
)


def install_accepted_decision_protection(connection):

    for operation in ("UPDATE", "DELETE"):
        connection.execute(f"""
            CREATE TRIGGER
                accepted_decision_immutable_{operation.lower()}
            BEFORE {operation} ON decisions
            FOR EACH ROW
            WHEN EXISTS (
                SELECT 1
                FROM decision_historical_trust
                WHERE request_id = OLD.request_id
            )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Accepted decision evidence is immutable'
                );
            END
        """)

    connection.execute("""
        CREATE TRIGGER accepted_decision_no_replace
        BEFORE INSERT ON decisions
        FOR EACH ROW
        WHEN EXISTS (
            SELECT 1
            FROM decisions AS existing
            JOIN decision_historical_trust AS historical
                ON historical.request_id = existing.request_id
            WHERE existing.request_id = NEW.request_id
               OR existing.challenge_id = NEW.challenge_id
        )
        BEGIN
            SELECT RAISE(
                ABORT,
                'Accepted decision evidence already exists'
            );
        END
    """)



COLLISION_PROTECTION_MIGRATION_ID = (
    "p3.0003.accepted_decision_collision_protection"
)


def install_accepted_decision_collision_protection(connection):
    connection.execute("""
        CREATE TRIGGER accepted_decision_no_update_collision
        BEFORE UPDATE ON decisions
        FOR EACH ROW
        WHEN EXISTS (
            SELECT 1
            FROM decisions AS existing
            JOIN decision_historical_trust AS historical
                ON historical.request_id = existing.request_id
            WHERE existing.request_id != OLD.request_id
              AND (
                  existing.request_id = NEW.request_id
                  OR existing.challenge_id = NEW.challenge_id
              )
        )
        BEGIN
            SELECT RAISE(
                ABORT,
                'Accepted decision evidence collision'
            );
        END
    """)


DECISION_MIGRATIONS = (
    Migration(
        migration_id=MIGRATION_ID,
        description="Persist accepted direct decision historical trust",
        apply=install_historical_trust_storage,
    ),
    Migration(
        migration_id=EVIDENCE_PROTECTION_MIGRATION_ID,
        description="Protect accepted direct decision evidence",
        apply=install_accepted_decision_protection,
        dependencies=(MIGRATION_ID,),
    ),
    Migration(
        migration_id=COLLISION_PROTECTION_MIGRATION_ID,
        description="Prevent replacement of protected decisions through update collisions",
        apply=install_accepted_decision_collision_protection,
        dependencies=(EVIDENCE_PROTECTION_MIGRATION_ID,),
    ),
)


def apply_decision_migrations(connection):
    return apply_migrations(
        connection=connection,
        migrations=DECISION_MIGRATIONS,
    )
