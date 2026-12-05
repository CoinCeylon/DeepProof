"""Isolated tests for foundation history protection."""

import sqlite3

import pytest

from app.foundation_migrations import (
    FOUNDATION_MIGRATIONS,
    HISTORY_TABLES,
    HISTORY_IMMUTABILITY_MIGRATION_ID,
)

from app.migrations import (
    MigrationError,
    apply_migrations,
)


INITIAL_TIME = "2026-12-03T10:00:00Z"
NEXT_TIME = "2026-12-03T10:00:00.500000Z"


@pytest.fixture
def history_db():
    conn = sqlite3.connect(":memory:")

    conn.execute("PRAGMA foreign_keys = ON")

    # Synthetic schemas containing the history constraints
    # relevant to this isolated migration test.

    for table in HISTORY_TABLES:
        conn.execute(
            f"""
            CREATE TABLE {table} (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                member_id TEXT NOT NULL,
                effective_at TEXT NOT NULL,
                recorded_status TEXT NOT NULL,
                UNIQUE(member_id, effective_at)
            )
            """
            if table == "membership_history"
            else
            f"""
            CREATE TABLE {table} (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                member_id TEXT NOT NULL,
                effective_at TEXT NOT NULL,
                recorded_status TEXT NOT NULL
            )
            """
        )

        conn.execute(
            f"""
            INSERT INTO {table} (
                member_id,
                effective_at,
                recorded_status
            )
            VALUES (?, ?, ?)
            """,
            (
                "synthetic_member",
                INITIAL_TIME,
                "ACTIVE",
            ),
        )

    conn.commit()
    conn.execute("BEGIN IMMEDIATE")

    try:
        yield conn

    finally:
        if conn.in_transaction:
            conn.rollback()

        conn.close()


def _apply_history_migration(conn):
    return apply_migrations(
        connection=conn,
        migrations=tuple(
            migration
            for migration in FOUNDATION_MIGRATIONS
            if migration.migration_id
            == HISTORY_IMMUTABILITY_MIGRATION_ID
        ),
    )


def _records(conn, table):
    return conn.execute(
        f"""
        SELECT *
        FROM {table}
        ORDER BY event_id
        """
    ).fetchall()


def test_history_migration_preserves_records(history_db):
    originals = {
        table: _records(history_db, table)
        for table in HISTORY_TABLES
    }

    assert _apply_history_migration(
        history_db
    ) == (
        HISTORY_IMMUTABILITY_MIGRATION_ID,
    )

    for table in HISTORY_TABLES:
        assert _records(
            history_db,
            table,
        ) == originals[table]

    assert history_db.in_transaction


def test_history_migration_creates_ten_triggers(history_db):
    _apply_history_migration(history_db)

    triggers = history_db.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'trigger'
        """
    ).fetchall()

    assert len(triggers) == 10


@pytest.mark.parametrize("table", HISTORY_TABLES)
def test_history_migration_refuses_update(
    history_db,
    table,
):
    _apply_history_migration(history_db)

    original = _records(history_db, table)

    with pytest.raises(sqlite3.IntegrityError):
        history_db.execute(
            f"""
            UPDATE {table}
            SET recorded_status = 'CHANGED'
            WHERE event_id = 1
            """
        )

    assert _records(
        history_db,
        table,
    ) == original


@pytest.mark.parametrize("table", HISTORY_TABLES)
def test_history_migration_refuses_delete(
    history_db,
    table,
):
    _apply_history_migration(history_db)

    original = _records(history_db, table)

    with pytest.raises(sqlite3.IntegrityError):
        history_db.execute(
            f"DELETE FROM {table} WHERE event_id = 1"
        )

    assert _records(
        history_db,
        table,
    ) == original


@pytest.mark.parametrize("table", HISTORY_TABLES)
def test_history_migration_refuses_replace(
    history_db,
    table,
):
    _apply_history_migration(history_db)

    original = _records(history_db, table)

    with pytest.raises(sqlite3.IntegrityError):
        history_db.execute(
            f"""
            INSERT OR REPLACE INTO {table} (
                event_id,
                member_id,
                effective_at,
                recorded_status
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                1,
                "synthetic_member",
                NEXT_TIME,
                "CHANGED",
            ),
        )

    assert _records(
        history_db,
        table,
    ) == original


