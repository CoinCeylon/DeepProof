import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from policy.services.policy_config_service import default_policy
from policy.repositories.policy_repository import (
    init_policy_tables,
    get_policy_version,
    get_current_policy,
    save_policy_snapshot,
    fetch_policy_audit,
)


UTC = timezone.utc
T0 = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
CIRCLE = "circle_1"


@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row

    init_policy_tables(conn)
    yield conn

    conn.close()


def test_initialise_policy_tables_creates_required_tables(connection):
    names = {
        row["name"]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }

    expected = {
        "policy_snapshots",
        "policy_decisions",
        "policy_refusals",
        "policy_preliminary_evaluations",
        "policy_audit",
    }

    assert expected.issubset(names)


def test_initialise_policy_tables_is_idempotent(connection):
    init_policy_tables(connection)
    init_policy_tables(connection)

    names = {
        row["name"]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }

    assert "policy_snapshots" in names
    assert "policy_audit" in names


def test_save_first_policy_snapshot(connection):
    settings = default_policy(CIRCLE, 1)

    save_policy_snapshot(connection, settings, T0)

    policy = get_current_policy(connection, CIRCLE)

    assert policy is not None
    assert policy.circle_id == CIRCLE
    assert policy.policy_version == 1


def test_save_new_policy_version(connection):
    first = default_policy(CIRCLE, 1)
    second = default_policy(CIRCLE, 2)

    save_policy_snapshot(connection, first, T0)
    save_policy_snapshot(
        connection,
        second,
        T0 + timedelta(minutes=1),
        changed_by="admin_1",
    )

    current = get_current_policy(connection, CIRCLE)

    assert current is not None
    assert current.policy_version == 2


def test_retrieve_historical_policy_version(connection):
    first = default_policy(CIRCLE, 1)
    second = default_policy(CIRCLE, 2)

    save_policy_snapshot(connection, first, T0)
    save_policy_snapshot(connection, second, T0 + timedelta(minutes=1))

    historical = get_policy_version(connection, CIRCLE, 1)

    assert historical is not None
    assert historical.policy_version == 1


def test_missing_historical_policy_returns_none(connection):
    assert get_policy_version(connection, CIRCLE, 99) is None


def test_missing_current_policy_returns_none(connection):
    assert get_current_policy(connection, CIRCLE) is None


def test_duplicate_policy_version_is_rejected(connection):
    settings = default_policy(CIRCLE, 1)

    save_policy_snapshot(connection, settings, T0)

    with pytest.raises(ValueError, match="increment by exactly 1"):
        save_policy_snapshot(connection, settings, T0)


def test_policy_snapshot_is_immutable_against_update(connection):
    settings = default_policy(CIRCLE, 1)
    save_policy_snapshot(connection, settings, T0)

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            UPDATE policy_snapshots
            SET policy_json = '{}'
            WHERE circle_id = ?
            AND policy_version = ?
            """,
            (CIRCLE, 1),
        )


def test_policy_snapshot_is_immutable_against_delete(connection):
    settings = default_policy(CIRCLE, 1)
    save_policy_snapshot(connection, settings, T0)

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            DELETE FROM policy_snapshots
            WHERE circle_id = ?
            AND policy_version = ?
            """,
            (CIRCLE, 1),
        )


def test_save_snapshot_does_not_commit_caller_transaction(connection):
    connection.execute("BEGIN")

    settings = default_policy(CIRCLE, 1)
    save_policy_snapshot(connection, settings, T0)

    assert connection.in_transaction

    connection.rollback()

    assert get_current_policy(connection, CIRCLE) is None


def test_save_snapshot_does_not_close_caller_connection(connection):
    settings = default_policy(CIRCLE, 1)
    save_policy_snapshot(connection, settings, T0)

    row = connection.execute(
        "SELECT COUNT(*) AS total FROM policy_snapshots"
    ).fetchone()

    assert row["total"] == 1


def test_policy_audit_records_snapshot_change(connection):
    settings = default_policy(CIRCLE, 1)

    save_policy_snapshot(
        connection,
        settings,
        T0,
        changed_by="admin_1",
    )

    records = fetch_policy_audit(connection, CIRCLE)

    assert len(records) >= 1


def test_policy_audit_is_immutable_against_update(connection):
    settings = default_policy(CIRCLE, 1)
    save_policy_snapshot(connection, settings, T0, changed_by="admin_1")

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            UPDATE policy_audit
            SET changed_by = 'attacker'
            WHERE circle_id = ?
            """,
            (CIRCLE,),
        )


def test_policy_audit_is_immutable_against_delete(connection):
    settings = default_policy(CIRCLE, 1)
    save_policy_snapshot(connection, settings, T0, changed_by="admin_1")

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "DELETE FROM policy_audit WHERE circle_id = ?",
            (CIRCLE,),
        )


def test_repository_rejects_naive_snapshot_timestamp(connection):
    settings = default_policy(CIRCLE, 1)
    naive = datetime(2026, 11, 28, 12, 0)

    with pytest.raises(ValueError):
        save_policy_snapshot(connection, settings, naive)


def test_rollback_removes_snapshot_and_audit_together(connection):
    connection.execute("BEGIN")

    settings = default_policy(CIRCLE, 1)
    save_policy_snapshot(connection, settings, T0)

    connection.rollback()

    assert get_current_policy(connection, CIRCLE) is None
    assert fetch_policy_audit(connection, CIRCLE) == []