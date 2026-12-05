
"""Regression tests for the isolated demonstration reset."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app import database
from app import clock
from app import device_registry
from app import membership_service
from app import demo_reset


@pytest.fixture
def demo_environment(tmp_path, monkeypatch):

    local_directory = tmp_path / "local-test-data"
    local_directory.mkdir()

    active = local_directory / "demo.db"

    monkeypatch.setattr(
        database,
        "BASE_DIR",
        tmp_path,
    )

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        active,
    )

    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    clock.reset_time()

    try:
        yield active
    finally:
        clock.reset_time()


def public_keys(path):

    with closing(sqlite3.connect(path)) as conn:

        return dict(
            conn.execute(
                "SELECT id, public_key FROM devices"
            ).fetchall()
        )


def row_count(path, table):

    allowed_tables = {
        "users",
        "devices",
        "circle_members",
        "simulated_device_keys",
        "requests",
        "challenges",
        "decisions",
        "corroborations",
        "finalisations",
        "receipt_recovery",
    }

    if table not in allowed_tables:
        raise ValueError("Unexpected table name")

    with closing(sqlite3.connect(path)) as conn:

        return conn.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]


def test_demo_path_valid(demo_environment):

    assert (
        demo_reset.validate_demo_environment()
        == demo_environment
    )


def test_demo_mode_required(
    demo_environment,
    monkeypatch,
):

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    with pytest.raises(demo_reset.DemoResetError):
        demo_reset.reset_demo_database()

    assert not demo_environment.exists()


def test_default_database_refused(
    demo_environment,
    monkeypatch,
):

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        database.BASE_DIR / "deepproof.db",
    )

    with pytest.raises(demo_reset.DemoResetError):
        demo_reset.reset_demo_database()

    assert not database.DATABASE_PATH.exists()
    assert not demo_environment.exists()


def test_initial_reset(demo_environment):

    result = demo_reset.reset_demo_database()

    assert demo_environment.is_file()

    assert result["backupPath"] is None
    assert result["keysPreserved"] is False
    assert result["simulated"] is True

    assert row_count(demo_environment, "users") == 4
    assert row_count(demo_environment, "devices") == 5
    assert row_count(demo_environment, "circle_members") == 4
    assert row_count(
        demo_environment,
        "simulated_device_keys",
    ) == 5


def test_existing_keys_preserved(demo_environment):

    demo_reset.reset_demo_database()

    before = public_keys(demo_environment)

    result = demo_reset.reset_demo_database()

    assert result["keysPreserved"] is True

    backup = Path(result["backupPath"])

    assert backup.is_file()
    assert public_keys(demo_environment) == before
    assert public_keys(backup) == before


def test_new_keys_option(demo_environment):

    demo_reset.reset_demo_database()

    before = public_keys(demo_environment)

    result = demo_reset.reset_demo_database(
        new_keys=True,
    )

    after = public_keys(demo_environment)

    assert result["keysPreserved"] is False

    assert len(before) == 5
    assert len(after) == 5

    assert set(before) == set(after)

    assert all(
        before[device_id] != after[device_id]
        for device_id in before
    )

    assert public_keys(
        Path(result["backupPath"])
    ) == before


def test_reset_restores_compromised_device(
    demo_environment,
):

    demo_reset.reset_demo_database()

    clock.advance_time(2)

    device_registry.mark_device_compromised(
        "device_mum_02",
        "mum",
    )

    assert not device_registry.is_device_trusted_now(
        "device_mum_02"
    )

    before = public_keys(demo_environment)

    result = demo_reset.reset_demo_database()

    restored = device_registry.get_device_by_id(
        "device_mum_02"
    )

    assert restored["status"] == "ACTIVE"
    assert restored["compromisedAt"] is None

    assert device_registry.is_device_trusted_now(
        "device_mum_02"
    )

    assert public_keys(demo_environment) == before

    with closing(
        sqlite3.connect(result["backupPath"])
    ) as conn:

        previous = conn.execute(
            """
            SELECT trust_status
            FROM devices
            WHERE id = ?
            """,
            ("device_mum_02",),
        ).fetchone()[0]

    assert previous == "compromised"


def test_reset_restores_membership(
    demo_environment,
):

    demo_reset.reset_demo_database()

    clock.advance_time(2)

    member = membership_service.get_member_by_id(
        "member_perera_dilini"
    )

    membership_service.update_demo_membership(
        "member_perera_dilini",
        status="SUSPENDED",
        roles=member["roles"],
        permissions=member["permissions"],
        reason="Reset regression test",
    )

    assert membership_service.get_member_by_id(
        "member_perera_dilini"
    )["status"] == "SUSPENDED"

    result = demo_reset.reset_demo_database()

    restored = membership_service.get_member_by_id(
        "member_perera_dilini"
    )

    assert restored["status"] == "ACTIVE"
    assert "CORROBORATOR" in restored["roles"]

    with closing(
        sqlite3.connect(result["backupPath"])
    ) as conn:

        previous = conn.execute(
            """
            SELECT status
            FROM circle_members
            WHERE member_id = ?
            """,
            ("member_perera_dilini",),
        ).fetchone()[0]

    assert previous == "SUSPENDED"


def test_empty_workflow_tables(demo_environment):

    demo_reset.reset_demo_database()

    for table in (
        "requests",
        "challenges",
        "decisions",
        "corroborations",
        "finalisations",
        "receipt_recovery",
    ):

        assert row_count(demo_environment, table) == 0


def test_database_integrity(demo_environment):

    demo_reset.reset_demo_database()

    with closing(
        sqlite3.connect(demo_environment)
    ) as conn:

        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def test_preparation_failure_preserves_active(
    demo_environment,
    monkeypatch,
):

    demo_reset.reset_demo_database()

    original = demo_environment.read_bytes()

    def fail_preparation(destination):

        destination.write_bytes(b"incomplete")

        raise demo_reset.DemoResetError(
            "Simulated preparation failure"
        )

    monkeypatch.setattr(
        demo_reset,
        "prepare_demo_database",
        fail_preparation,
    )

    with pytest.raises(demo_reset.DemoResetError):

        demo_reset.reset_demo_database()

    assert demo_environment.read_bytes() == original

    assert not list(
        demo_environment.parent.glob("prepared-*.db")
    )


def test_key_preservation_failure_preserves_active(
    demo_environment,
    monkeypatch,
):

    demo_reset.reset_demo_database()

    original = demo_environment.read_bytes()

    def fail_preservation(source, destination):

        raise demo_reset.DemoResetError(
            "Simulated key preservation failure"
        )

    monkeypatch.setattr(
        demo_reset,
        "preserve_demo_keys",
        fail_preservation,
    )

    with pytest.raises(demo_reset.DemoResetError):

        demo_reset.reset_demo_database()

    assert demo_environment.read_bytes() == original


@pytest.mark.parametrize(
    "suffix",
    ["-wal", "-shm", "-journal"],
)
def test_sidecar_files_refused(
    demo_environment,
    suffix,
):

    sidecar = Path(str(demo_environment) + suffix)

    sidecar.touch()

    with pytest.raises(demo_reset.DemoResetError):

        demo_reset.reset_demo_database()

    assert not demo_environment.exists()
    assert sidecar.exists()


def test_invalid_new_keys_value(demo_environment):

    with pytest.raises(demo_reset.DemoResetError):

        demo_reset.reset_demo_database(
            new_keys="yes",
        )

    assert not demo_environment.exists()


def test_redirected_demo_directory_refused(
    demo_environment,
    monkeypatch,
):

    original_resolve = Path.resolve
    directory = demo_environment.parent

    redirected = (
        directory.parent / "unexpected-directory"
    )

    def simulated_resolve(self, *args, **kwargs):

        if self == directory:
            return redirected

        return original_resolve(
            self, *args, **kwargs
        )

    monkeypatch.setattr(
        Path,
        "resolve",
        simulated_resolve,
    )

    with pytest.raises(
        demo_reset.DemoResetError,
        match="directory is redirected",
    ):
        demo_reset.reset_demo_database()

    assert not demo_environment.exists()


def test_redirected_demo_database_refused(
    demo_environment,
    monkeypatch,
):

    original_resolve = Path.resolve

    redirected = (
        demo_environment.parent / "unexpected.db"
    )

    def simulated_resolve(self, *args, **kwargs):

        if self == demo_environment:
            return redirected

        return original_resolve(
            self, *args, **kwargs
        )

    monkeypatch.setattr(
        Path,
        "resolve",
        simulated_resolve,
    )

    with pytest.raises(
        demo_reset.DemoResetError,
        match="database is redirected",
    ):
        demo_reset.reset_demo_database()

    assert not demo_environment.exists()
    assert not redirected.exists()


def test_reset_clears_populated_workflow(
    demo_environment,
):

    from request_management.app.models.request import CanonicalRequest

    from request_management.app.services.request_locking_service import (
        lock_request,
    )

    from request_management.app.services.challenge_service import (
        build_challenge,
    )

    from request_management.app.repositories.request_repository import (
        insert_request,
        get_request,
    )

    from request_management.app.repositories.challenge_repository import (
        insert_challenge,
        get_challenge,
    )

    from decisions.request_repository_adapter import (
        AuthoritativeRequestService,
    )

    demo_reset.reset_demo_database()

    original_keys = public_keys(demo_environment)

    canonical = CanonicalRequest.model_validate({
        "schemaVersion": "1.1",
        "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
        "circleId": "circle_perera",
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "channel": "email",
        "requestType": "money",
        "amountMinor": 485000,
        "currency": "USD",
        "recipientName": "Northbridge Supplies",
        "destinationAccount": "example-account",
        "description": "Reset regression test request.",
        "policyVersion": 1,
        "createdAt": clock.format_timestamp(clock.now()),
    })

    locked = lock_request(canonical)
    challenge = build_challenge(locked)

    request_id = canonical.requestId
    challenge_id = challenge.challengeId

    service = AuthoritativeRequestService()

    with database.transaction() as conn:

        insert_request(
            locked,
            connection=conn,
        )

        insert_challenge(
            challenge,
            connection=conn,
        )

        assert service.update_request_status(
            request_id=request_id,
            status="delivered",
            connection=conn,
        ) is True

    assert row_count(demo_environment, "requests") == 1
    assert row_count(demo_environment, "challenges") == 1

    result = demo_reset.reset_demo_database()

    assert result["keysPreserved"] is True
    assert result["backupPath"] is not None

    backup = Path(result["backupPath"])

    assert row_count(demo_environment, "requests") == 0
    assert row_count(demo_environment, "challenges") == 0

    assert get_request(request_id) is None
    assert get_challenge(challenge_id) is None

    assert row_count(backup, "requests") == 1
    assert row_count(backup, "challenges") == 1

    with closing(sqlite3.connect(backup)) as conn:

        conn.row_factory = sqlite3.Row

        previous_request = get_request(
            request_id,
            connection=conn,
        )

        previous_challenge = get_challenge(
            challenge_id,
            connection=conn,
        )

        assert previous_request["status"] == "delivered"

        assert (
            previous_request["requestHash"]
            == locked.requestHash
        )

        assert previous_challenge["state"] == "issued"

        assert (
            previous_challenge["challengeCommitment"]
            == challenge.challengeCommitment
        )

    assert public_keys(demo_environment) == original_keys
    assert public_keys(backup) == original_keys

    assert row_count(demo_environment, "users") == 4
    assert row_count(demo_environment, "devices") == 5
    assert row_count(demo_environment, "circle_members") == 4


# --------------------------------------------------
# Credential registry reset integration
# --------------------------------------------------

from datetime import datetime, timedelta

from app import credential_registry as registry


@pytest.mark.parametrize(
    "new_keys",
    [False, True],
)
def test_reset_preserves_credential_history_in_backup(
    demo_environment,
    new_keys,
):

    demo_reset.reset_demo_database()

    member_id = "member_perera_dilini"

    first = registry.issue_credential(
        member_id=member_id,
        credential_commitment="TEST_RESET_COMMITMENT_1",
        commitment_version=1,
        expires_at=clock.now() + timedelta(hours=1),
    )

    first_time = datetime.fromisoformat(
        first["createdAt"].replace("Z", "+00:00")
    )

    clock.advance_time(2)

    second = registry.replace_credential(
        member_id=member_id,
        expected_credential_id=first["credentialId"],
        credential_commitment="TEST_RESET_COMMITMENT_2",
        commitment_version=2,
        expires_at=clock.now() + timedelta(hours=1),
    )

    second_time = datetime.fromisoformat(
        second["createdAt"].replace("Z", "+00:00")
    )

    original_history = (
        registry.get_member_credential_history(
            member_id
        )
    )

    assert len(original_history) == 2
    assert original_history[0]["status"] == "REVOKED"
    assert original_history[1]["status"] == "ACTIVE"

    original_keys = public_keys(demo_environment)

    result = demo_reset.reset_demo_database(
        new_keys=new_keys,
    )

    backup = Path(result["backupPath"])

    assert backup.is_file()
    assert result["keysPreserved"] is (not new_keys)

    # Fresh demonstration must not reuse old credentials.

    assert registry.get_member_credential(
        member_id
    ) is None

    assert registry.get_member_credential_history(
        member_id
    ) == []

    assert registry.get_credential_by_id(
        first["credentialId"]
    ) is None

    assert registry.get_credential_by_id(
        second["credentialId"]
    ) is None

    with closing(database.get_connection()) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM member_credentials"
        ).fetchone()[0] == 0

        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

    # Historical records remain in the original backup.

    with closing(
        sqlite3.connect(
            backup.as_uri() + "?mode=ro",
            uri=True,
        )
    ) as conn:

        conn.row_factory = sqlite3.Row

        conn.execute("BEGIN")

        saved_history = (
            registry.get_member_credential_history(
                member_id,
                connection=conn,
            )
        )

        assert saved_history == original_history

        assert registry.is_credential_valid_at(
            first["credentialId"],
            first_time,
            connection=conn,
        )

        assert not registry.is_credential_valid_at(
            first["credentialId"],
            second_time,
            connection=conn,
        )

        assert registry.is_credential_valid_at(
            second["credentialId"],
            second_time,
            connection=conn,
        )

        historical = registry.get_member_credential_at(
            member_id,
            first_time,
            connection=conn,
        )

        assert historical["credentialId"] == (
            first["credentialId"]
        )

        assert conn.in_transaction

        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

    assert public_keys(backup) == original_keys

    current_keys = public_keys(demo_environment)

    if new_keys:

        assert set(current_keys) == set(original_keys)

        assert all(
            current_keys[device_id]
            != original_keys[device_id]
            for device_id in original_keys
        )

    else:

        assert current_keys == original_keys


def test_fresh_reset_can_issue_new_credential(
    demo_environment,
):

    demo_reset.reset_demo_database()

    member_id = "member_perera_dilini"

    first = registry.issue_credential(
        member_id=member_id,
        credential_commitment="TEST_OLD_LIFECYCLE",
        commitment_version=1,
        expires_at=clock.now() + timedelta(hours=1),
    )

    demo_reset.reset_demo_database()

    second = registry.issue_credential(
        member_id=member_id,
        credential_commitment="TEST_NEW_LIFECYCLE",
        commitment_version=1,
        expires_at=clock.now() + timedelta(hours=1),
    )

    assert second["credentialId"] != (
        first["credentialId"]
    )

    assert second["credentialVersion"] == 1
    assert second["status"] == "ACTIVE"

    assert registry.get_credential_by_id(
        first["credentialId"]
    ) is None

    assert registry.get_member_credential_history(
        member_id
    ) == [second]


# --------------------------------------------------
# Actual signature verification across demo resets
# --------------------------------------------------

from app.device_signing import sign_as_device
from shared.signatures import verify_signature


@pytest.mark.parametrize(
    "new_keys",
    [False, True],
)
def test_actual_signature_verification_across_reset(
    demo_environment,
    new_keys,
):

    demo_reset.reset_demo_database()

    device_id = "device_mum_02"

    clock.advance_time(2)

    signed_at = clock.now().replace(
        microsecond=0
    )

    # Isolated signing test payload, not accepted workflow evidence.
    payload = {
        "deviceId": device_id,
        "purpose": "RESET_SIGNATURE_TEST",
        "signedAt": clock.format_timestamp(
            signed_at
        ),
    }

    signature = sign_as_device(
        authenticated_user_id="mum",
        device_id=device_id,
        circle_id="circle_perera",
        payload=payload,
    )

    original_key = (
        device_registry.get_device_public_key(
            device_id
        )
    )

    assert verify_signature(
        payload,
        signature,
        original_key,
    )

    assert device_registry.is_device_trusted_at(
        device_id,
        signed_at,
    )

    clock.advance_time(2)

    assert device_registry.mark_device_compromised(
        device_id,
        "mum",
    )

    compromised_device = (
        device_registry.get_device_by_id(
            device_id
        )
    )

    assert compromised_device["compromisedAt"] is not None

    compromised_at = clock.parse_internal_timestamp(
        compromised_device["compromisedAt"]
    )

    # Compromise must not retroactively break the signature.

    assert verify_signature(
        payload,
        signature,
        device_registry.get_device_public_key(
            device_id
        ),
    )

    assert device_registry.is_device_trusted_at(
        device_id,
        signed_at,
    )

    assert not device_registry.is_device_trusted_now(
        device_id
    )

    with pytest.raises(PermissionError):

        sign_as_device(
            authenticated_user_id="mum",
            device_id=device_id,
            circle_id="circle_perera",
            payload=payload,
        )

    original_history = (
        device_registry.get_device_trust_history(
            device_id
        )
    )

    result = demo_reset.reset_demo_database(
        new_keys=new_keys,
    )

    current_key = (
        device_registry.get_device_public_key(
            device_id
        )
    )

    # Old signature matches the new database key only
    # when the original signing key has been preserved.

    assert verify_signature(
        payload,
        signature,
        current_key,
    ) == (not new_keys)

    assert device_registry.is_device_trusted_now(
        device_id
    )

    # The fresh demo must support valid new signing.

    fresh_payload = {
        "deviceId": device_id,
        "purpose": "FRESH_DEMO_SIGNATURE_TEST",
        "signedAt": clock.format_timestamp(
            clock.now()
        ),
    }

    fresh_signature = sign_as_device(
        authenticated_user_id="mum",
        device_id=device_id,
        circle_id="circle_perera",
        payload=fresh_payload,
    )

    assert verify_signature(
        fresh_payload,
        fresh_signature,
        current_key,
    )

    # The original database backup retains the key and
    # trust history belonging to the original lifecycle.

    backup = Path(result["backupPath"])

    with closing(
        sqlite3.connect(
            backup.as_uri() + "?mode=ro",
            uri=True,
        )
    ) as conn:

        conn.row_factory = sqlite3.Row

        conn.execute("BEGIN")

        backup_key = (
            device_registry.get_device_public_key(
                device_id,
                connection=conn,
            )
        )

        assert verify_signature(
            payload,
            signature,
            backup_key,
        )

        assert device_registry.is_device_trusted_at(
            device_id,
            signed_at,
            connection=conn,
        )

        assert not device_registry.is_device_trusted_at(
            device_id,
            compromised_at,
            connection=conn,
        )

        assert (
            device_registry.get_device_trust_history(
                device_id,
                connection=conn,
            )
            == original_history
        )

        assert conn.in_transaction

        # Modified payload must fail signature verification.

        modified = dict(
            payload,
            purpose="MODIFIED_TEST_PAYLOAD",
        )

        assert not verify_signature(
            modified,
            signature,
            backup_key,
        )


# --------------------------------------------------
# Clock-state recovery during offline reset failures
# --------------------------------------------------

from datetime import timezone


@pytest.fixture
def fixed_reset_clock(monkeypatch):

    instant = datetime(
        2026, 12, 1, 12, 0, 0,
        tzinfo=timezone.utc,
    )

    monkeypatch.setattr(
        clock,
        "real_now",
        lambda: instant,
    )

    clock.reset_time()

    try:
        yield instant

    finally:
        clock.reset_time()


def test_clock_restored_after_preparation_failure(
    demo_environment,
    fixed_reset_clock,
    monkeypatch,
):

    from app import integrated_database

    demo_reset.reset_demo_database()

    clock.advance_time(600)

    original_time = clock.now()

    original_database = (
        demo_environment.read_bytes()
    )

    destination = (
        demo_environment.parent
        / "standalone-preparation-test.db"
    )

    def fail_initialization():

        assert clock.now() == fixed_reset_clock

        raise RuntimeError(
            "Injected initialization failure"
        )

    monkeypatch.setattr(
        integrated_database,
        "initialize_integrated_database",
        fail_initialization,
    )

    with pytest.raises(
        RuntimeError,
        match="Injected initialization failure",
    ):

        demo_reset.prepare_demo_database(
            destination
        )

    assert clock.now() == original_time

    assert (
        database.DATABASE_PATH
        == demo_environment
    )

    assert (
        demo_environment.read_bytes()
        == original_database
    )


def test_clock_restored_after_reset_preparation_failure(
    demo_environment,
    fixed_reset_clock,
    monkeypatch,
):

    demo_reset.reset_demo_database()

    clock.advance_time(600)

    original_time = clock.now()

    original_database = (
        demo_environment.read_bytes()
    )

    def fail_preparation(destination):

        clock.reset_time()

        destination.write_bytes(
            b"incomplete test preparation"
        )

        raise demo_reset.DemoResetError(
            "Injected preparation failure"
        )

    monkeypatch.setattr(
        demo_reset,
        "prepare_demo_database",
        fail_preparation,
    )

    with pytest.raises(
        demo_reset.DemoResetError,
        match="Injected preparation failure",
    ):

        demo_reset.reset_demo_database()

    assert clock.now() == original_time

    assert (
        demo_environment.read_bytes()
        == original_database
    )

    assert not list(
        demo_environment.parent.glob(
            "prepared-*.db"
        )
    )


def test_clock_restored_after_key_preservation_failure(
    demo_environment,
    fixed_reset_clock,
    monkeypatch,
):

    demo_reset.reset_demo_database()

    clock.advance_time(300)

    original_time = clock.now()

    original_database = (
        demo_environment.read_bytes()
    )

    def fail_preservation(source, destination):

        assert clock.now() == fixed_reset_clock

        raise demo_reset.DemoResetError(
            "Injected key preservation failure"
        )

    monkeypatch.setattr(
        demo_reset,
        "preserve_demo_keys",
        fail_preservation,
    )

    with pytest.raises(
        demo_reset.DemoResetError,
        match="Injected key preservation failure",
    ):

        demo_reset.reset_demo_database()

    assert clock.now() == original_time

    assert (
        demo_environment.read_bytes()
        == original_database
    )


def test_clock_restored_after_database_activation_failure(
    demo_environment,
    fixed_reset_clock,
    monkeypatch,
):

    demo_reset.reset_demo_database()

    clock.advance_time(600)

    original_time = clock.now()

    original_database = (
        demo_environment.read_bytes()
    )

    def fail_activation(source, destination):

        assert clock.now() == fixed_reset_clock

        raise OSError(
            "Injected database activation failure"
        )

    monkeypatch.setattr(
        demo_reset.os,
        "replace",
        fail_activation,
    )

    with pytest.raises(
        OSError,
        match="Injected database activation failure",
    ):

        demo_reset.reset_demo_database()

    assert clock.now() == original_time

    assert (
        demo_environment.read_bytes()
        == original_database
    )

    assert not list(
        demo_environment.parent.glob(
            "prepared-*.db"
        )
    )


def test_successful_reset_clears_clock_offset(
    demo_environment,
    fixed_reset_clock,
):

    demo_reset.reset_demo_database()

    clock.advance_time(600)

    assert clock.now() == (
        fixed_reset_clock
        + timedelta(seconds=600)
    )

    result = demo_reset.reset_demo_database()

    assert result["keysPreserved"] is True

    assert clock.now() == fixed_reset_clock


# --------------------------------------------------
# Concurrent offline reset safeguards
# --------------------------------------------------

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import subprocess
import sys


def test_concurrent_reset_is_refused(
    demo_environment,
    monkeypatch,
):

    active = demo_environment

    entered = Event()

    release = Event()

    original_prepare = (
        demo_reset.prepare_demo_database
    )

    def delayed_prepare(destination):

        entered.set()

        if not release.wait(timeout=10):

            raise RuntimeError(
                "Test coordination timed out."
            )

        return original_prepare(destination)

    monkeypatch.setattr(
        demo_reset,
        "prepare_demo_database",
        delayed_prepare,
    )

    lock_path = active.parent / "demo-reset.lock"

    with ThreadPoolExecutor(
        max_workers=1
    ) as executor:

        first = executor.submit(
            demo_reset.reset_demo_database
        )

        try:

            assert entered.wait(timeout=5)

            assert lock_path.exists()

            with pytest.raises(
                demo_reset.DemoResetError,
                match="already in progress",
            ):

                demo_reset.reset_demo_database()

            assert lock_path.exists()

        finally:

            release.set()

        result = first.result(timeout=20)

    assert result["simulated"] is True

    assert active.exists()

    assert not lock_path.exists()


def test_existing_reset_lock_is_preserved(
    demo_environment,
):

    active = demo_environment

    lock_path = active.parent / "demo-reset.lock"

    lock_path.write_text(
        "existing-operation",
        encoding="utf-8",
    )

    try:

        with pytest.raises(
            demo_reset.DemoResetError,
            match="reset may be in progress",
        ):

            demo_reset.reset_demo_database()

        assert lock_path.read_text(
            encoding="utf-8"
        ) == "existing-operation"

        assert not active.exists()

        assert not list(
            active.parent.glob("prepared-*.db")
        )

    finally:

        lock_path.unlink()


def test_reset_lock_released_after_failure(
    demo_environment,
    monkeypatch,
):

    active = demo_environment

    lock_path = active.parent / "demo-reset.lock"

    original_prepare = (
        demo_reset.prepare_demo_database
    )

    def failed_prepare(destination):

        assert lock_path.exists()

        raise RuntimeError(
            "Simulated preparation failure"
        )

    monkeypatch.setattr(
        demo_reset,
        "prepare_demo_database",
        failed_prepare,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated preparation failure",
    ):

        demo_reset.reset_demo_database()

    assert not lock_path.exists()

    assert not active.exists()

    monkeypatch.setattr(
        demo_reset,
        "prepare_demo_database",
        original_prepare,
    )

    result = demo_reset.reset_demo_database()

    assert result["simulated"] is True

    assert active.exists()

    assert not lock_path.exists()


def test_separate_process_reset_is_refused(
    demo_environment,
):

    active = demo_environment

    lock_path = active.parent / "demo-reset.lock"

    script = """
