from datetime import datetime, timedelta, timezone
from contextlib import closing
import pytest
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from app import database, clock, device_registry as registry
from app.seed import seed_database
from app import seed

@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'devices.db')
    instant = datetime(2026,11,25,12,tzinfo=timezone.utc)
    monkeypatch.setattr(clock, 'now', lambda: instant)
    monkeypatch.setattr(seed, 'now', lambda: instant)
    registry.provision_demo_devices()
    return instant

def test_five_devices(demo):
    assert len(registry.get_user_devices('mum')) == 2
    assert sum(len(registry.get_user_devices(u)) for u in ('alex','mum','dilini','kamal')) == 5

def test_owner_is_user(demo):
    assert registry.get_device_by_id('device_mum_02')['ownerId'] == 'mum'
    assert registry.device_belongs_to_user('device_mum_02','mum')
    assert not registry.device_belongs_to_user('device_mum_02','member_perera_mum')

def test_unknown_device(demo):
    assert registry.get_device_by_id('missing') is None
    assert registry.get_device_public_key('missing') is None
    with pytest.raises(registry.UnknownDeviceError):
        registry.is_device_trusted_now('missing')

def test_public_key_matches_private(demo):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    with closing(database.get_connection()) as conn:
        raw = conn.execute("SELECT private_key FROM simulated_device_keys WHERE device_id='device_mum_01'").fetchone()[0]
    msg = b'demo test'
    signature = Ed25519PrivateKey.from_private_bytes(raw).sign(msg)
    registry.get_device_public_key('device_mum_01').verify(signature,msg)
    assert 'private_key' not in registry.get_device_by_id('device_mum_01')

def test_idempotent_provision(demo):
    key = registry.get_device_public_key('device_mum_01').public_bytes(Encoding.Raw,PublicFormat.Raw)
    registry.provision_demo_devices()
    assert registry.get_device_public_key('device_mum_01').public_bytes(Encoding.Raw,PublicFormat.Raw) == key
    assert len(registry.get_device_trust_history('device_mum_01')) == 1

def test_historical_compromise(demo,monkeypatch):
    later = demo + timedelta(seconds=1)
    monkeypatch.setattr(clock,'now',lambda: later)
    assert registry.mark_device_compromised('device_mum_01','mum')
    assert registry.is_device_trusted_at('device_mum_01',demo)
    assert not registry.is_device_trusted_at('device_mum_01',later)
    assert not registry.is_device_trusted_now('device_mum_01')
    assert registry.get_device_public_key('device_mum_01') is not None
    assert not registry.mark_device_compromised('device_mum_01','mum')
    registry.provision_demo_devices()
    assert not registry.is_device_trusted_now('device_mum_01')

def test_owner_required(demo):
    with pytest.raises(PermissionError):
        registry.mark_device_compromised('device_mum_01','alex')

def test_shared_rollback(demo,monkeypatch):
    monkeypatch.setattr(clock,'now',lambda: demo+timedelta(seconds=1))
    with pytest.raises(RuntimeError):
        with database.transaction() as conn:
            registry.mark_device_compromised('device_mum_01','mum',conn)
            assert not registry.is_device_trusted_now('device_mum_01',conn)
            raise RuntimeError('rollback')
    assert registry.is_device_trusted_now('device_mum_01')

def test_legacy_history_not_backdated(tmp_path,monkeypatch):
    monkeypatch.setattr(database,'DATABASE_PATH',tmp_path/'legacy.db')
    old = datetime(2026,11,24,12,tzinfo=timezone.utc)
    monkeypatch.setattr(clock,'now',lambda: old)
    monkeypatch.setattr(seed,'now',lambda: old)
    seed_database()
    with database.transaction() as conn:
        _mutate_test_history(conn,'DELETE FROM device_trust_history')
    later = old+timedelta(days=1)
    monkeypatch.setattr(clock,'now',lambda: later)
    monkeypatch.setattr(seed,'now',lambda: later)
    registry.provision_demo_devices()
    with pytest.raises(registry.TrustHistoryUnavailable):
        registry.is_device_trusted_at('device_mum_01',old)
    assert registry.is_device_trusted_now('device_mum_01')

def test_clock_rewind_refused(demo, monkeypatch):
    device_id = "device_mum_01"

    original_device = registry.get_device_by_id(
        device_id
    )

    original_history = registry.get_device_trust_history(
        device_id
    )

    earlier = demo - timedelta(microseconds=1)

    monkeypatch.setattr(
        clock,
        "now",
        lambda: earlier,
    )

    with pytest.raises(registry.DeviceRegistryError):
        registry.mark_device_compromised(
            device_id,
            "mum",
        )

    assert registry.get_device_by_id(
        device_id
    ) == original_device

    assert registry.get_device_trust_history(
        device_id
    ) == original_history

    monkeypatch.setattr(
        clock,
        "now",
        lambda: demo,
    )

    assert registry.is_device_trusted_now(
        device_id
    )

def test_naive_time_refused(demo):
    with pytest.raises(ValueError):
        registry.is_device_trusted_at('device_mum_01',datetime(2026,11,25))

