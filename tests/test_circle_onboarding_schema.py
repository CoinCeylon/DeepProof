"""Regression tests for circle onboarding persistence."""

import sqlite3
from contextlib import closing

import pytest

from app import database

from app.circle_onboarding_schema import (
    initialize_circle_onboarding_tables,
)


@pytest.fixture
def circle_db(tmp_path, monkeypatch):
    path = tmp_path / "circle-onboarding-test.db"

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        path,
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    database.initialize_database()

    return path


def test_circle_onboarding_tables_created(circle_db):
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

    assert "circle_invitations" in tables
    assert "membership_applications" in tables

    assert "circles" in tables
    assert "circle_members" in tables
    assert "membership_history" in tables
    assert "account_devices" in tables
    assert "account_sessions" in tables
    assert "circle_device_trust" in tables


def test_circle_schema_initialization_is_repeatable(circle_db):
    database.initialize_database()
    database.initialize_database()

    with closing(database.get_connection()) as conn:
        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def test_circle_schema_requires_transaction(circle_db):
    with closing(database.get_connection()) as conn:
        assert not conn.in_transaction

        with pytest.raises(
            ValueError,
            match="Active caller transaction",
        ):
            initialize_circle_onboarding_tables(conn)


def test_invitation_schema_does_not_store_plaintext_code(
    circle_db,
):
    with closing(database.get_connection()) as conn:
        columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(circle_invitations)"
            )
        }

    assert "code_hash" in columns

    assert "code" not in columns
    assert "invitation_code" not in columns
    assert "raw_code" not in columns
    assert "plaintext_code" not in columns


def test_pending_application_unique_index_exists(circle_db):
    with closing(database.get_connection()) as conn:
        index = conn.execute(
            """
            SELECT sql
            FROM sqlite_master
            WHERE type = 'index'
              AND name =
                'idx_one_pending_membership_application'
            """
        ).fetchone()

    assert index is not None

    assert "CREATE UNIQUE INDEX" in index[0]
    assert "WHERE status = 'PENDING_APPROVAL'" in index[0]


def test_invitation_foreign_keys_present(circle_db):
    with closing(database.get_connection()) as conn:
        references = {
            row["table"]
            for row in conn.execute(
                "PRAGMA foreign_key_list(circle_invitations)"
            )
        }

    assert references == {
        "circles",
        "circle_members",
        "users",
    }


def test_application_foreign_keys_present(circle_db):
    with closing(database.get_connection()) as conn:
        references = {
            row["table"]
            for row in conn.execute(
                """
                PRAGMA foreign_key_list(
                    membership_applications
                )
                """
            )
        }

    assert references == {
        "circle_invitations",
        "circles",
        "users",
        "account_devices",
        "circle_members",
    }


def test_circle_onboarding_schema_rolls_back():
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.execute("BEGIN")

        initialize_circle_onboarding_tables(conn)

        conn.rollback()

        tables = conn.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name IN (
                  'circle_invitations',
                  'membership_applications'
              )
            """
        ).fetchall()

        assert tables == []
