import sqlite3

import pytest

from app import database

from decisions import decision_store

from decisions.decision_store import (
    open_connection,
    read_connection,
    write_connection,
)


@pytest.fixture
def shared_database(tmp_path, monkeypatch):

    path = tmp_path / "shared_test.db"

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        path,
    )

    monkeypatch.setattr(
        decision_store,
        "DATABASE_PATH",
        None,
    )

    database.initialize_database()

    return path


def test_default_shared_database(shared_database):

    conn = open_connection()

    try:

        tables = conn.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            """
        ).fetchall()

        names = {
            row[0]
            for row in tables
        }

        assert "users" in names
        assert "devices" in names
        assert "circle_members" in names

        assert conn.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0] == 1

    finally:

        conn.close()


def test_shared_transaction_reuse(shared_database):

    with database.transaction() as conn:

        with write_connection(
            connection=conn
        ) as reused:

            assert reused is conn
            assert reused.in_transaction is True

        assert conn.in_transaction is True


def test_shared_read_connection(shared_database):

    with database.transaction() as conn:

        with read_connection(
            connection=conn
        ) as reused:

            assert reused is conn

        assert conn.in_transaction is True


def test_shared_transaction_rollback(shared_database):

    with pytest.raises(
        RuntimeError,
        match="TEST_ROLLBACK",
    ):

        with database.transaction() as conn:

            with write_connection(
                connection=conn
            ) as reused:

                reused.execute(
                    """
                    CREATE TABLE rollback_test (
                        id INTEGER PRIMARY KEY
                    )
                    """
                )

                raise RuntimeError("TEST_ROLLBACK")

    conn = database.get_connection()

    try:

        result = conn.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE name = 'rollback_test'
            """
        ).fetchone()

        assert result is None

    finally:

        conn.close()


def test_owned_transaction_commit(shared_database):

    with write_connection() as conn:

        conn.execute(
            """
            CREATE TABLE commit_test (
                id INTEGER PRIMARY KEY
            )
            """
        )

        conn.execute(
            "INSERT INTO commit_test VALUES (1)"
        )

    conn = database.get_connection()

    try:

        result = conn.execute(
            "SELECT id FROM commit_test"
        ).fetchone()

        assert result[0] == 1

    finally:

        conn.close()


def test_inactive_caller_transaction(shared_database):

    conn = database.get_connection()

    try:

        with pytest.raises(
            RuntimeError,
            match="Supplied connection requires an active transaction",
        ):

            with write_connection(
                connection=conn
            ):
                pass

    finally:

        conn.close()