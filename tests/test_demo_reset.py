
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

    from backend.app.models.request import CanonicalRequest

    from backend.app.services.request_locking_service import (
        lock_request,
    )

    from backend.app.services.challenge_service import (
        build_challenge,
    )

    from backend.app.repositories.request_repository import (
        insert_request,
        get_request,
    )

    from backend.app.repositories.challenge_repository import (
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

