
import secrets

import pytest

from fastapi.testclient import TestClient

from app import database
from app import credential_registry

from app.account_integration import build_onboarding_hooks
from app.onboarding_hooks import CredentialProvisioningUnavailable
from app.integrated_database import initialize_integrated_database

from policy.midnight.witness_store import (
    WitnessStore,
    initialize_witness_tables,
)

from policy.services.credential_provisioning import (
    CredentialProvisioning,
)

from policy.repositories.policy_repository import (
    get_current_policy,
)

from policy.services import eligibility_service

from main import create_integrated_app

from tests.test_consolidated_account_http import (
    register_and_login,
    register_device,
)


@pytest.fixture
def onboarding_runtime(tmp_path, monkeypatch):
    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "credential-onboarding.sqlite3",
    )

    initialize_integrated_database()

    with database.transaction() as connection:
        initialize_witness_tables(connection)

    key = secrets.token_bytes(32)
    store = WitnessStore(key)
    provisioner = CredentialProvisioning(store)

    return store, provisioner


def build_application(callback):
    hooks = build_onboarding_hooks(
        provision_credential=callback,
    )

    return create_integrated_app(
        policy_service=eligibility_service,
        enable_account_corroboration=True,
        onboarding_hooks=hooks,
    )


def create_circle(client):
    original_headers = register_and_login(client)

    device = register_device(
        client,
        original_headers,
    )

    headers = {
        "Authorization": "Bearer " + device["accessToken"],
    }

    response = client.post(
        "/api/circles",
        headers=headers,
        json={
            "circleName": "Synthetic Integration Circle",
            "description": "Authoritative onboarding test",
        },
    )

    return response, headers


def count(connection, table):
    return connection.execute(
        "SELECT COUNT(*) FROM " + table
    ).fetchone()[0]


def assert_integrity(connection):
    assert connection.execute(
        "PRAGMA foreign_key_check"
    ).fetchall() == []


def test_actual_circle_policy_and_encrypted_credential(
    onboarding_runtime,
):
    store, provisioner = onboarding_runtime

    application = build_application(
        provisioner.provision,
    )

    with TestClient(application) as client:
        response, headers = create_circle(client)

        assert response.status_code == 201
        assert response.headers["cache-control"] == "no-store"

        result = response.json()

        circle_id = result["circle"]["circleId"]
        member_id = result["membership"]["memberId"]

        assert result["membership"]["status"] == "ACTIVE"
        assert "MEMBER" in result["membership"]["roles"]
        assert "CIRCLE_ADMIN" in result["membership"]["roles"]

        assert (
            "CORROBORATE_REQUEST"
            in result["membership"]["permissions"]
        )

        circle = client.get(
            "/api/circles/" + circle_id,
            headers=headers,
        )

        assert circle.status_code == 200

    with database.transaction() as connection:
        policy = get_current_policy(
            connection,
            circle_id,
        )

        assert policy is not None
        assert policy.policy_version == 1
        assert policy.required_role == "MEMBER"
        assert policy.required_permission == "CORROBORATE_REQUEST"

        record = credential_registry.get_member_credential(
            member_id,
            connection=connection,
        )

        assert record is not None
        assert record["memberId"] == member_id
        assert record["commitmentVersion"] == 1
        assert record["credentialVersion"] == 1

        assert len(record["credentialCommitment"]) == 64

        secret = store.load(
            connection,
            record,
        )

        assert isinstance(secret, bytes)
        assert len(secret) == 32

        row = connection.execute(
            "SELECT nonce, ciphertext FROM midnight_witnesses "
            "WHERE credential_id = ?",
            (record["credentialId"],),
        ).fetchone()

        assert row is not None
        assert len(row[0]) == 12
        assert len(row[1]) == 48
        assert secret not in row[1]

        assert count(connection, "circles") == 1
        assert count(connection, "policy_snapshots") == 1
        assert count(connection, "policy_audit") == 1
        assert count(connection, "member_credentials") == 1
        assert count(connection, "midnight_witnesses") == 1

        assert_integrity(connection)

    initialize_integrated_database()

    with database.transaction() as connection:
        recovered = credential_registry.get_member_credential(
            member_id,
            connection=connection,
        )

        assert recovered == record
        assert store.load(connection, recovered) == secret

        assert count(connection, "policy_snapshots") == 1
        assert count(connection, "midnight_witnesses") == 1

        assert_integrity(connection)


