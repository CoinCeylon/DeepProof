"""Onboarding completion storage and service contract tests.

The resolver is substituted to exercise service eligibility.
Existing account HTTP tests cover the shared authentication layer.
"""

import sqlite3
from contextlib import contextmanager

import pytest

from app import onboarding_completion_service as completion
from app import foundation_migrations as migrations


@pytest.fixture
def environment(tmp_path, monkeypatch):
    path = tmp_path / "completion.sqlite3"

    def connect():
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    conn = connect()

    try:
        conn.execute("BEGIN")

        conn.execute(
            "CREATE TABLE users (id TEXT PRIMARY KEY)"
        )
        conn.execute(
            "CREATE TABLE circles (id TEXT PRIMARY KEY)"
        )
        conn.execute(
            "CREATE TABLE circle_members (member_id TEXT PRIMARY KEY)"
        )

        conn.execute("INSERT INTO users VALUES ('user-a')")
        conn.execute("INSERT INTO users VALUES ('user-b')")
        conn.execute("INSERT INTO circles VALUES ('circle-a')")
        conn.execute("INSERT INTO circles VALUES ('circle-b')")
        conn.execute("INSERT INTO circle_members VALUES ('member-a')")
        conn.execute("INSERT INTO circle_members VALUES ('member-b')")

        migrations.install_onboarding_completion(conn)
        migrations.install_onboarding_completion(conn)

        conn.commit()
    finally:
        conn.close()

    identity = {
        "simulated": False,
        "verificationAccessGranted": True,
        "membershipStatus": "ACTIVE",
        "deviceStatus": "ACTIVE",
        "circleTrustStatus": "TRUSTED",
        "userId": "user-a",
        "circleId": "circle-a",
        "memberId": "member-a",
        "deviceId": "device-a",
    }

    @contextmanager
    def transaction():
        connection = connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def resolve(*, token, connection):
        assert connection.in_transaction
        if token == "invalid":
            raise PermissionError("Invalid session")
        return dict(identity)

    monkeypatch.setattr(
        completion.accounts,
        "_require_account_mode",
        lambda: None,
    )
    monkeypatch.setattr(
        completion.identities,
        "resolve_account_identity",
        resolve,
    )
    monkeypatch.setattr(
        completion.database,
        "get_connection",
        connect,
    )
    monkeypatch.setattr(
        completion.database,
        "transaction",
        transaction,
    )

    return identity, connect


def count_rows(connect):
    conn = connect()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM account_onboarding_completion"
        ).fetchone()[0]
    finally:
        conn.close()


def test_initial_status(environment):
    _, connect = environment

    assert completion.get_completion(token="valid") == {
        "completed": False,
        "completedAt": None,
        "eligible": True,
    }

    assert count_rows(connect) == 0


def test_completion_persists(environment):
    _, connect = environment

    result = completion.complete_onboarding(token="valid")

    assert result["completed"] is True
    assert result["eligible"] is True
    assert result["completedAt"]

    assert completion.get_completion(token="new-session") == result
    assert count_rows(connect) == 1


def test_completion_idempotent(environment):
    _, connect = environment

    first = completion.complete_onboarding(token="valid")
    second = completion.complete_onboarding(token="valid")

    assert first == second
    assert count_rows(connect) == 1


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("simulated", True),
        ("verificationAccessGranted", False),
        ("membershipStatus", "PENDING_APPROVAL"),
        ("membershipStatus", "SUSPENDED"),
        ("membershipStatus", "REMOVED"),
        ("deviceStatus", "SUSPENDED"),
        ("deviceStatus", "COMPROMISED"),
        ("circleTrustStatus", "PENDING_APPROVAL"),
        ("circleTrustStatus", "REVOKED"),
        ("deviceId", None),
        ("circleId", None),
        ("memberId", None),
        ("userId", None),
    ],
)
def test_ineligible_identity_cannot_complete(environment, field, value):
    identity, connect = environment
    identity[field] = value

    assert completion.get_completion(token="valid") == {
        "completed": False,
        "completedAt": None,
        "eligible": False,
    }

    with pytest.raises(completion.accounts.AccountError):
        completion.complete_onboarding(token="valid")

    assert count_rows(connect) == 0


def test_revocation_does_not_grant_access(environment):
    identity, connect = environment

    original = completion.complete_onboarding(token="valid")
    identity["circleTrustStatus"] = "REVOKED"

    assert completion.get_completion(token="valid")["eligible"] is False
    assert completion.get_completion(token="valid")["completed"] is False

    with pytest.raises(completion.accounts.AccountError):
        completion.complete_onboarding(token="valid")

    assert count_rows(connect) == 1

    identity["circleTrustStatus"] = "TRUSTED"

    assert completion.get_completion(token="valid") == original


def test_account_and_membership_isolation(environment):
    identity, connect = environment

    completion.complete_onboarding(token="valid")

    identity.update(
        userId="user-b",
        circleId="circle-b",
        memberId="member-b",
    )

    assert completion.get_completion(token="valid")["completed"] is False

    completion.complete_onboarding(token="valid")

    assert count_rows(connect) == 2


@pytest.mark.parametrize(
    "operation",
    [
        completion.get_completion,
        completion.complete_onboarding,
    ],
)
def test_resolver_failure_is_not_ignored(environment, operation):
    _, connect = environment

    with pytest.raises(PermissionError):
        operation(token="invalid")

    assert count_rows(connect) == 0


def test_foreign_keys_enforced(environment):
    _, connect = environment
    conn = connect()

    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO account_onboarding_completion
                VALUES (?, ?, ?, ?)
                """,
                ("missing", "circle-a", "member-a", "timestamp"),
            )
    finally:
        conn.rollback()
        conn.close()


def test_migration_registered_once():
    ids = [
        migration.migration_id
        for migration in migrations.FOUNDATION_MIGRATIONS
    ]

    assert ids.count(
        migrations.ONBOARDING_COMPLETION_MIGRATION_ID
    ) == 1


def test_migration_requires_transaction():
    conn = sqlite3.connect(":memory:")

    try:
        with pytest.raises(RuntimeError):
            migrations.install_onboarding_completion(conn)
    finally:
        conn.close()


def test_get_does_not_create_missing_schema(environment):
    _, connect = environment
    conn = connect()

    try:
        conn.execute("DROP TABLE account_onboarding_completion")
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(sqlite3.OperationalError):
        completion.get_completion(token="valid")

    conn = connect()

    try:
        assert conn.execute(
            """
            SELECT name FROM sqlite_master
            WHERE name = 'account_onboarding_completion'
            """
        ).fetchone() is None
    finally:
        conn.close()
