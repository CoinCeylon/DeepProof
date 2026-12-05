from datetime import datetime, timedelta

import pytest

from app import clock, database, device_registry, membership_service, seed
from policy.adapters.foundation_adapter import FoundationPolicyAdapter
from policy.models.policy_models import (
    DependencyUnavailable,
    InconsistentRecord,
)


@pytest.fixture
def foundation_adapter(tmp_path, monkeypatch):
    """Use real Person 1 services with an isolated temporary database."""

    test_db = tmp_path / 'foundation_integration.db'
    monkeypatch.setattr(database, "DATABASE_PATH", test_db)

    clock.reset_time()

    seed.seed_database()

    membership_service.provision_demo_memberships(
        admin_user_id="alex",
        grant_suspend=True,
    )

    try:
        yield FoundationPolicyAdapter()
    finally:
        clock.reset_time()


def test_membership_records_are_converted_correctly(foundation_adapter):
    member = foundation_adapter.get_member_by_id("member_perera_alex")

    assert member is not None
    assert member.member_id == "member_perera_alex"
    assert member.circle_id == "circle_perera"
    assert member.user_id == "alex"
    assert member.status == "ACTIVE"
    assert "CIRCLE_ADMIN" in member.roles
    assert "SUSPEND_MEMBER" in member.permissions

    assert foundation_adapter.get_member_by_id("missing_member") is None


def test_circle_members_are_retrieved(foundation_adapter):
    members = foundation_adapter.get_circle_members("circle_perera")

    assert len(members) == 4

    user_ids = {member.user_id for member in members}

    assert user_ids == {"alex", "mum", "dilini", "kamal"}

    dilini = next(member for member in members if member.user_id == "dilini")
    kamal = next(member for member in members if member.user_id == "kamal")

    assert "CORROBORATOR" in dilini.roles
    assert "CORROBORATE_REQUEST" in dilini.permissions

    assert "CORROBORATOR" in kamal.roles
    assert "CORROBORATE_REQUEST" in kamal.permissions


def test_device_listing_ownership_and_current_trust(foundation_adapter):
    devices = foundation_adapter.get_user_devices("alex")

    assert len(devices) == 1
    assert devices[0]["deviceId"] == "device_alex_01"

    assert foundation_adapter.device_belongs_to_user(
        "device_alex_01",
        "alex",
    ) is True

    assert foundation_adapter.device_belongs_to_user(
        "device_alex_01",
        "mum",
    ) is False

    assert foundation_adapter.is_device_trusted_now(
        "device_alex_01",
    ) is True


def test_historical_trust_before_device_registration_is_false(foundation_adapter):
    devices = foundation_adapter.get_user_devices("alex")
    registered_at = datetime.fromisoformat(
        devices[0]["registeredAt"].replace("Z", "+00:00")
    )

    before_registration = registered_at - timedelta(seconds=1)

    assert foundation_adapter.has_trusted_device(
        "alex",
        before_registration,
    ) is False

    assert foundation_adapter.has_trusted_device(
        "alex",
        clock.now(),
    ) is True


def test_missing_trust_history_is_unavailable(foundation_adapter):
    stamp = clock.format_timestamp(clock.now())

    with database.transaction() as connection:
        connection.execute(
            """
            INSERT INTO users (id, name, role, created_at)
            VALUES (?, ?, ?, ?)
            """,
            ("historyless_user", "Historyless User", "member", stamp),
        )

        connection.execute(
            """
            INSERT INTO devices (
                id,
                owner_id,
                device_name,
                device_type,
                trust_status,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "device_without_history",
                "historyless_user",
                "Test device",
                "mobile",
                "active",
                stamp,
            ),
        )

    with pytest.raises(DependencyUnavailable):
        foundation_adapter.has_trusted_device(
            "historyless_user",
            clock.now(),
        )


def test_unknown_device_is_reported_as_inconsistent(foundation_adapter):
    with pytest.raises(InconsistentRecord):
        foundation_adapter.is_device_trusted_now("missing_device")

import sqlite3
from policy.adapters.foundation_adapter import _to_member_record

GOOD = {"memberId": "m1", "circleId": "c1", "userId": "u1", "status": "ACTIVE",
        "roles": ["MEMBER"], "permissions": []}


def test_get_membership_by_circle_and_user(foundation_adapter):
    # Needs Oushi's membership_service.get_membership(circle_id=, user_id=, connection=)
    member = foundation_adapter.get_membership("circle_perera", "dilini")
    assert member.member_id == "member_perera_dilini"
    assert foundation_adapter.get_membership("circle_perera", "nobody") is None


def test_member_record_conversion_rules():
    assert _to_member_record(GOOD).member_id == "m1"
    assert "BOGUS" not in _to_member_record({**GOOD, "roles": ["MEMBER", "BOGUS"]}).roles
    for bad in (None, "x", {k: v for k, v in GOOD.items() if k != "userId"},
                {**GOOD, "roles": "MEMBER"}, {**GOOD, "status": "UNKNOWN"},
                {**GOOD, "permissions": [5]}):
        with pytest.raises(InconsistentRecord):
            _to_member_record(bad)


def test_returned_member_must_be_the_requested_one(foundation_adapter, monkeypatch):
    monkeypatch.setattr(membership_service, "get_member_by_id",
                        lambda member_id, connection=None: {**GOOD, "memberId": "other"})
    with pytest.raises(InconsistentRecord):
        foundation_adapter.get_member_by_id("m1")


def test_device_errors_are_mapped_and_sqlite_errors_propagate(foundation_adapter, monkeypatch):
    def registry_error(*a, **k):
        raise device_registry.DeviceRegistryError("down")

    def db_error(*a, **k):
        raise sqlite3.OperationalError("locked")

    monkeypatch.setattr(device_registry, "is_device_trusted_now", registry_error)
    with pytest.raises(DependencyUnavailable):
        foundation_adapter.is_device_trusted_now("d")
    monkeypatch.setattr(device_registry, "is_device_trusted_now", db_error)
    with pytest.raises(sqlite3.OperationalError):
        foundation_adapter.is_device_trusted_now("d")
    monkeypatch.setattr(device_registry, "is_device_trusted_now", lambda *a, **k: "yes")
    with pytest.raises(DependencyUnavailable):
        foundation_adapter.is_device_trusted_now("d")