def test_actual_credential_provisioning_is_idempotent(
    onboarding_runtime,
):
    store, provisioner = onboarding_runtime

    calls = []

    def provision(*, connection, member_id, expires_at):
        first = provisioner.provision(
            connection=connection,
            member_id=member_id,
            expires_at=expires_at,
        )

        second = provisioner.provision(
            connection=connection,
            member_id=member_id,
            expires_at=expires_at,
        )

        assert first == second
        assert connection.in_transaction

        calls.append(first["credentialId"])

    application = build_application(provision)

    with TestClient(application) as client:
        response, _ = create_circle(client)

        assert response.status_code == 201

    assert len(calls) == 1

    with database.transaction() as connection:
        assert count(connection, "member_credentials") == 1
        assert count(connection, "midnight_witnesses") == 1

        assert_integrity(connection)


def test_recoverable_provisioning_failure_rolls_back_only_credential(
    onboarding_runtime,
):
    store, provisioner = onboarding_runtime

    def provision(*, connection, member_id, expires_at):
        provisioner.provision(
            connection=connection,
            member_id=member_id,
            expires_at=expires_at,
        )

        assert count(connection, "member_credentials") == 1
        assert count(connection, "midnight_witnesses") == 1

        raise CredentialProvisioningUnavailable(
            "Controlled recoverable failure"
        )

    application = build_application(provision)

    with TestClient(application) as client:
        response, _ = create_circle(client)

        assert response.status_code == 201

        result = response.json()

        assert result["membership"]["status"] == "ACTIVE"

    with database.transaction() as connection:
        assert count(connection, "circles") == 1
        assert count(connection, "policy_snapshots") == 1
        assert count(connection, "policy_audit") == 1

        assert count(connection, "member_credentials") == 0
        assert count(connection, "midnight_witnesses") == 0

        assert_integrity(connection)


def test_unexpected_provisioning_failure_rolls_back_circle(
    onboarding_runtime,
):
    store, provisioner = onboarding_runtime

    def provision(*, connection, member_id, expires_at):
        provisioner.provision(
            connection=connection,
            member_id=member_id,
            expires_at=expires_at,
        )

        raise RuntimeError(
            "Controlled unexpected provisioning failure"
        )

    application = build_application(provision)

    with TestClient(
        application,
        raise_server_exceptions=False,
    ) as client:
        response, _ = create_circle(client)

        assert response.status_code in (500, 503)

        assert (
            "Controlled unexpected provisioning failure"
            not in response.text
        )

    with database.transaction() as connection:
        for table in (
            "circles",
            "circle_members",
            "policy_snapshots",
            "policy_audit",
            "member_credentials",
            "midnight_witnesses",
        ):
            assert count(connection, table) == 0

        assert count(connection, "users") == 1
        assert count(connection, "devices") == 1

        assert_integrity(connection)


