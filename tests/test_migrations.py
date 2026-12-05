"""Isolated regression tests for shared database migrations."""

import sqlite3

from datetime import datetime, timezone

import pytest

from app import clock
from app.migrations import (
    Migration,
    MigrationError,
    apply_migrations,
)


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")

    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("BEGIN IMMEDIATE")

    try:
        yield connection
    finally:
        if connection.in_transaction:
            connection.rollback()

        connection.close()


def _migration(
    migration_id,
    callback=None,
    dependencies=(),
    description=None,
):
    if callback is None:
        callback = lambda connection: None

    return Migration(
        migration_id=migration_id,
        description=description or migration_id,
        apply=callback,
        dependencies=dependencies,
    )


def _apply(conn, *migrations):
    return apply_migrations(
        connection=conn,
        migrations=migrations,
    )


def _table_exists(conn, table):
    return conn.execute(
        """
        SELECT 1 FROM sqlite_master
        WHERE type = 'table' AND name = ?
        """,
        (table,),
    ).fetchone() is not None


def test_migration_dependency_order(conn):
    calls = []

    parent = _migration(
        "p1.0001.parent",
        lambda connection: calls.append("parent"),
    )

    child = _migration(
        "p5.0001.child",
        lambda connection: calls.append("child"),
        dependencies=("p1.0001.parent",),
    )

    assert _apply(conn, child, parent) == (
        "p1.0001.parent",
        "p5.0001.child",
    )

    assert calls == ["parent", "child"]


def test_migration_deterministic_independent_order(conn):
    migrations = (
        _migration("p5.0001.example"),
        _migration("p1.0002.example"),
        _migration("p1.0001.example"),
    )

    assert _apply(conn, *migrations) == (
        "p1.0001.example",
        "p1.0002.example",
        "p5.0001.example",
    )


def test_migration_repeat_execution(conn):
    calls = []

    migration = _migration(
        "p1.0001.repeat",
        lambda connection: calls.append(1),
    )

    assert _apply(conn, migration) == (
        migration.migration_id,
    )

    original = conn.execute(
        "SELECT * FROM schema_migrations"
    ).fetchall()

    assert _apply(conn, migration) == ()

    assert calls == [1]

    assert conn.execute(
        "SELECT * FROM schema_migrations"
    ).fetchall() == original


def test_migration_previously_applied_dependency(conn):
    parent = _migration("p1.0001.parent")

    _apply(conn, parent)

    child = _migration(
        "p5.0001.child",
        dependencies=(parent.migration_id,),
    )

    assert _apply(conn, child) == (
        child.migration_id,
    )


def test_migration_missing_dependency(conn):
    calls = []

    migration = _migration(
        "p5.0001.child",
        lambda connection: calls.append(1),
        dependencies=("p1.0001.missing",),
    )

    with pytest.raises(MigrationError):
        _apply(conn, migration)

    assert calls == []


def test_migration_circular_dependency(conn):
    calls = []

    first = _migration(
        "p1.0001.first",
        lambda connection: calls.append(1),
        dependencies=("p1.0002.second",),
    )

    second = _migration(
        "p1.0002.second",
        lambda connection: calls.append(2),
        dependencies=("p1.0001.first",),
    )

    with pytest.raises(MigrationError):
        _apply(conn, first, second)

    assert calls == []


def test_migration_duplicate_identifier(conn):
    migration = _migration("p1.0001.example")

    with pytest.raises(MigrationError):
        _apply(conn, migration, migration)


def test_migration_self_dependency(conn):
    migration = _migration(
        "p1.0001.example",
        dependencies=("p1.0001.example",),
    )

    with pytest.raises(MigrationError):
        _apply(conn, migration)


def test_migration_duplicate_dependency(conn):
    migration = _migration(
        "p1.0002.child",
        dependencies=(
            "p1.0001.parent",
            "p1.0001.parent",
        ),
    )

    with pytest.raises(MigrationError):
        _apply(conn, migration)


