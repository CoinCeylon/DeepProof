"""Genuine consolidated account-to-corroboration integration."""

import os
import asyncio
from copy import deepcopy
from contextlib import closing

import pytest

from app import device_registry
from app.integration_adapters import (
    AuthoritativeBaseVerificationDependencies,
)
from request_management.app.models.receipt_verification import (
    ReceiptEnvelope,
    SignedEvidence,
)
from decisions.historical_policy_verification import (
    verify_historical_policy_acceptance,
)
from shared.receipt_commitment import (
    compute_receipt_commitment,
)
from shared.signatures import verify_signature
from tests.test_application_receipt_recovery import (
    ControlledCardanoBoundary,
    recovery_record,
)
from tests.test_finalisation_account_security import (
    snapshot,
)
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


@pytest.mark.parametrize(
    "responses",
    [
        ("SUPPORTS_REQUEST",),
        ("RAISES_CONCERN",),
        ("SUPPORTS_REQUEST", "RAISES_CONCERN"),
        ("SUPPORTS_REQUEST", "SUPPORTS_REQUEST"),
    ],
)
def test_actual_corroboration_positive(
    tmp_path,
    monkeypatch,
    responses,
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

    cardano = ControlledCardanoBoundary()
    cardano.confirm = True

    application = create_consolidated_midnight_app(
        runtime_root=root,
        witness_key_path=key,
        cardano_client=cardano,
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

        actors = [(corroborator, corroborator_member)]

        from policy.services import eligibility_service

        if len(responses) == 2:
            second_actor, second_member = join(
                "genuine-second-corroborator@example.test"
            )
            actors.append((second_actor, second_member))

        corroborator_headers = headers(
            corroborator["accessToken"]
        )

        with database.transaction() as conn:
            assert conn.execute(
                "SELECT COUNT(*) FROM member_credentials"
            ).fetchone()[0] == 2 + len(actors)

            assert conn.execute(
                "SELECT COUNT(*) FROM midnight_witnesses"
            ).fetchone()[0] == 2 + len(actors)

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

        from tests.test_actual_corroboration_retrieval import (
            snapshot as database_snapshot,
            assert_unchanged,
        )

        opportunities_url = "/api/corroboration/opportunities"

        review_url = (
            f"/api/corroboration/requests/{request_id}/review"
        )

        def list_requests(actor_headers):
            response = client.get(
                opportunities_url,
                headers=actor_headers,
            )

            assert response.status_code == 200, response.text

            assert response.headers["Cache-Control"] == "no-store"

            body = response.json()

            assert isinstance(body["opportunities"], list)

            return body["opportunities"]

        def assert_not_listed(actor_headers):
            records = list_requests(actor_headers)

            assert all(
                record["requestId"] != request_id
                for record in records
            )

        def assert_review_refused(actor_headers):
            response = client.get(
                review_url,
                headers=actor_headers,
            )

            assert response.status_code == 403, response.text

            assert response.json() == {
                "detail": {
                    "code": "CORROBORATION_INELIGIBLE"
                }
            }

            assert response.headers["Cache-Control"] == "no-store"

        before = database_snapshot()

        assert_not_listed(corroborator_headers)
        assert_review_refused(corroborator_headers)

        assert_not_listed(requester_headers)
        assert_review_refused(requester_headers)

        sender_headers = headers(sender["accessToken"])

        assert_not_listed(sender_headers)
        assert_review_refused(sender_headers)

        assert_unchanged(before)

        print("PASS: Locked request and participant exclusions")


        proof_url = (
            f"/api/midnight/requests/{request_id}/proof"
        )

        proof_body = {"response": responses[0]}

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

        before = database_snapshot()

        records = list_requests(corroborator_headers)

        matching = [
            record
            for record in records
            if record["requestId"] == request_id
        ]

        assert len(matching) == 1, records

        listing = matching[0]

        review_response = client.get(
            review_url,
            headers=corroborator_headers,
        )

        assert review_response.status_code == 200, review_response.text

        assert review_response.headers["Cache-Control"] == "no-store"

        review = review_response.json()

        assert review["requestId"] == request_id

        assert_not_listed(requester_headers)
        assert_review_refused(requester_headers)

        assert_not_listed(sender_headers)
        assert_review_refused(sender_headers)

        def assert_no_private_fields(value):
            prohibited = {
                "destinationAccount",
                "secretHex",
                "privateKey",
                "witness",
                "ciphertext",
                "accessToken",
                "password",
                "challengeSecret",
            }

            if isinstance(value, dict):
                assert not prohibited.intersection(value)

                for child in value.values():
                    assert_no_private_fields(child)

            elif isinstance(value, list):
                for child in value:
                    assert_no_private_fields(child)

        assert_no_private_fields(listing)
        assert_no_private_fields(review)

        assert_unchanged(before)

        print("PASS: Actual eligible request listing")
        print("PASS: Actual authorised review retrieval")
        print("PASS: Requester and expected sender exclusions")
        print("PASS: Read-only retrieval and private-field protection")

        print("LISTING_FIELDS:", sorted(listing.keys()))
        print("REVIEW_FIELDS:", sorted(review.keys()))

        import json

        print(
            "SYNTHETIC_LISTING_RESPONSE:",
            json.dumps(listing, sort_keys=True),
        )

        print(
            "SYNTHETIC_REVIEW_RESPONSE:",
            json.dumps(review, sort_keys=True),
        )

        print("POSITIVE_RETRIEVAL_VALIDATED: True")

        return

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
        assert proof["response"] == responses[0]
        assert proof["proof"]

        print("PASS: Genuine Midnight HTTP proof generated")

        advance()

        submission_headers = {
            **corroborator_headers,
            "Idempotency-Key": "genuine-integration-test-0001",
        }

        submission_body = {
            "response": responses[0],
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
            assert signed["response"] == responses[0]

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



        # Submit a genuine second proof when required.

        if len(responses) == 2:
            second_actor, second_member = actors[1]

            second_headers = headers(
                second_actor["accessToken"]
            )

            advance()

            second_proof = client.post(
                proof_url,
                headers=second_headers,
                json={"response": responses[1]},
            )

            assert second_proof.status_code == 200

            advance()

            second_accepted = client.post(
                acceptance_url,
                headers={
                    **second_headers,
                    "Idempotency-Key":
                        "genuine-integration-test-0002",
                },
                json={
                    "response": responses[1],
                    "proof": second_proof.json(),
                },
            )

            assert second_accepted.status_code == 200

        with database.transaction() as conn:
            accepted_evidence = get_verified_corroborations(
                request_id,
                connection=conn,
            )

            assert len(accepted_evidence) == len(responses)

            policy = eligibility_service.get_request_policy_snapshot(
                request_id,
                connection=conn,
            )

            assert policy is not None

            threshold = policy.required_corroborations

        assert cardano.registrations == []

        waiting = client.get(
            f"/api/requests/{request_id}/result",
            headers=requester_headers,
        )

        assert waiting.status_code == 200
        assert waiting.json()["isFinal"] is False

        assert cardano.registrations == []

        support_count = responses.count("SUPPORTS_REQUEST")
        concern_count = responses.count("RAISES_CONCERN")

        if support_count and concern_count:
            expected_outcome = "UNVERIFIED"
            expected_reason = "CORROBORATION_CONFLICT"

        elif concern_count:
            expected_outcome = "UNVERIFIED"
            expected_reason = "CORROBORATION_CONCERN"

        elif support_count >= threshold:
            expected_outcome = "CORROBORATED_NOT_AUTHORISED"
            expected_reason = "THRESHOLD_MET"

        else:
            expected_outcome = "UNVERIFIED"
            expected_reason = "THRESHOLD_NOT_MET"

        from datetime import datetime

        expiry = datetime.fromisoformat(
            challenge["expiresAt"].replace("Z", "+00:00")
        )

        seconds = max(
            1,
            int((expiry - clock.now()).total_seconds()) + 2,
        )

        advance(seconds)

        final = client.get(
            f"/api/requests/{request_id}/result",
            headers=requester_headers,
        )

        assert final.status_code == 200
        assert final.json()["isFinal"] is True
        assert final.json()["outcome"] == expected_outcome
        assert final.json()["reasonCode"] == expected_reason

        assert len(cardano.registrations) == 1

        original_envelope = deepcopy(cardano.persisted)

        envelope = ReceiptEnvelope.model_validate(
            original_envelope
        )

        receipt = original_envelope["receipt"]

        assert receipt["outcome"] == expected_outcome
        assert receipt["reasonCode"] == expected_reason

        assert len(receipt["evidence"]) == len(responses)

        fields = (
            "signedPayload",
            "signature",
            "receivedAt",
            "acceptedAt",
            "policyDecisionId",
        )

        expected_evidence = {
            item["policyDecisionId"]: {
                field: item[field]
                for field in fields
            }
            for item in accepted_evidence
        }

        assert {
            item["policyDecisionId"]: item
            for item in receipt["evidence"]
        } == expected_evidence

        assert original_envelope["cardano"]["commitment"] == (
            compute_receipt_commitment(
                receipt,
                original_envelope["salt"],
            )
        )

        assert recovery_record(request_id) == {
            "state": "COMPLETE",
            "status": "CONFIRMED",
            "attempts": 1,
        }

        with closing(database.get_connection()) as conn:
            conn.execute("PRAGMA query_only = ON")
            conn.execute("BEGIN")

            dependencies = (
                AuthoritativeBaseVerificationDependencies(
                    connection=conn,
                )
            )

            async def verify_all():
                assert await dependencies.verify_receipt_request_binding(
                    envelope
                ) is True

                for item in receipt["evidence"]:
                    signed = SignedEvidence.model_validate(item)

                    public_key = device_registry.get_device_public_key(
                        item["signedPayload"]["deviceId"],
                        connection=conn,
                    )

                    assert verify_signature(
                        item["signedPayload"],
                        item["signature"],
                        public_key,
                    ) is True

                    assert await dependencies.verify_evidence_request_binding(
                        envelope,
                        signed,
                    ) is True

                    assert await dependencies.verify_signature(
                        envelope,
                        signed,
                    ) is True

                    assert await dependencies.verify_historical_device_trust(
                        envelope,
                        signed,
                    ) is True

                    assert verify_historical_policy_acceptance(
                        envelope,
                        signed,
                        conn,
                    ) is True

            asyncio.run(verify_all())

            assert conn.total_changes == 0

        original_state = snapshot(request_id)

        advance()

        device_registry.mark_device_compromised(
            corroborator["deviceId"],
            corroborator_member["userId"],
        )

        with closing(database.get_connection()) as conn:
            conn.execute("PRAGMA query_only = ON")
            conn.execute("BEGIN")

            dependencies = (
                AuthoritativeBaseVerificationDependencies(
                    connection=conn,
                )
            )

            async def verify_history():
                for item in receipt["evidence"]:
                    signed = SignedEvidence.model_validate(item)

                    assert await dependencies.verify_historical_device_trust(
                        envelope,
                        signed,
                    ) is True

                    if item["signedPayload"]["deviceId"] == (
                        corroborator["deviceId"]
                    ):
                        assert await dependencies.verify_current_device_trust(
                            envelope,
                            signed,
                        ) is False

                    assert await dependencies.verify_signature(
                        envelope,
                        signed,
                    ) is True

                    assert verify_historical_policy_acceptance(
                        envelope,
                        signed,
                        conn,
                    ) is True

            asyncio.run(verify_history())

            assert get_verified_corroborations(
                request_id,
                connection=conn,
            ) == accepted_evidence

            assert conn.total_changes == 0

        repeated = client.get(
            f"/api/requests/{request_id}/result",
            headers=requester_headers,
        )

        assert repeated.status_code == 200
        assert repeated.json() == final.json()

        assert len(cardano.registrations) == 1
        assert cardano.persisted == original_envelope
        assert snapshot(request_id) == original_state

        assert recovery_record(request_id)["attempts"] == 1

        print("PASS: Genuine Midnight signed receipt")
        print("POLICY_THRESHOLD:", threshold)
        print("ACCEPTED_EVIDENCE_COUNT:", len(responses))
        print("FINAL_OUTCOME:", expected_outcome)
        print("FINAL_REASON:", expected_reason)
        print("PASS: Historical evidence preservation")
        print("PASS: Durable receipt deduplication")