@pytest.mark.parametrize("table", HISTORY_TABLES)
def test_history_migration_allows_append(
    history_db,
    table,
):
    _apply_history_migration(history_db)

    original = _records(history_db, table)

    history_db.execute(
        f"""
        INSERT INTO {table} (
            member_id,
            effective_at,
            recorded_status
        )
        VALUES (?, ?, ?)
        """,
        (
            "synthetic_member",
            NEXT_TIME,
            "CHANGED",
        ),
    )

    records = _records(
        history_db,
        table,
    )

    assert len(records) == 2

    assert records[0] == original[0]

    assert records[1][0] > records[0][0]

    assert records[1][2] == NEXT_TIME


def test_history_migration_membership_unique_replace(
    history_db,
):
    _apply_history_migration(history_db)

    original = _records(
        history_db,
        "membership_history",
    )

    with pytest.raises(sqlite3.IntegrityError):
        history_db.execute(
            """
            INSERT OR REPLACE INTO membership_history (
                member_id,
                effective_at,
                recorded_status
            )
            VALUES (?, ?, ?)
            """,
            (
                "synthetic_member",
                INITIAL_TIME,
                "CHANGED",
            ),
        )

    assert _records(
        history_db,
        "membership_history",
    ) == original


@pytest.mark.parametrize("table", HISTORY_TABLES)
def test_history_migration_refuses_upsert(
    history_db,
    table,
):
    _apply_history_migration(history_db)

    original = _records(history_db, table)

    with pytest.raises(sqlite3.IntegrityError):
        history_db.execute(
            f"""
            INSERT INTO {table} (
                event_id,
                member_id,
                effective_at,
                recorded_status
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT(event_id)
            DO UPDATE SET
                recorded_status = excluded.recorded_status
            """,
            (
                1,
                "synthetic_member",
                NEXT_TIME,
                "CHANGED",
            ),
        )

    assert _records(
        history_db,
        table,
    ) == original


def test_history_migration_idempotent(history_db):
    _apply_history_migration(history_db)

    original = history_db.execute(
        "SELECT * FROM schema_migrations"
    ).fetchall()

    assert _apply_history_migration(
        history_db
    ) == ()

    assert history_db.execute(
        "SELECT * FROM schema_migrations"
    ).fetchall() == original


def test_history_migration_rollback(history_db):
    _apply_history_migration(history_db)

    history_db.rollback()

    triggers = history_db.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'trigger'
        """
    ).fetchall()

    assert triggers == []

    registry = history_db.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE name = 'schema_migrations'
        """
    ).fetchall()

    assert registry == []

    for table in HISTORY_TABLES:
        assert len(
            _records(history_db, table)
        ) == 1


def test_history_migration_missing_schema(history_db):
    history_db.execute(
        "DROP TABLE membership_history"
    )

    with pytest.raises(MigrationError):
        _apply_history_migration(history_db)

    assert history_db.in_transaction

    history_db.rollback()

    assert len(
        _records(history_db, "membership_history")
    ) == 1

    assert history_db.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'trigger'
        """
    ).fetchall() == []


def test_history_migration_persists_after_commit(history_db):
    _apply_history_migration(history_db)

    history_db.commit()
    history_db.execute("BEGIN IMMEDIATE")

    assert _apply_history_migration(
        history_db
    ) == ()

    with pytest.raises(sqlite3.IntegrityError):
        history_db.execute(
            "DELETE FROM device_trust_history"
        )

    assert len(
        _records(history_db, "device_trust_history")
    ) == 1


# --------------------------------------------------
# Actual foundation database migration integration
# --------------------------------------------------

from contextlib import closing

from app import database

from app.foundation_migrations import (
    expected_history_triggers,
    verify_history_protection,
)


@pytest.fixture
def actual_foundation_db(tmp_path, monkeypatch):
    path = tmp_path / "foundation-migration.db"

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        path,
    )

    return path


def test_foundation_startup_installs_migration(
    actual_foundation_db,
):
    database.initialize_database()

    with closing(database.get_connection()) as conn:
        records = conn.execute(
            """
            SELECT migration_id
            FROM schema_migrations
            """
        ).fetchall()

        assert HISTORY_IMMUTABILITY_MIGRATION_ID in {
            row[0] for row in records
        }

        verify_history_protection(conn)

        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def test_foundation_startup_repeat_initialization(
    actual_foundation_db,
):
    database.initialize_database()

    with closing(database.get_connection()) as conn:
        original = [
            tuple(row)
            for row in conn.execute(
                "SELECT * FROM schema_migrations"
            )
        ]

    database.initialize_database()

    with closing(database.get_connection()) as conn:
        current = [
            tuple(row)
            for row in conn.execute(
                "SELECT * FROM schema_migrations"
            )
        ]

        assert current == original

        verify_history_protection(conn)


def test_foundation_startup_refuses_missing_protection(
    actual_foundation_db,
):
    database.initialize_database()

    # Simulate incomplete protection only inside this
    # temporary, isolated test database.

    trigger = sorted(
        expected_history_triggers()
    )[0]

    with database.transaction() as conn:
        conn.execute(
            f"DROP TRIGGER {trigger}"
        )

    with pytest.raises(MigrationError):
        database.initialize_database()


def test_foundation_startup_preserves_existing_data(
    actual_foundation_db,
):
    # Construct a minimal database representing an
    # earlier foundation schema before migration.

    with closing(
        sqlite3.connect(actual_foundation_db)
    ) as conn:

        conn.execute(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                role TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

        conn.execute(
            """
            INSERT INTO users (
                id, name, role, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                "synthetic_existing_user",
                "Existing Synthetic User",
                "member",
                INITIAL_TIME,
            ),
        )

        conn.commit()

    database.initialize_database()

    with closing(database.get_connection()) as conn:
        user = conn.execute(
            """
            SELECT id, name, role, created_at
            FROM users
            WHERE id = ?
            """,
            ("synthetic_existing_user",),
        ).fetchone()

        assert tuple(user) == (
            "synthetic_existing_user",
            "Existing Synthetic User",
            "member",
            INITIAL_TIME,
        )

        verify_history_protection(conn)


