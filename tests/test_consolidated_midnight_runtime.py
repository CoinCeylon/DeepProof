import os
from pathlib import Path

import pytest

from fastapi.testclient import TestClient

from app import database, clock, credential_registry
from app.midnight_integration import initialize_consolidated_midnight

from policy.midnight.key_manager import initialize_key
from policy.services import eligibility_service

from main import create_integrated_app

from tests.test_consolidated_account_http import (
    register_and_login,
    register_device,
)


@pytest.fixture
def consolidated_midnight(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPPROOF_DEMO_AUTH", raising=False)

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "consolidated-midnight.db",
    )

    root = Path(os.environ["DEEPPROOF_MIDNIGHT_ROOT"])

    protected = tmp_path / "protected"
    protected.mkdir(mode=0o700)

    key = protected / "witness.key"
    initialize_key(key)

    runtime, hooks = initialize_consolidated_midnight(
        runtime_root=root,
        witness_key_path=key,
    )

    application = create_integrated_app(
        policy_service=eligibility_service,
        enable_account_corroboration=True,
        onboarding_hooks=hooks,
    )

    yield runtime, application, root, key

    with database.transaction() as conn:
        assert not conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()


def create_real_circle(application):
    with TestClient(application) as client:
        headers = register_and_login(client)

        device = register_device(client, headers)

        headers = {
            "Authorization": (
                "Bearer " + device["accessToken"]
            )
        }

        result = client.post(
            "/api/circles",
            headers=headers,
            json={
                "circleName": "Midnight Integration Circle",
                "description": "Isolated integration test",
            },
        )

        assert result.status_code == 201, result.text

    with database.transaction() as conn:
        members = conn.execute(
            """
            SELECT member_id
            FROM member_credentials
            """
        ).fetchall()

        assert len(members) == 1

        return members[0][0]


def test_consolidated_runtime_initialization(
    consolidated_midnight,
):
    runtime, application, _, key = consolidated_midnight

    assert key.is_file()
    assert key.stat().st_size == 32
    assert key.stat().st_mode & 0o777 == 0o600

    assert callable(runtime.provisioning.provision)
    assert callable(runtime.proof_generation.generate)

    assert type(
        application.state.services.authentication_service
    ).__name__ == "AccountAuthenticationService"

    with database.transaction() as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        assert {
            "member_credentials",
            "midnight_witnesses",
            "stored_proofs",
            "policy_decisions",
        }.issubset(tables)


def test_actual_account_circle_provisions_witness(
    consolidated_midnight,
):
    runtime, application, _, _ = consolidated_midnight

    member_id = create_real_circle(application)

    with database.transaction() as conn:
        status = runtime.credential_status.get_status(
            connection=conn,
            member_id=member_id,
            checked_at=clock.now(),
        )

        assert status["status"] == "READY"
        assert status["ready"] is True

        rows = conn.execute(
            """
            SELECT credential_id, nonce, ciphertext
            FROM midnight_witnesses
            """
        ).fetchall()

        assert len(rows) == 1

        row = rows[0]

        assert row[0] == status["credentialId"]
        assert len(row[1]) == 12
        assert len(row[2]) == 48


def test_consolidated_runtime_preserves_credentials(
    consolidated_midnight,
):
    runtime, application, root, key = consolidated_midnight

    member_id = create_real_circle(application)

    with database.transaction() as conn:
        original = runtime.credential_status.get_status(
            connection=conn,
            member_id=member_id,
            checked_at=clock.now(),
        )

        original_witness = tuple(
            conn.execute(
                """
                SELECT credential_id, nonce, ciphertext
                FROM midnight_witnesses
                """
            ).fetchone()
        )

    original_key = key.read_bytes()

    restarted, _ = initialize_consolidated_midnight(
        runtime_root=root,
        witness_key_path=key,
    )

    assert key.read_bytes() == original_key

    with database.transaction() as conn:
        current = restarted.credential_status.get_status(
            connection=conn,
            member_id=member_id,
            checked_at=clock.now(),
        )

        assert current == original
        assert current["ready"] is True

        current_witness = tuple(
            conn.execute(
                """
                SELECT credential_id, nonce, ciphertext
                FROM midnight_witnesses
                """
            ).fetchone()
        )

        assert current_witness == original_witness


def test_consolidated_missing_key_fails_closed(
    consolidated_midnight,
):
    _, _, root, key = consolidated_midnight

    missing = key.parent / "missing.key"

    with pytest.raises(FileNotFoundError):
        initialize_consolidated_midnight(
            runtime_root=root,
            witness_key_path=missing,
        )

    assert not missing.exists()


def test_consolidated_symlink_key_rejected(
    consolidated_midnight,
):
    _, _, root, key = consolidated_midnight

    linked = key.parent / "linked.key"
    linked.symlink_to(key)

    with pytest.raises(OSError):
        initialize_consolidated_midnight(
            runtime_root=root,
            witness_key_path=linked,
        )


def test_consolidated_demo_mode_rejected(
    consolidated_midnight, monkeypatch,
):
    _, _, root, key = consolidated_midnight

    monkeypatch.setenv("DEEPPROOF_DEMO_AUTH", "1")

    with pytest.raises((RuntimeError, ValueError, PermissionError)):
        initialize_consolidated_midnight(
            runtime_root=root,
            witness_key_path=key,
        )