@pytest.mark.parametrize(
    "migration_id",
    [
        "",
        "invalid",
        "P1.0001.example",
        "p1.1.example",
        "p1.0001.bad-name",
        None,
    ],
)
def test_migration_invalid_identifier(
    conn,
    migration_id,
):
    migration = Migration(
        migration_id=migration_id,
        description="Synthetic migration",
        apply=lambda connection: None,
    )

    with pytest.raises(MigrationError):
        _apply(conn, migration)


def test_migration_changed_description(conn):
    original = _migration(
        "p1.0001.example",
        description="Original migration",
    )

    _apply(conn, original)

    changed = _migration(
        original.migration_id,
        description="Changed migration",
    )

    with pytest.raises(MigrationError):
        _apply(conn, changed)


def test_migration_applied_dependency_missing(conn):
    original = _migration("p1.0001.example")

    _apply(conn, original)

    changed = _migration(
        original.migration_id,
        dependencies=("p1.0002.parent",),
    )

    parent = _migration("p1.0002.parent")

    with pytest.raises(MigrationError):
        _apply(conn, changed, parent)


def test_migration_requires_transaction():
    connection = sqlite3.connect(":memory:")

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        with pytest.raises(MigrationError):
            _apply(
                connection,
                _migration("p1.0001.example"),
            )

    finally:
        connection.close()


def test_migration_requires_foreign_keys():
    connection = sqlite3.connect(":memory:")

    try:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("BEGIN IMMEDIATE")

        with pytest.raises(MigrationError):
            _apply(
                connection,
                _migration("p1.0001.example"),
            )

    finally:
        connection.close()


def test_migration_caller_rollback(conn):
    def create(connection):
        connection.execute(
            "CREATE TABLE synthetic_table(id INTEGER)"
        )

        connection.execute(
            "INSERT INTO synthetic_table VALUES (1)"
        )

    _apply(
        conn,
        _migration("p1.0001.create", create),
    )

    assert conn.in_transaction

    assert _table_exists(
        conn,
        "synthetic_table",
    )

    conn.rollback()

    assert not _table_exists(
        conn,
        "synthetic_table",
    )

    assert not _table_exists(
        conn,
        "schema_migrations",
    )


def test_migration_failure_rollback(conn):
    conn.execute(
        "CREATE TABLE existing_data(id INTEGER)"
    )

    conn.execute(
        "INSERT INTO existing_data VALUES (42)"
    )

    conn.commit()
    conn.execute("BEGIN IMMEDIATE")

    def successful(connection):
        connection.execute(
            "CREATE TABLE synthetic_table(id INTEGER)"
        )

    def failing(connection):
        connection.execute(
            "UPDATE existing_data SET id = 99"
        )

        raise RuntimeError("Synthetic migration failure")

    with pytest.raises(MigrationError):
        _apply(
            conn,
            _migration("p1.0001.create", successful),
            _migration(
                "p1.0002.fail",
                failing,
                dependencies=("p1.0001.create",),
            ),
        )

    assert conn.in_transaction

    conn.rollback()

    assert not _table_exists(
        conn,
        "synthetic_table",
    )

    assert not _table_exists(
        conn,
        "schema_migrations",
    )

    assert conn.execute(
        "SELECT id FROM existing_data"
    ).fetchall() == [(42,)]


