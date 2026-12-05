"""Independent onboarding integration contract tests."""

import sqlite3

from datetime import datetime, timedelta, timezone

import pytest

from app import clock
from app import onboarding_hooks as hooks


BASE_TIME = datetime(
    2026, 12, 3, 10, 0, 0,
    tzinfo=timezone.utc,
)


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")

    connection.execute("PRAGMA foreign_keys = ON")

    connection.execute(
        "CREATE TABLE activation(id TEXT PRIMARY KEY)"
    )

    connection.execute(
        "CREATE TABLE synthetic_policy(id TEXT PRIMARY KEY)"
    )

    connection.execute(
        "CREATE TABLE synthetic_credential(id TEXT PRIMARY KEY)"
    )

    connection.execute(
        "CREATE TABLE synthetic_witness(id TEXT PRIMARY KEY)"
    )

    connection.commit()

    connection.execute("BEGIN IMMEDIATE")

    connection.execute(
        "INSERT INTO activation VALUES ('member_test')"
    )

    try:
        yield connection

    finally:
        if connection.in_transaction:
            connection.rollback()

        connection.close()


@pytest.fixture
def member(monkeypatch):
    record = {
        "memberId": "member_test",
        "circleId": "circle_test",
        "userId": "user_test",
        "status": "ACTIVE",
        "roles": ["MEMBER", "CIRCLE_ADMIN"],
        "permissions": [
            "CORROBORATE_REQUEST",
            "MANAGE_CIRCLE_POLICY",
        ],
    }

    def lookup(member_id, connection=None):
        if member_id == record["memberId"]:
            return record
        return None

    monkeypatch.setattr(
        hooks.membership_service,
        "get_member_by_id",
        lookup,
    )

    monkeypatch.setattr(
        clock,
        "now",
        lambda: BASE_TIME,
    )

    return record


def _callbacks(policy=None, provision=None):
    return hooks.OnboardingHooks(
        initialize_circle_policy=(
            policy or (lambda **kwargs: None)
        ),
        provision_credential=(
            provision or (lambda **kwargs: None)
        ),
    )


def _initialize(conn, callbacks):
    return hooks.initialize_new_circle_policy(
        hooks=callbacks,
        circle_id="circle_test",
        creator_member_id="member_test",
        connection=conn,
    )


def _provision(conn, callbacks):
    return hooks.provision_activated_member(
        hooks=callbacks,
        member_id="member_test",
        connection=conn,
    )


def _count(conn, table):
    return conn.execute(
        f"SELECT COUNT(*) FROM {table}"
    ).fetchone()[0]


def test_hook_policy_receives_authoritative_context(
    conn,
    member,
):
    def policy(**kwargs):
        assert kwargs["connection"] is conn
        assert kwargs["circle_id"] == "circle_test"
        assert kwargs["creator_member_id"] == "member_test"

        conn.execute(
            "INSERT INTO synthetic_policy VALUES ('policy_test')"
        )

    _initialize(
        conn,
        _callbacks(policy=policy),
    )

    assert _count(conn, "synthetic_policy") == 1
    assert conn.in_transaction


def test_hook_provision_receives_connection_and_expiry(
    conn,
    member,
):
    def provision(**kwargs):
        assert kwargs["connection"] is conn
        assert kwargs["member_id"] == "member_test"

        assert kwargs["expires_at"] == (
            BASE_TIME + timedelta(days=365)
        )

        conn.execute(
            """
            INSERT INTO synthetic_credential
            VALUES ('credential_test')
            """
        )

        conn.execute(
            """
            INSERT INTO synthetic_witness
            VALUES ('witness_test')
            """
        )

    assert _provision(
        conn,
        _callbacks(provision=provision),
    ) is True

    assert _count(conn, "synthetic_credential") == 1
    assert _count(conn, "synthetic_witness") == 1
    assert conn.in_transaction