import sys
from pathlib import Path

from app import database
from app import demo_reset

active = Path(sys.argv[1])

database.BASE_DIR = active.parent.parent
database.DATABASE_PATH = active

try:
    demo_reset.reset_demo_database()

except demo_reset.DemoResetError as exc:

    if "reset may be in progress" not in str(exc):
        raise

    print("PASS: Competing process refused.")

else:
    raise AssertionError(
        "Concurrent process reset was accepted."
    )
"""

    with demo_reset._exclusive_reset():

        assert lock_path.exists()

        result = subprocess.run(
            [
                sys.executable,
                "-c",
                script,
                str(active),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )

        assert result.returncode == 0, (
            result.stderr
        )

        assert (
            "PASS: Competing process refused."
            in result.stdout
        )

        assert lock_path.exists()

        assert not active.exists()

    assert not lock_path.exists()


def test_sequential_resets_remain_available(
    demo_environment,
):

    active = demo_environment

    lock_path = active.parent / "demo-reset.lock"

    first = demo_reset.reset_demo_database()

    assert first["simulated"] is True

    assert not lock_path.exists()

    second = demo_reset.reset_demo_database()

    assert second["keysPreserved"] is True

    assert second["backupPath"] is not None

    assert Path(
        second["backupPath"]
    ).exists()

    assert active.exists()

    assert not lock_path.exists()

    with closing(
        sqlite3.connect(active)
    ) as conn:

        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        assert not conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()
