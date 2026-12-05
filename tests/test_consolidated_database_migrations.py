import sqlite3

import pytest

from app import database
from app import integrated_database


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    path = tmp_path / "migration.db"
    monkeypatch.setattr(database, "DATABASE_PATH", path)
    return path


def snapshot(path):
    with sqlite3.connect(path) as connection:
        # Compare all dump statements, including duplicates,
        # independently of SQLite schema enumeration order.
        return tuple(sorted(connection.iterdump()))


def table_names(path):
    with sqlite3.connect(path) as connection:
        return {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }


def test_consolidated_fresh_initialization(isolated_database):
    integrated_database.initialize_integrated_database()

    tables = table_names(isolated_database)

    assert {
        "users",
        "devices",
        "requests",
        "challenges",
        "decisions",
        "corroborations",
        "finalisations",
        "policy_decisions",
        "stored_proofs",
        "schema_migrations",
    }.issubset(tables)

    with sqlite3.connect(isolated_database) as connection:
        assert connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        migrations = {
            row[0]
            for row in connection.execute(
                "SELECT migration_id FROM schema_migrations"
            )
        }

    assert {
        "p1.0001.history_immutability",
        "p1.0002.identity_immutability",
        "p3.0001.decision_historical_trust",
        "p3.0002.accepted_decision_protection",
        "p3.0003.accepted_decision_collision_protection",
        "p4.0001.corroboration_historical_references",
        "p4.0002.corroboration_submission_identity",
    }.issubset(migrations)


def test_consolidated_repeat_initialization(isolated_database):
    integrated_database.initialize_integrated_database()

    before = snapshot(isolated_database)

    integrated_database.initialize_integrated_database()

    assert snapshot(isolated_database) == before


def test_consolidated_fresh_failure_rolls_back(
    isolated_database, monkeypatch
):
    original = integrated_database.initialize_integrated_tables

    def fail(connection):
        original(connection)

        assert connection.in_transaction

        assert connection.execute(
            "SELECT COUNT(*) FROM schema_migrations"
        ).fetchone()[0] >= 7

        raise RuntimeError("Injected migration failure")

    monkeypatch.setattr(
        integrated_database,
        "initialize_integrated_tables",
        fail,
    )

    with pytest.raises(
        RuntimeError, match="Injected migration failure"
    ):
        integrated_database.initialize_integrated_database()

    assert table_names(isolated_database) == set()


def test_existing_foundation_upgrade_rolls_back(
    isolated_database, monkeypatch
):
    database.initialize_database()

    with database.transaction() as connection:
        connection.execute(
            "INSERT INTO users (id, name, role, created_at) "
            "VALUES (?, ?, ?, ?)",
            (
                "migration-test-user",
                "Migration Test",
                "member",
                "2026-01-01T00:00:00Z",
            ),
        )

    before = snapshot(isolated_database)

    original = integrated_database.initialize_integrated_tables

    def fail(connection):
        original(connection)
        raise RuntimeError("Injected migration failure")

    monkeypatch.setattr(
        integrated_database,
        "initialize_integrated_tables",
        fail,
    )

    with pytest.raises(
        RuntimeError, match="Injected migration failure"
    ):
        integrated_database.initialize_integrated_database()

    assert snapshot(isolated_database) == before


def test_existing_foundation_upgrade_preserves_user(
    isolated_database,
):
    database.initialize_database()

    expected = (
        "migration-test-user",
        "Migration Test",
        "member",
        "2026-01-01T00:00:00Z",
    )

    with database.transaction() as connection:
        connection.execute(
            "INSERT INTO users (id, name, role, created_at) "
            "VALUES (?, ?, ?, ?)",
            expected,
        )

        old_migrations = [
            tuple(row)
            for row in connection.execute(
                "SELECT * FROM schema_migrations "
                "ORDER BY migration_id"
            )
        ]

    integrated_database.initialize_integrated_database()

    with database.get_connection() as connection:
        actual = connection.execute(
            "SELECT id, name, role, created_at FROM users "
            "WHERE id = ?",
            (expected[0],),
        ).fetchone()

        assert tuple(actual) == expected

        new_migrations = {
            tuple(row)
            for row in connection.execute(
                "SELECT * FROM schema_migrations"
            )
        }

        assert set(old_migrations).issubset(new_migrations)


def test_foundation_requires_caller_transaction(
    isolated_database,
):
    connection = database.get_connection()

    try:
        with pytest.raises(
            RuntimeError, match="Active migration transaction"
        ):
            database.initialize_foundation_tables(connection)
    finally:
        connection.close()


def test_foundation_requires_foreign_keys(
    isolated_database,
):
    connection = sqlite3.connect(isolated_database)

    try:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("BEGIN IMMEDIATE")

        with pytest.raises(
            RuntimeError, match="Foreign keys must be enabled"
        ):
            database.initialize_foundation_tables(connection)

        assert connection.in_transaction

        connection.rollback()
    finally:
        connection.close()


def test_request_callback_shares_transaction(
    isolated_database, monkeypatch
):
    original = integrated_database.initialize_request_schema

    calls = []

    def observe(*, connection):
        assert connection.in_transaction

        assert connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0] == 1

        assert connection.execute(
            "SELECT COUNT(*) FROM schema_migrations"
        ).fetchone()[0] >= 2

        calls.append(connection)

        return original(connection=connection)

    monkeypatch.setattr(
        integrated_database,
        "initialize_request_schema",
        observe,
    )

    integrated_database.initialize_integrated_database()

    assert len(calls) == 1