def test_hook_recoverable_failure_preserves_activation(
    conn,
    member,
):
    def provision(**kwargs):
        conn.execute(
            """
            INSERT INTO synthetic_credential
            VALUES ('credential_test')
            """
        )

        conn.execute(
            """
            INSERT INTO synthetic_witness
            VALUES ('witness_test')
            """
        )

        raise hooks.CredentialProvisioningUnavailable(
            "Synthetic recoverable failure"
        )

    assert _provision(
        conn,
        _callbacks(provision=provision),
    ) is False

    assert _count(conn, "activation") == 1
    assert _count(conn, "synthetic_credential") == 0
    assert _count(conn, "synthetic_witness") == 0

    conn.commit()

    assert _count(conn, "activation") == 1


def test_hook_unexpected_failure_propagates(
    conn,
    member,
):
    def provision(**kwargs):
        conn.execute(
            """
            INSERT INTO synthetic_credential
            VALUES ('credential_test')
            """
        )

        raise RuntimeError(
            "Unexpected synthetic failure"
        )

    with pytest.raises(
        RuntimeError,
        match="Unexpected synthetic failure",
    ):
        _provision(
            conn,
            _callbacks(provision=provision),
        )

    assert _count(conn, "synthetic_credential") == 0

    conn.rollback()

    assert _count(conn, "activation") == 0


def test_hook_policy_failure_requires_outer_rollback(
    conn,
    member,
):
    def policy(**kwargs):
        conn.execute(
            """
            INSERT INTO synthetic_policy
            VALUES ('policy_test')
            """
        )

        raise RuntimeError(
            "Synthetic policy failure"
        )

    with pytest.raises(
        RuntimeError,
        match="Synthetic policy failure",
    ):
        _initialize(
            conn,
            _callbacks(policy=policy),
        )

    conn.rollback()

    assert _count(conn, "activation") == 0
    assert _count(conn, "synthetic_policy") == 0


def test_hook_successful_provision_rolls_back_with_activation(
    conn,
    member,
):
    def provision(**kwargs):
        conn.execute(
            """
            INSERT INTO synthetic_credential
            VALUES ('credential_test')
            """
        )

    assert _provision(
        conn,
        _callbacks(provision=provision),
    )

    conn.rollback()

    assert _count(conn, "activation") == 0
    assert _count(conn, "synthetic_credential") == 0


@pytest.mark.parametrize(
    "status",
    [
        "SUSPENDED",
        "REMOVED",
        "PENDING_APPROVAL",
    ],
)
def test_hook_inactive_member_refused(
    conn,
    member,
    status,
):
    member["status"] = status

    calls = []

    with pytest.raises(RuntimeError):
        _provision(
            conn,
            _callbacks(
                provision=lambda **kwargs: calls.append(1)
            ),
        )

    assert calls == []


def test_hook_missing_permission_refused(
    conn,
    member,
):
    member["permissions"] = []

    with pytest.raises(RuntimeError):
        _provision(conn, _callbacks())


def test_hook_missing_member_role_refused(
    conn,
    member,
):
    member["roles"] = ["CIRCLE_ADMIN"]

    with pytest.raises(RuntimeError):
        _provision(conn, _callbacks())


def test_hook_normal_member_can_provision(
    conn,
    member,
):
    member["roles"] = ["MEMBER"]

    member["permissions"] = [
        "CORROBORATE_REQUEST"
    ]

    assert _provision(
        conn,
        _callbacks(),
    ) is True


def test_hook_wrong_creator_circle_refused(
    conn,
    member,
):
    member["circleId"] = "circle_wrong"

    with pytest.raises(RuntimeError):
        _initialize(conn, _callbacks())


def test_hook_normal_member_cannot_initialize_policy(
    conn,
    member,
):
    member["roles"] = ["MEMBER"]

    with pytest.raises(RuntimeError):
        _initialize(conn, _callbacks())


def test_hook_requires_active_transaction(
    conn,
    member,
):
    conn.rollback()

    with pytest.raises(RuntimeError):
        _initialize(conn, _callbacks())

    with pytest.raises(RuntimeError):
        _provision(conn, _callbacks())


@pytest.mark.parametrize(
    "policy, provision",
    [
        (None, lambda **kwargs: None),
        (lambda **kwargs: None, None),
    ],
)
def test_hook_requires_both_callbacks(
    policy,
    provision,
):
    with pytest.raises(TypeError):
        hooks.OnboardingHooks(
            initialize_circle_policy=policy,
            provision_credential=provision,
        )