def test_legacy_fractional_timestamp(
    tmp_path,
    monkeypatch,
):
    """Verify migration compatibility with legacy device timestamps."""

    from app import foundation_migrations

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "legacy-fraction.db",
    )

    # Construct an isolated pre-migration database.
    with monkeypatch.context() as legacy:
        legacy.setattr(
            foundation_migrations,
            "apply_foundation_migrations",
            lambda connection: (),
        )

        seed_database()

        with database.transaction() as conn:
            conn.execute(
                """
                UPDATE devices
                SET created_at =
                    '2026-11-24T08:46:36.664670+00:00'
                """
            )

            conn.execute(
                "DELETE FROM device_trust_history"
            )

    # Apply the actual current migrations.
    database.initialize_database()

    registry.provision_demo_devices()

    # Preserve the original service-level assertions.
    assert registry.is_device_trusted_now(
        "device_mum_01"
    )

    assert not registry.is_device_trusted_at(
        "device_mum_01",
        datetime(
            2026, 11, 24, 8, 46, 36,
            tzinfo=timezone.utc,
        ),
    )

    # Confirm migration protection remains installed.
    from app.identity_protection import (
        verify_identity_protection,
    )

    with database.transaction() as conn:
        verify_identity_protection(conn)
        foundation_migrations.verify_history_protection(
            conn
        )


# --------------------------------------------------
# Higher-precision global device trust history
# --------------------------------------------------

def test_precise_compromise_same_second(
    demo,
    monkeypatch,
):
    device_id = "device_mum_01"

    before = demo.replace(
        microsecond=100000
    )

    compromised = demo.replace(
        microsecond=800000
    )

    monkeypatch.setattr(
        clock,
        "now",
        lambda: compromised,
    )

    assert registry.is_device_trusted_at(
        device_id,
        before,
    )

    assert registry.mark_device_compromised(
        device_id,
        "mum",
    )

    assert registry.is_device_trusted_at(
        device_id,
        before,
    )

    assert not registry.is_device_trusted_at(
        device_id,
        compromised,
    )

    assert not registry.is_device_trusted_now(
        device_id
    )

    history = registry.get_device_trust_history(
        device_id
    )

    assert history[-1]["effective_at"] == (
        clock.format_internal_timestamp(compromised)
    )

    assert history[-1]["new_status"] == "COMPROMISED"

    assert registry.get_device_public_key(
        device_id
    ) is not None


def test_precise_compromise_equal_instant(
    demo,
    monkeypatch,
):
    device_id = "device_mum_01"

    instant = clock.now()

    monkeypatch.setattr(
        clock,
        "now",
        lambda: instant,
    )

    previous = registry.get_device_trust_history(
        device_id
    )

    assert registry.mark_device_compromised(
        device_id,
        "mum",
    )

    history = registry.get_device_trust_history(
        device_id
    )

    assert history[:-1] == previous

    assert history[-1]["event_id"] > (
        previous[-1]["event_id"]
    )

    assert not registry.is_device_trusted_now(
        device_id
    )

    assert not registry.mark_device_compromised(
        device_id,
        "mum",
    )


def test_precise_compromise_mixed_timestamp_ordering(
    demo,
    monkeypatch,
):
    device_id = "device_mum_01"

    legacy = demo.replace(microsecond=0)

    precise = legacy.replace(
        microsecond=500000
    )

    monkeypatch.setattr(
        clock,
        "now",
        lambda: precise,
    )

    assert registry.mark_device_compromised(
        device_id,
        "mum",
    )

    history = registry.get_device_trust_history(
        device_id
    )

    assert history[0]["new_status"] == "ACTIVE"
    assert history[-1]["new_status"] == "COMPROMISED"

    assert registry.is_device_trusted_at(
        device_id,
        legacy,
    )

    assert not registry.is_device_trusted_at(
        device_id,
        precise,
    )


def test_precise_compromise_rollback(
    demo,
    monkeypatch,
):
    device_id = "device_mum_01"

    later = demo + timedelta(seconds=2)

    monkeypatch.setattr(
        clock,
        "now",
        lambda: later,
    )

    original = registry.get_device_trust_history(
        device_id
    )

    class RollbackTest(Exception):
        pass

    with pytest.raises(RollbackTest):
        with database.transaction() as conn:
            assert registry.mark_device_compromised(
                device_id,
                "mum",
                connection=conn,
            )

            assert not registry.is_device_trusted_now(
                device_id,
                connection=conn,
            )

            assert conn.in_transaction

            raise RollbackTest()

    assert registry.is_device_trusted_now(
        device_id
    )

    assert registry.get_device_trust_history(
        device_id
    ) == original



def _mutate_test_history(connection, sql, parameters=()):
    """Construct synthetic legacy/corrupt history in isolated tests.

    Test-only fixture preparation. Restore the relevant trigger
    immediately within the same transaction. Never use this
    helper in application code or against an application database.
    """
    import re

    match = re.match(
        r"^\s*(DELETE\s+FROM|UPDATE)\s+"
        r"(device_trust_history|"
        r"circle_device_trust_history|"
        r"membership_history)\b",
        sql,
        re.IGNORECASE,
    )

    assert match is not None
    assert connection.in_transaction

    operation = (
        "delete"
        if match.group(1).upper().startswith("DELETE")
        else "update"
    )

    table = match.group(2).lower()

    trigger_name = f"{table}_immutable_{operation}"

    row = connection.execute(
        """
        SELECT sql
        FROM sqlite_master
        WHERE type = 'trigger'
          AND name = ?
          AND tbl_name = ?
        """,
        (trigger_name, table),
    ).fetchone()

    assert row is not None, (
        "Expected history protection must be installed."
    )

    trigger_sql = row[0]

    connection.execute(
        f"DROP TRIGGER {trigger_name}"
    )

    try:
        return connection.execute(
            sql,
            parameters,
        )

    finally:
        connection.execute(trigger_sql)