@pytest.mark.parametrize("membership_decision", ["APPROVE", "REJECT"])
def test_consolidated_invited_member_credential_lifecycle(
    onboarding_runtime,
    monkeypatch,
    membership_decision,
):
    from datetime import timedelta

    from app import clock

    from tests.test_circle_api import (
        new_device,
        create_circle as create_family_circle,
        issue_invitation,
        accept_invitation,
        decide_application,
        status,
        headers,
    )

    store, provisioner = onboarding_runtime

    current = [clock.now()]

    def advance():
        current[0] += timedelta(seconds=10)

    monkeypatch.setattr(
        clock,
        "now",
        lambda: current[0],
    )

    provisioned = []

    def provision(*, connection, member_id, expires_at):
        record = provisioner.provision(
            connection=connection,
            member_id=member_id,
            expires_at=expires_at,
        )

        provisioned.append(member_id)

        return record

    application = build_application(provision)

    with TestClient(application) as http:
        admin = new_device(
            http,
            "integration-admin@example.test",
        )

        result = create_family_circle(
            http,
            advance,
            admin,
        )

        circle_id = result["circle"]["circleId"]
        admin_member_id = result["membership"]["memberId"]

        assert provisioned == [admin_member_id]

        invitation = issue_invitation(
            http,
            admin,
            circle_id,
        )

        applicant = new_device(
            http,
            "integration-applicant@example.test",
        )

        advance()

        membership_application = accept_invitation(
            http,
            applicant,
            invitation,
        )

        assert status(
            http,
            applicant,
        )["state"] == "MEMBERSHIP_PENDING"

        with database.transaction() as connection:
            assert count(connection, "member_credentials") == 1
            assert count(connection, "midnight_witnesses") == 1
            assert count(connection, "policy_snapshots") == 1

        environment = (
            http,
            advance,
            admin,
            result,
            applicant,
            membership_application,
            invitation,
        )

        advance()

        decision = decide_application(
            environment,
            decision=membership_decision,
        )

        assert decision.status_code == 200

        if membership_decision == "REJECT":
            assert status(
                http,
                applicant,
            )["state"] == "MEMBERSHIP_REJECTED"

            assert provisioned == [admin_member_id]

            with database.transaction() as connection:
                assert count(connection, "member_credentials") == 1
                assert count(connection, "midnight_witnesses") == 1
                assert count(connection, "policy_snapshots") == 1
                assert_integrity(connection)

            return

        membership = decision.json()["membership"]
        member_id = membership["memberId"]

        assert member_id != admin_member_id
        assert membership["status"] == "ACTIVE"
        assert "MEMBER" in membership["roles"]
        assert "CORROBORATE_REQUEST" in membership["permissions"]

        assert provisioned == [
            admin_member_id,
            member_id,
        ]

        current_status = status(http, applicant)

        assert current_status["state"] == "DEVICE_APPROVAL_REQUIRED"
        assert current_status["verificationAccessGranted"] is False

        with database.transaction() as connection:
            admin_credential = credential_registry.get_member_credential(
                admin_member_id,
                connection=connection,
            )

            member_credential = credential_registry.get_member_credential(
                member_id,
                connection=connection,
            )

            assert admin_credential is not None
            assert member_credential is not None

            assert (
                admin_credential["credentialId"]
                != member_credential["credentialId"]
            )

            assert (
                admin_credential["credentialCommitment"]
                != member_credential["credentialCommitment"]
            )

            admin_secret = store.load(
                connection,
                admin_credential,
            )

            member_secret = store.load(
                connection,
                member_credential,
            )

            assert len(admin_secret) == 32
            assert len(member_secret) == 32
            assert admin_secret != member_secret

            assert count(connection, "member_credentials") == 2
            assert count(connection, "midnight_witnesses") == 2
            assert count(connection, "policy_snapshots") == 1

            assert_integrity(connection)

        denied = http.get(
            f"/api/circles/{circle_id}",
            headers=headers(applicant["accessToken"]),
        )

        assert denied.status_code == 403

        advance()

        pending = http.post(
            f"/api/circles/{circle_id}/devices/approval-request",
            headers=headers(applicant["accessToken"]),
        )

        assert pending.status_code == 200

        advance()

        device_id = applicant["deviceId"]

        approved = http.post(
            f"/api/circles/{circle_id}/devices/"
            f"{device_id}/approval-decision",
            headers=headers(admin["accessToken"]),
            json={
                "decision": "APPROVE",
                "expectedUpdatedAt": pending.json()["updatedAt"],
            },
        )

        assert approved.status_code == 200

        ready = status(http, applicant)

        assert ready["state"] == "VERIFICATION_READY"
        assert ready["verificationAccessGranted"] is True

        directory = http.get(
            f"/api/circles/{circle_id}",
            headers=headers(applicant["accessToken"]),
        )

        assert directory.status_code == 200
        assert len(directory.json()["members"]) == 2

        duplicate = decide_application(environment)

        assert duplicate.status_code == 409

        assert provisioned == [
            admin_member_id,
            member_id,
        ]

    initialize_integrated_database()

    with database.transaction() as connection:
        recovered = credential_registry.get_member_credential(
            member_id,
            connection=connection,
        )

        assert recovered == member_credential
        assert store.load(connection, recovered) == member_secret

        assert count(connection, "member_credentials") == 2
        assert count(connection, "midnight_witnesses") == 2
        assert count(connection, "policy_snapshots") == 1

        assert_integrity(connection)