def test_foundation_startup_failure_rolls_back(
    actual_foundation_db,
    monkeypatch,
):
    from app import foundation_migrations

    def failing_migration(connection):
        connection.execute(
            """
            CREATE TABLE synthetic_failed_migration (
                id INTEGER
            )
            """
        )

        raise MigrationError(
            "Synthetic startup failure"
        )

    monkeypatch.setattr(
        foundation_migrations,
        "apply_foundation_migrations",
        failing_migration,
    )

    with pytest.raises(MigrationError):
        database.initialize_database()

    with closing(database.get_connection()) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                """
            )
        }

        assert "users" not in tables
        assert "devices" not in tables
        assert "schema_migrations" not in tables

        assert (
            "synthetic_failed_migration"
            not in tables
        )


# --------------------------------------------------
# Actual identity migration integration
# --------------------------------------------------

from app.identity_protection import (
    IDENTITY_IMMUTABILITY_MIGRATION_ID,
    expected_identity_triggers,
    verify_identity_protection,
)


def test_identity_startup_installs_migration(
    actual_foundation_db,
):
    database.initialize_database()

    with closing(database.get_connection()) as conn:
        records = {
            row[0]
            for row in conn.execute(
                "SELECT migration_id FROM schema_migrations"
            )
        }

        assert HISTORY_IMMUTABILITY_MIGRATION_ID in records

        assert IDENTITY_IMMUTABILITY_MIGRATION_ID in records

        verify_history_protection(conn)
        verify_identity_protection(conn)

        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def test_identity_startup_repeat_preserves_migrations(
    actual_foundation_db,
):
    database.initialize_database()

    with closing(database.get_connection()) as conn:
        original = [
            tuple(row)
            for row in conn.execute(
                """
                SELECT *
                FROM schema_migrations
                ORDER BY migration_id
                """
            )
        ]

    database.initialize_database()

    with closing(database.get_connection()) as conn:
        current = [
            tuple(row)
            for row in conn.execute(
                """
                SELECT *
                FROM schema_migrations
                ORDER BY migration_id
                """
            )
        ]

        assert current == original

        verify_identity_protection(conn)


def test_identity_startup_missing_trigger_refused(
    actual_foundation_db,
):
    database.initialize_database()

    trigger = sorted(
        expected_identity_triggers()
    )[0]

    with database.transaction() as conn:
        conn.execute(
            f"DROP TRIGGER {trigger}"
        )

    with pytest.raises(MigrationError):
        database.initialize_database()


def test_identity_startup_seed_remains_idempotent(
    actual_foundation_db,
):
    from app import device_registry

    database.initialize_database()

    device_registry.provision_demo_devices()

    with closing(database.get_connection()) as conn:
        original = [
            tuple(row)
            for row in conn.execute(
                "SELECT * FROM devices ORDER BY id"
            )
        ]

    device_registry.provision_demo_devices()

    with closing(database.get_connection()) as conn:
        current = [
            tuple(row)
            for row in conn.execute(
                "SELECT * FROM devices ORDER BY id"
            )
        ]

        assert len(original) == 5
        assert current == original

        verify_identity_protection(conn)