@pytest.mark.parametrize(
    "operation",
    [
        "commit",
        "rollback",
        "sql_commit",
        "sql_rollback",
        "begin",
        "savepoint",
        "executescript",
        "attach",
        "foreign_keys",
    ],
)
def test_migration_forbidden_callback_operation(
    conn,
    operation,
):
    def callback(connection):
        connection.execute(
            "CREATE TABLE synthetic_table(id INTEGER)"
        )

        if operation == "commit":
            connection.commit()

        elif operation == "rollback":
            connection.rollback()

        elif operation == "sql_commit":
            connection.execute("COMMIT")

        elif operation == "sql_rollback":
            connection.execute("ROLLBACK")

        elif operation == "begin":
            connection.execute("BEGIN")

        elif operation == "savepoint":
            connection.execute("SAVEPOINT synthetic")

        elif operation == "executescript":
            connection.executescript(
                "CREATE TABLE unexpected_table(id INTEGER);"
            )

        elif operation == "attach":
            connection.execute(
                "ATTACH DATABASE ':memory:' AS extra"
            )

        elif operation == "foreign_keys":
            connection.execute(
                "PRAGMA foreign_keys = OFF"
            )

    with pytest.raises(MigrationError):
        _apply(
            conn,
            _migration(
                "p1.0001.forbidden",
                callback,
            ),
        )

    assert conn.in_transaction

    conn.rollback()

    assert not _table_exists(
        conn,
        "synthetic_table",
    )

    assert not _table_exists(
        conn,
        "schema_migrations",
    )

    assert not _table_exists(
        conn,
        "unexpected_table",
    )


def test_migration_swallowed_authorizer_error(conn):
    def callback(connection):
        try:
            connection.commit()

        except sqlite3.DatabaseError:
            pass

    with pytest.raises(MigrationError):
        _apply(
            conn,
            _migration("p1.0001.swallow", callback),
        )

    assert conn.in_transaction


def test_migration_registry_mutation_refused(conn):
    original = _migration("p1.0001.original")

    _apply(conn, original)

    def callback(connection):
        connection.execute(
            "DELETE FROM schema_migrations"
        )

    with pytest.raises(MigrationError):
        _apply(
            conn,
            _migration("p1.0002.mutate", callback),
        )

    assert conn.execute(
        "SELECT migration_id FROM schema_migrations"
    ).fetchall() == [(original.migration_id,)]


def test_migration_existing_foreign_key_violation():
    connection = sqlite3.connect(":memory:")

    try:
        connection.execute("PRAGMA foreign_keys = OFF")

        connection.execute(
            "CREATE TABLE parent(id INTEGER PRIMARY KEY)"
        )

        connection.execute(
            """
            CREATE TABLE child(
                parent_id INTEGER REFERENCES parent(id)
            )
            """
        )

        connection.execute(
            "INSERT INTO child VALUES (999)"
        )

        connection.commit()
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")

        calls = []

        with pytest.raises(MigrationError):
            _apply(
                connection,
                _migration(
                    "p1.0001.example",
                    lambda active: calls.append(1),
                ),
            )

        assert calls == []

    finally:
        connection.close()


def test_migration_preserves_existing_data(conn):
    conn.execute(
        "CREATE TABLE existing_data(id INTEGER)"
    )

    conn.execute(
        "INSERT INTO existing_data VALUES (42)"
    )

    conn.commit()
    conn.execute("BEGIN IMMEDIATE")

    def callback(connection):
        connection.execute(
            """
            ALTER TABLE existing_data
            ADD COLUMN description TEXT
            """
        )

    _apply(
        conn,
        _migration("p1.0001.add_column", callback),
    )

    conn.commit()

    assert conn.execute(
        "SELECT * FROM existing_data"
    ).fetchall() == [(42, None)]

    conn.execute("BEGIN IMMEDIATE")

    assert _apply(
        conn,
        _migration("p1.0001.add_column", callback),
    ) == ()


def test_migration_uses_real_clock(
    conn,
    monkeypatch,
):
    real_time = datetime(
        2026, 12, 3, 10, 0, 0, 123456,
        tzinfo=timezone.utc,
    )

    demo_time = datetime(
        2030, 1, 1,
        tzinfo=timezone.utc,
    )

    monkeypatch.setattr(
        clock,
        "real_now",
        lambda: real_time,
    )

    monkeypatch.setattr(
        clock,
        "now",
        lambda: demo_time,
    )

    _apply(
        conn,
        _migration("p1.0001.clock"),
    )

    stamp = conn.execute(
        "SELECT applied_at FROM schema_migrations"
    ).fetchone()[0]

    assert stamp == (
        clock.format_internal_timestamp(real_time)
    )
