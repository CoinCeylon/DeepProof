"""Genuine consolidated account-to-corroboration integration."""

import os
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app import database, clock, credential_registry
from app import corroboration_service
from app.corroboration_store import get_verified_corroborations
from app.request_creation_integration import (
    build_request_creation_dependencies,
)

from main import create_consolidated_midnight_app

from policy.midnight.key_manager import initialize_key

from request_management.app.repositories.request_repository import get_request
from request_management.app.repositories.challenge_repository import (
    get_challenge_for_request,
)

from tests.test_circle_api import (
    new_device,
    create_circle,
    issue_invitation,
    accept_invitation,
    decide_application,
    headers,
    status,
)


def test_genuine_account_request_corroboration(
    tmp_path,
    monkeypatch,
):
    db_path = tmp_path / "genuine-integrated.db"

    assert not db_path.exists()

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        db_path,
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    current = [clock.now().replace(microsecond=0)]

    monkeypatch.setattr(
        clock,
        "now",
        lambda: current[0],
    )

    monkeypatch.setattr(
        clock,
        "real_now",
        lambda: current[0],
    )

    monkeypatch.setattr(
        corroboration_service,
        "now",
        lambda: clock.now(),
    )

    def advance(seconds=10):
        current[0] += timedelta(seconds=seconds)
        return current[0]

    protected = tmp_path / "protected"
    protected.mkdir(mode=0o700)

    key = protected / "witness.key"
    initialize_key(key)

    root = Path(os.environ["DEEPPROOF_MIDNIGHT_ROOT"])

    dependencies = build_request_creation_dependencies(
        allowed_request_types={"money"},
        supported_currencies={"LKR"},
        recipient_required_types={"money"},
    )

    application = create_consolidated_midnight_app(
        runtime_root=root,
        witness_key_path=key,
        request_creation_dependencies=dependencies,
    )

    with TestClient(application) as client:

        requester = new_device(
            client,
            "genuine-requester@example.test",
        )

        created = create_circle(
            client,
            advance,
            requester,
        )

        circle_id = created["circle"]["circleId"]

        requester_headers = headers(
            requester["accessToken"]
        )

        def join(email):
            advance()

            actor = new_device(client, email)

            invitation = issue_invitation(
                client,
                requester,
                circle_id,
            )

            advance()

            pending = accept_invitation(
                client,
                actor,
                invitation,
            )

            advance()

            approval = decide_application(
                (
                    client,
                    advance,
                    requester,
                    created,
                    actor,
                    pending,
                    invitation,
                )
            )

            assert approval.status_code == 200, approval.text

            member = approval.json()["membership"]

            actor_headers = headers(actor["accessToken"])

            advance()

            device_pending = client.post(
                f"/api/circles/{circle_id}/devices/approval-request",
                headers=actor_headers,
            )

            assert device_pending.status_code == 200, (
                device_pending.text
            )

            advance()

            device_approval = client.post(
                f"/api/circles/{circle_id}/devices/"
                f"{actor['deviceId']}/approval-decision",
                headers=requester_headers,
                json={
                    "decision": "APPROVE",
                    "expectedUpdatedAt": (
                        device_pending.json()["updatedAt"]
                    ),
                },
            )

            assert device_approval.status_code == 200, (
                device_approval.text
            )

            assert status(client, actor)["state"] == (
                "VERIFICATION_READY"
            )

            return actor, member

        sender, sender_member = join(
            "genuine-sender@example.test"
        )

        corroborator, corroborator_member = join(
            "genuine-corroborator@example.test"
        )

        corroborator_headers = headers(
            corroborator["accessToken"]
        )

        with database.transaction() as conn:
            assert conn.execute(
                "SELECT COUNT(*) FROM member_credentials"
            ).fetchone()[0] == 3

            assert conn.execute(
                "SELECT COUNT(*) FROM midnight_witnesses"
            ).fetchone()[0] == 3

            credential = credential_registry.get_member_credential(
                corroborator_member["memberId"],
                connection=conn,
            )

            assert credential is not None

            assert conn.execute(
                "PRAGMA foreign_key_check"
            ).fetchall() == []

        print("PASS: Actual onboarding and credential provisioning")

        advance()

        creation = client.post(
            "/api/requests",
            headers=requester_headers,
            json={
                "circleId": circle_id,
                "expectedSenderId": sender_member["userId"],
                "channel": "text",
                "requestType": "money",
                "description": "Synthetic genuine integration",
                "amountMinor": 10000,
                "currency": "LKR",
                "recipientName": "Synthetic recipient",
                "destinationAccount": "TEST-ACCOUNT-001",
            },
        )

        assert creation.status_code == 201, creation.text

        result = creation.json()
        request_id = result["requestId"]

        with database.transaction() as conn:
            request = get_request(
                request_id,
                connection=conn,
            )

            challenge = get_challenge_for_request(
                request_id,
                connection=conn,
            )

            assert request["status"] == "delivered"
            assert challenge["state"] == "issued"
            assert request["requestHash"] == result["requestHash"]

        print("PASS: Actual persisted request and challenge")

        proof_url = (
            f"/api/midnight/requests/{request_id}/proof"
        )

        proof_body = {"response": "SUPPORTS_REQUEST"}

        locked = client.post(
            proof_url,
            headers=corroborator_headers,
            json=proof_body,
        )

        assert locked.status_code == 403, locked.text

        assert locked.json()["detail"]["code"] == (
            "CORROBORATION_INELIGIBLE"
        )

        print("PASS: Premature proof generation rejected")

        advance(301)

        ready = client.get(
            f"/api/midnight/credentials/{circle_id}/status",
            headers=corroborator_headers,
        )

        assert ready.status_code == 200, ready.text
        assert ready.json()["ready"] is True

        generated = client.post(
            proof_url,
            headers=corroborator_headers,
            json=proof_body,
        )

        assert generated.status_code == 200, generated.text
        assert generated.headers["Cache-Control"] == "no-store"

        proof = generated.json()

        assert set(proof) == {
            "proof",
            "circle_id",
            "action",
            "request_id",
            "request_hash",
            "challenge_id",
            "challenge_commitment",
            "policy_version",
            "response",
        }

        assert proof["circle_id"] == circle_id
        assert proof["request_id"] == request_id
        assert proof["request_hash"] == request["requestHash"]
        assert proof["challenge_id"] == challenge["challengeId"]

        assert proof["challenge_commitment"] == (
            challenge["challengeCommitment"]
        )

        assert proof["policy_version"] == request["policyVersion"]
        assert proof["action"] == "CORROBORATE"
        assert proof["response"] == "SUPPORTS_REQUEST"
        assert proof["proof"]

        print("PASS: Genuine Midnight HTTP proof generated")

        advance()

        submission_headers = {
            **corroborator_headers,
            "Idempotency-Key": "genuine-integration-test-0001",
        }

        submission_body = {
            "response": "SUPPORTS_REQUEST",
            "proof": proof,
        }

        acceptance_url = (
            f"/api/requests/{request_id}/corroborations"
        )

        accepted = client.post(
            acceptance_url,
            headers=submission_headers,
            json=submission_body,
        )

        assert accepted.status_code == 200, accepted.text
        assert accepted.headers["Cache-Control"] == "no-store"

        with database.transaction() as conn:
            evidence = get_verified_corroborations(
                request_id,
                connection=conn,
            )

            assert len(evidence) == 1

            assert evidence[0]["verified"] is True
            assert evidence[0]["eligible"] is True

            signed = evidence[0]["signedPayload"]

            assert signed["requestId"] == request_id

            assert signed["corroboratorId"] == (
                corroborator_member["memberId"]
            )

            assert signed["decision"] == "CORROBORATED"
            assert signed["response"] == "SUPPORTS_REQUEST"

            assert conn.execute(
                "PRAGMA foreign_key_check"
            ).fetchall() == []

        print("PASS: Genuine proof accepted by P3")

        advance()

        retry = client.post(
            acceptance_url,
            headers=submission_headers,
            json=submission_body,
        )

        assert retry.status_code == 200, retry.text
        assert retry.json() == accepted.json()

        with database.transaction() as conn:
            after = get_verified_corroborations(
                request_id,
                connection=conn,
            )

            assert after == evidence

            assert conn.execute(
                "PRAGMA foreign_key_check"
            ).fetchall() == []

        print("PASS: Durable retry without duplicate evidence")
        print("PASS: Genuine consolidated end-to-end integration")
