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
from app.account_authentication import (
    AccountAuthenticationService,
    AccountAuthenticatedIdentity,
)
from app.corroboration_account_session import (
    build_account_session_validator,
)
from app.corroboration_acceptance_recovery import (
    recover_persisted_corroboration,
)
from app.corroboration_idempotency import (
    IdempotencyConflict,
)
from starlette.requests import Request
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
def test_genuine_corroboration_receipt(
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

    from app import receipt_query_service

    monkeypatch.setattr(
        receipt_query_service,
        "CardanoClient",
        lambda **kwargs: cardano,
    )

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

        authentication = AccountAuthenticationService()

        def authenticate_recovery_actor(actor):
            http_request = Request({
                "type": "http",
                "method": "POST",
                "path": acceptance_url,
                "headers": [
                    (
                        b"authorization",
                        (
                            "Bearer " + actor["accessToken"]
                        ).encode("ascii"),
                    ),
                ],
            })

            identity = authentication.authenticate(http_request)

            assert isinstance(
                identity,
                AccountAuthenticatedIdentity,
            )

            assert identity.simulated is False
            assert identity.circle_id == circle_id
            assert identity.device_id == actor["deviceId"]

            return identity

        recovery_identity = authenticate_recovery_actor(
            corroborator
        )

        recovery_validator = build_account_session_validator(
            identity=recovery_identity,
            request_id=request_id,
        )

        def recover_original(
            *,
            identity=recovery_identity,
            validator=recovery_validator,
            key=submission_headers["Idempotency-Key"],
            response=responses[0],
            supplied_proof=None,
        ):
            with closing(database.get_connection()) as conn:
                conn.execute("PRAGMA query_only = ON")
                conn.execute("BEGIN")

                original_rows = tuple(conn.iterdump())

                try:
                    return recover_persisted_corroboration(
                        connection=conn,
                        validate_session=validator,
                        authenticated_user_id=identity.user_id,
                        authenticated_device_id=identity.device_id,
                        request_id=request_id,
                        idempotency_key=key,
                        response=response,
                        proof=(
                            proof if supplied_proof is None
                            else supplied_proof
                        ),
                    )
                finally:
                    assert conn.in_transaction
                    assert conn.total_changes == 0

                    assert conn.execute(
                        "PRAGMA query_only"
                    ).fetchone()[0] == 1

                    assert tuple(conn.iterdump()) == original_rows

                    conn.rollback()

        original_acceptance = accepted.json()

        assert recover_original() == original_acceptance
        assert recover_original() == original_acceptance

        print("PASS: Genuine persisted read-only recovery")
        print("PASS: Repeated recovery preserves exact evidence")

        recovery_url = (
            f"/api/corroboration/requests/{request_id}/recovery"
        )

        recovery_body = {
            "response": responses[0],
            "proof": proof,
        }

        def recover_http(headers=submission_headers, body=recovery_body):
            return client.post(
                recovery_url,
                headers=headers,
                json=body,
            )

        recovered_http = recover_http()

        assert recovered_http.status_code == 200
        assert recovered_http.json() == original_acceptance
        assert recovered_http.headers["cache-control"] == "no-store"

        assert recover_http().json() == original_acceptance

        print("PASS: Authenticated HTTP recovery preserves evidence")

        missing_key_headers = {
            key: value
            for key, value in submission_headers.items()
            if key.lower() != "idempotency-key"
        }

        assert recover_http(
            headers=missing_key_headers
        ).status_code == 422

        unresolved_headers = {
            **submission_headers,
            "Idempotency-Key": "missing-recovery-http-key-0001",
        }

        unresolved = recover_http(headers=unresolved_headers)

        assert unresolved.status_code == 409
        assert unresolved.json()["detail"]["code"] == "RECOVERY_UNRESOLVED"

        malformed = recover_http(
            body={
                **recovery_body,
                "userId": "forbidden-override",
            },
        )

        assert malformed.status_code == 422
        assert "forbidden-override" not in malformed.text

        oversized = client.post(
            recovery_url,
            headers={
                **submission_headers,
                "Content-Type": "application/json",
            },
            content=b"x" * 100000,
        )

        assert oversized.status_code == 413

        print("PASS: HTTP recovery input boundaries")


        assert recover_original(
            key="missing-recovery-test-key-0001",
        ) is None

        print("PASS: Missing reservation remains unresolved")

        opposite_response = (
            "RAISES_CONCERN"
            if responses[0] == "SUPPORTS_REQUEST"
            else "SUPPORTS_REQUEST"
        )

        # A contradictory outer response with the original proof
        # is malformed and must fail binding validation.
        with pytest.raises(ValueError, match="Submission binding mismatch"):
            recover_original(
                response=opposite_response,
            )

        print("PASS: Contradictory proof binding rejected")

        # A structurally consistent changed submission must
        # conflict with the original durable idempotency identity.
        changed_proof = {
            **proof,
            "response": opposite_response,
        }

        with pytest.raises(IdempotencyConflict):
            recover_original(
                response=opposite_response,
                supplied_proof=changed_proof,
            )

        assert recover_original() == original_acceptance

        print("PASS: Changed submission conflicts with original identity")

        changed_proof = deepcopy(proof)
        changed_proof["proof"] = "AAAA"

        with pytest.raises(IdempotencyConflict):
            recover_original(
                supplied_proof=changed_proof,
            )

        print("PASS: Changed submission body rejected")

        other_identity = authenticate_recovery_actor(sender)

        other_validator = build_account_session_validator(
            identity=other_identity,
            request_id=request_id,
        )

        assert recover_original(
            identity=other_identity,
            validator=other_validator,
        ) is None

        print("PASS: Cross-account recovery isolated")

        with pytest.raises(
            corroboration_service.CorroborationError
        ):
            recover_original(
                validator=other_validator,
            )

        print("PASS: Mismatched authenticated session rejected")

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

        history_url = "/api/corroboration/completed"

        def assert_completed_history(actor, member, expected_status):
            actor_headers = headers(actor["accessToken"])

            history_response = client.get(
                history_url,
                headers=actor_headers,
            )

            assert history_response.status_code == 200, (
                history_response.text
            )

            assert history_response.headers["Cache-Control"] == "no-store"

            with database.transaction() as conn:
                persisted = get_verified_corroborations(
                    request_id,
                    connection=conn,
                )

                matching = [
                    item for item in persisted
                    if item["signedPayload"]["corroboratorId"]
                    == member["memberId"]
                ]

                assert len(matching) == 1

                own = matching[0]

                expected = {
                    "requestId": request_id,
                    "requesterId": request["requesterId"],
                    "expectedSenderId": request["expectedSenderId"],
                    "requestType": "money",
                    "amountMinor": 10000,
                    "currency": "LKR",
                    "requestStatus": expected_status,
                    "policyVersion": request["policyVersion"],
                    "response": own["signedPayload"]["response"],
                    "acceptedAt": own["acceptedAt"],
                    "policyDecisionId": own["policyDecisionId"],
                    "proofStatus": "VERIFIED",
                }

            assert history_response.json() == {
                "completed": [expected],
            }

            repeated = client.get(
                history_url,
                headers=actor_headers,
            )

            assert repeated.status_code == 200
            assert repeated.json() == history_response.json()

            return expected

        def assert_excluded_history():
            for excluded_headers in (
                requester_headers,
                headers(sender["accessToken"]),
            ):
                excluded = client.get(
                    history_url,
                    headers=excluded_headers,
                )

                assert excluded.status_code == 200, excluded.text
                assert excluded.json() == {"completed": []}

            anonymous = client.get(history_url)

            assert anonymous.status_code in (401, 403)
            assert "completed" not in anonymous.json()

        history_before = [
            assert_completed_history(actor, member, "delivered")
            for actor, member in actors
        ]

        assert len({
            item["policyDecisionId"]
            for item in history_before
        }) == len(responses)

        assert [
            item["response"]
            for item in history_before
        ] == list(responses)

        assert_excluded_history()

        with database.transaction() as conn:
            assert get_verified_corroborations(
                request_id,
                connection=conn,
            ) == accepted_evidence

        print("PASS: Genuine completed history before finalisation")
        print("PASS: Member-specific history and participant isolation")
        print("PASS: Repeated history retrieval preserves evidence")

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

        assert recover_original() == original_acceptance

        print("PASS: Original acceptance recovered after finalisation")

        recovered_final = recover_http()

        assert recovered_final.status_code == 200
        assert recovered_final.json() == original_acceptance

        print("PASS: HTTP recovery after finalisation")


        assert len(cardano.registrations) == 1

        with database.transaction() as conn:
            final_request = get_request(
                request_id,
                connection=conn,
            )

            assert final_request is not None

            final_status = final_request["status"]

            assert final_status in (
                "expired",
                "confirmed",
                "rejected",
            )

        history_after = [
            assert_completed_history(actor, member, final_status)
            for actor, member in actors
        ]

        for previous, historical in zip(
            history_before,
            history_after,
            strict=True,
        ):
            assert historical == {
                **previous,
                "requestStatus": final_status,
            }

        assert_excluded_history()

        with database.transaction() as conn:
            assert get_verified_corroborations(
                request_id,
                connection=conn,
            ) == accepted_evidence

        assert len(cardano.registrations) == 1

        print("PASS: Genuine completed history survives finalisation")
        print("PASS: Historical acceptance metadata remains unchanged")
        print("PASS: History retrieval does not register another receipt")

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

        receipt_path = f"/api/receipts/{request_id}"
        receipt_history_path = "/api/receipts"

        original_recovery = deepcopy(recovery_record(request_id))
        original_registrations = deepcopy(cardano.registrations)

        def assert_original_receipt():
            detail = client.get(
                receipt_path,
                headers=requester_headers,
            )

            assert detail.status_code == 200, detail.text
            assert detail.headers["cache-control"] == "no-store"
            assert detail.json() == original_envelope

            history = client.get(
                receipt_history_path,
                headers=requester_headers,
            )

            assert history.status_code == 200, history.text
            assert history.headers["cache-control"] == "no-store"

            matching = [
                item for item in history.json()["receipts"]
                if item["requestId"] == request_id
            ]

            assert len(matching) == 1

            assert matching[0] == {
                "requestId": request_id,
                "receiptId": receipt["receiptId"],
                "outcome": expected_outcome,
                "reasonCode": expected_reason,
                "policyVersion": receipt["policyVersion"],
                "finalisedAt": receipt["createdAt"],
                "receiptAvailable": True,
                "cardanoStatus": original_envelope["cardano"]["status"],
            }

            assert snapshot(request_id) == original_state
            assert recovery_record(request_id) == original_recovery
            assert cardano.registrations == original_registrations
            assert cardano.persisted == original_envelope

        assert_original_receipt()
        assert_original_receipt()

        print("PASS: Genuine corroborated receipt HTTP retrieval")
        print("PASS: Exact original portable envelope preserved")
        print("PASS: Authoritative receipt history matches finalisation")
        print("PASS: Repeated retrieval does not register another receipt")

        excluded_actors = [sender] + [
            actor for actor, member in actors
        ]

        for excluded_actor in excluded_actors:
            excluded_headers = headers(excluded_actor["accessToken"])
            lookups_before = deepcopy(cardano.lookups)

            denied = client.get(
                receipt_path,
                headers=excluded_headers,
            )

            assert denied.status_code in (403, 404)
            assert denied.headers["cache-control"] == "no-store"
            assert receipt["receiptId"] not in denied.text
            assert original_envelope["salt"] not in denied.text
            assert cardano.lookups == lookups_before

            excluded_history = client.get(
                receipt_history_path,
                headers=excluded_headers,
            )

            assert excluded_history.status_code == 200
            assert excluded_history.headers["cache-control"] == "no-store"

            assert all(
                item["requestId"] != request_id
                for item in excluded_history.json()["receipts"]
            )

            assert receipt["receiptId"] not in excluded_history.text
            assert original_envelope["salt"] not in excluded_history.text

        print("PASS: Sender and corroborators cannot retrieve owner's receipt")

        outsider = new_device(
            client,
            "genuine-receipt-outsider@example.test",
        )

        advance()

        outsider_circle = create_circle(
            client,
            advance,
            outsider,
        )

        assert outsider_circle["circle"]["circleId"] != circle_id

        outsider_headers = headers(outsider["accessToken"])
        lookups_before = deepcopy(cardano.lookups)

        outsider_detail = client.get(
            receipt_path,
            headers=outsider_headers,
        )

        assert outsider_detail.status_code in (403, 404)
        assert outsider_detail.headers["cache-control"] == "no-store"
        assert receipt["receiptId"] not in outsider_detail.text
        assert original_envelope["salt"] not in outsider_detail.text

        outsider_history = client.get(
            receipt_history_path,
            headers=outsider_headers,
        )

        assert outsider_history.status_code == 200
        assert outsider_history.json() == {"receipts": []}
        assert outsider_history.headers["cache-control"] == "no-store"
        assert cardano.lookups == lookups_before

        print("PASS: Cross-circle receipt isolation")

        assert_original_receipt()

        advance()

        device_registry.mark_device_compromised(
            corroborator["deviceId"],
            corroborator_member["userId"],
        )

        with pytest.raises(
            corroboration_service.CorroborationError
        ):
            recover_original()

        print("PASS: Compromised device cannot recover acceptance")

        compromised_http = recover_http()

        assert compromised_http.status_code in (401, 403, 503)
        assert "evidence" not in compromised_http.json()

        compromised_history = client.get(
            history_url,
            headers=corroborator_headers,
        )

        assert compromised_history.status_code in (401, 403, 503)
        assert "completed" not in compromised_history.json()

        if len(actors) == 2:
            other_actor, other_member = actors[1]

            assert assert_completed_history(
                other_actor,
                other_member,
                final_status,
            ) == history_after[1]

        with database.transaction() as conn:
            assert get_verified_corroborations(
                request_id,
                connection=conn,
            ) == accepted_evidence

        print("PASS: Compromised device cannot retrieve completed history")
        print("PASS: Historical evidence remains preserved")

        print("PASS: Compromised device HTTP recovery refused")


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

        # A historical signer's later compromise must not
        # invalidate the requester's original stored receipt.
        assert_original_receipt()

        print("PASS: Historical signer compromise preserves owner receipt")

        advance()

        device_registry.mark_device_compromised(
            requester["deviceId"],
            request["requesterId"],
        )

        lookups_before = deepcopy(cardano.lookups)

        for protected_path in (
            receipt_history_path,
            receipt_path,
        ):
            denied = client.get(
                protected_path,
                headers=requester_headers,
            )

            assert denied.status_code in (401, 403)
            assert denied.headers["cache-control"] == "no-store"
            assert receipt["receiptId"] not in denied.text
            assert original_envelope["salt"] not in denied.text

        assert cardano.lookups == lookups_before
        assert cardano.registrations == original_registrations
        assert cardano.persisted == original_envelope
        assert snapshot(request_id) == original_state
        assert recovery_record(request_id) == original_recovery

        print("PASS: Compromised requester denied history and detail")
        print("PASS: Compromised requester denied before Cardano lookup")
        print("PASS: Historical receipt and evidence remain unchanged")
