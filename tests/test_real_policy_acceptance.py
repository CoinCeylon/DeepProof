"""Full P1-P3 sender acceptance integration tests."""

from unittest.mock import Mock, patch
from contextlib import closing

import pytest

from fastapi.testclient import TestClient

from app import (
    database,
    clock,
    device_registry,
    membership_service,
)

from decisions import decision_store

from decisions.finalisation_store import (
    get_finalisation_record,
)

from decisions.authoritative_outcome_adapter import (
    get_authoritative_outcome,
)

from shared.signatures import verify_signature

from main import create_integrated_app

from test_request_repository_integration import (
    integrated_request,
)

from policy.services import eligibility_service as policy
from policy.services.eligibility_service import PolicyDependencies
from policy.adapters.foundation_adapter import FoundationPolicyAdapter
from policy.repositories.policy_repository import init_policy_tables, save_policy_snapshot
from policy.services.policy_config_service import default_policy
from app.corroboration_store import get_accepted_corroborator_ids
from request_management.app.services.request_lifecycle_service import get_waiting_timing_status
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier



@pytest.fixture
def real_policy_acceptance(
    integrated_request,
    monkeypatch,
    request,
):

    service, request_id, challenge_id = integrated_request

    monkeypatch.setenv("DEEPPROOF_DEMO_AUTH", "1")

    monkeypatch.setattr(
        decision_store,
        "DATABASE_PATH",
        None,
    )

    device_registry.provision_demo_devices()

    membership_service.provision_demo_memberships(
        admin_user_id="alex",
        grant_suspend=True,
    )

    # Provision actual circle-specific trust for the
    # isolated integration test database.
    with database.transaction() as conn:
        observed_at = clock.format_internal_timestamp(
            clock.now()
        )

        existing = conn.execute(
            '''
            SELECT member_id, status
            FROM circle_device_trust
            WHERE circle_id = ? AND device_id = ?
            ''',
            ("circle_perera", "device_mum_01"),
        ).fetchone()

        if existing is None:
            conn.execute(
                '''
                INSERT INTO circle_device_trust (
                    circle_id,
                    device_id,
                    member_id,
                    status,
                    requested_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ''',
                (
                    "circle_perera",
                    "device_mum_01",
                    "member_perera_mum",
                    "TRUSTED",
                    observed_at,
                    observed_at,
                ),
            )

            conn.execute(
                '''
                INSERT INTO circle_device_trust_history (
                    circle_id,
                    device_id,
                    previous_status,
                    new_status,
                    effective_at,
                    reason
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ''',
                (
                    "circle_perera",
                    "device_mum_01",
                    None,
                    "TRUSTED",
                    observed_at,
                    "Integration test provisioning",
                ),
            )
        else:
            assert existing[0] == "member_perera_mum"
            assert existing[1] == "TRUSTED"

    clock.advance_time(2)

    from app.circle_trust_service import is_device_trusted_now

    with database.transaction() as conn:
        assert is_device_trusted_now(
            device_id="device_mum_01",
            circle_id="circle_perera",
            connection=conn,
        ) is True

    with database.transaction() as conn:
        init_policy_tables(conn)
        save_policy_snapshot(conn, default_policy("circle_perera", 1), clock.now())

    adapter = FoundationPolicyAdapter()
    verifier = Mock()
    verifier.verify.side_effect = AssertionError("Direct decisions must not invoke Midnight")
    requests = SimpleNamespace(
        get_request=service.get_request,
        get_challenge_for_request=service.get_challenge_for_request,
        get_accepted_corroborator_ids=get_accepted_corroborator_ids,
        has_accepted_sender_decision=decision_store.has_accepted_sender_decision,
        get_waiting_timing_status=get_waiting_timing_status,
    )
    policy.configure(PolicyDependencies(
        memberships=adapter, devices=adapter, requests=requests,
        finalisations=SimpleNamespace(get_finalisation_record=get_finalisation_record),
        verifier=verifier, now=clock.now,
        get_connection=database.get_connection, transaction=database.transaction,
    ))
    def cleanup():
        policy._executor.shutdown(wait=True, cancel_futures=True)
        policy._executor = policy._deps = policy._slots = None
        verifier.verify.assert_not_called()
    request.addfinalizer(cleanup)

    corroboration = Mock()

    corroboration.get_verified_corroborations.return_value = []

    receipt = Mock()

    receipt_observations = []

    def receipt_callback(received_request_id):

        assert received_request_id == request_id

        with closing(database.get_connection()) as conn:

            conn.execute("BEGIN")

            record = get_finalisation_record(
                request_id,
                connection=conn,
            )

            evidence = (
                decision_store.get_accepted_sender_decision(
                    request_id,
                    connection=conn,
                )
            )

            request = service.get_request(
                request_id,
                connection=conn,
            )

            challenge = service.get_challenge(
                challenge_id,
                connection=conn,
            )

            assert record is not None
            assert evidence is not None
            assert challenge["state"] == "used"

            assert request["status"] in (
                "confirmed",
                "rejected",
            )

            receipt_observations.append(
                received_request_id
            )

        return {
            "requestId": request_id,
            "status": "TEST_RECEIPT",
        }

    receipt.create_receipt_for_request.side_effect = (
        receipt_callback
    )

    application = create_integrated_app(
        policy_service=policy,
        corroboration_service=corroboration,
        receipt_service=receipt,
    )

    with TestClient(application) as client:

        session = client.post(
            "/api/demo/session",
            json={
                "userId": "mum",
                "deviceId": "device_mum_01",
            },
        )

        assert session.status_code == 200, session.text

        headers = {
            "Authorization": (
                "Bearer " + session.json()["accessToken"]
            )
        }

        yield (
            client,
            headers,
            service,
            request_id,
            challenge_id,
            receipt,
            receipt_observations,
        )


@pytest.mark.parametrize(
    "decision,status,outcome",
    [
        (
            "CONFIRMED",
            "confirmed",
            "DIRECTLY_AUTHORISED",
        ),
        (
            "REJECTED",
            "rejected",
            "REJECTED",
        ),
    ],
)
def test_real_policy_sender_acceptance(
    real_policy_acceptance,
    decision,
    status,
    outcome,
):

    (
        client,
        headers,
        service,
        request_id,
        challenge_id,
        receipt,
        observations,
    ) = real_policy_acceptance

    response = client.post(
        f"/api/challenges/{challenge_id}/decision",
        headers=headers,
        json={"decision": decision},
    )

    assert response.status_code == 200, response.text
    assert response.json()["success"] is True

    with closing(database.get_connection()) as conn:

        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        request = service.get_request(
            request_id,
            connection=conn,
        )

        challenge = service.get_challenge(
            challenge_id,
            connection=conn,
        )

        evidence = decision_store.get_accepted_sender_decision(
            request_id,
            connection=conn,
        )

        record = get_finalisation_record(
            request_id,
            connection=conn,
        )

        public_key = device_registry.get_device_public_key(
            "device_mum_01",
            connection=conn,
        )

        assert request["status"] == status
        assert challenge["state"] == "used"

        assert evidence is not None

        from decisions.historical_trust_store import (
            get_decision_trust,
        )

        from app.historical_trust_service import (
            validate_historical_trust_reference,
        )

        historical = get_decision_trust(
            request_id=request_id,
            connection=conn,
        )

        assert historical is not None

        for reference in (
            historical["signingReference"],
            historical["acceptanceReference"],
        ):
            assert validate_historical_trust_reference(
                reference=reference,
                user_id="mum",
                member_id="member_perera_mum",
                circle_id=request["circleId"],
                device_id="device_mum_01",
                connection=conn,
            ) is True

        policy_records = policy.get_request_policy_decisions(request_id, connection=conn)
        assert len(policy_records) == 1
        accepted_policy = policy_records[0]
        assert accepted_policy.policy_decision_id == evidence["policyDecisionId"]
        assert accepted_policy.decision == decision
        assert accepted_policy.request_hash == request["requestHash"]
        assert accepted_policy.member_id == "member_perera_mum"
        assert accepted_policy.device_id == "device_mum_01"
        assert accepted_policy.submission_id
        assert accepted_policy.proof_ref is None
        assert accepted_policy.received_at <= accepted_policy.evaluated_at <= accepted_policy.accepted_at
        assert record["outcome"] == outcome

        assert verify_signature(
            evidence["signedPayload"],
            evidence["signature"],
            public_key,
        ) is True

        assert (
            evidence["acceptedAt"]
            == record["finalisedAt"]
        )

        result = get_authoritative_outcome(
            request_id,
            connection=conn,
        )

        assert result.outcome == outcome
        assert result.is_final is True

        assert conn.total_changes == 0

        assert conn.execute(
            "SELECT COUNT(*) FROM policy_decisions"
        ).fetchone()[0] == 1

    receipt.create_receipt_for_request.assert_called_once_with(
        request_id
    )

    assert observations == [request_id]


def test_real_policy_duplicate_decision(
    real_policy_acceptance,
):

    (
        client,
        headers,
        service,
        request_id,
        challenge_id,
        receipt,
        observations,
    ) = real_policy_acceptance

    url = f"/api/challenges/{challenge_id}/decision"

    first = client.post(
        url,
        headers=headers,
        json={"decision": "CONFIRMED"},
    )

    assert first.status_code == 200, first.text

    second = client.post(
        url,
        headers=headers,
        json={"decision": "REJECTED"},
    )

    assert second.status_code == 409, second.text

    with closing(database.get_connection()) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM decisions"
        ).fetchone()[0] == 1

        assert conn.execute(
            "SELECT COUNT(*) FROM finalisations"
        ).fetchone()[0] == 1

        assert conn.execute(
            "SELECT COUNT(*) FROM policy_decisions"
        ).fetchone()[0] == 1

    receipt.create_receipt_for_request.assert_called_once()

    assert observations == [request_id]


def test_real_policy_finalisation_failure_rollback(
    real_policy_acceptance,
):

    (
        client,
        headers,
        service,
        request_id,
        challenge_id,
        receipt,
        observations,
    ) = real_policy_acceptance

    with patch(
        "decisions.acceptance_workflow.save_finalisation",
        side_effect=RuntimeError(
            "Forced finalisation failure"
        ),
    ) as failed_finalisation:

        response = client.post(
            f"/api/challenges/{challenge_id}/decision",
            headers=headers,
            json={"decision": "CONFIRMED"},
        )

    assert response.status_code == 500, response.text

    failed_finalisation.assert_called_once()

    with closing(database.get_connection()) as conn:

        conn.execute("BEGIN")

        request = service.get_request(
            request_id,
            connection=conn,
        )

        challenge = service.get_challenge(
            challenge_id,
            connection=conn,
        )

        assert request["status"] == "delivered"
        assert challenge["state"] == "issued"

        for table in (
            "decisions",
            "finalisations",
            "policy_decisions",
            "decision_historical_trust",
        ):

            assert conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0] == 0

    receipt.create_receipt_for_request.assert_not_called()

    assert observations == []


def test_real_policy_concurrent_decisions(real_policy_acceptance):
    client, headers, service, request_id, challenge_id, receipt, observations = real_policy_acceptance
    barrier = Barrier(2)
    def submit(decision):
        barrier.wait(timeout=10)
        return client.post(f"/api/challenges/{challenge_id}/decision", headers=headers, json={"decision": decision})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(submit, ["CONFIRMED", "REJECTED"]))
    assert sorted(r.status_code for r in responses) == [200, 409], [r.text for r in responses]
    with closing(database.get_connection()) as conn:
        assert len(policy.get_request_policy_decisions(request_id, connection=conn)) == 1
        assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM finalisations").fetchone()[0] == 1
    receipt.create_receipt_for_request.assert_called_once_with(request_id)


@pytest.mark.parametrize(
    "decision",
    ["CONFIRMED", "REJECTED"],
)
def test_real_historical_policy_verification(
    real_policy_acceptance,
    decision,
):
    from request_management.app.models.receipt_verification import (
        SignedEvidence,
    )

    from decisions.historical_policy_verification import (
        verify_historical_policy_acceptance,
    )

    client, headers, service, request_id, challenge_id, receipt, observations = (
        real_policy_acceptance
    )

    response = client.post(
        f"/api/challenges/{challenge_id}/decision",
        headers=headers,
        json={"decision": decision},
    )

    assert response.status_code == 200, response.text

    with closing(database.get_connection()) as conn:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        stored = decision_store.get_accepted_sender_decision(
            request_id,
            connection=conn,
        )

        evidence = SignedEvidence(**stored)

        envelope = SimpleNamespace(
            receipt=SimpleNamespace(requestId=request_id)
        )

        original = evidence.model_dump(mode="json")

        assert verify_historical_policy_acceptance(
            envelope,
            evidence,
            conn,
        ) is True

        assert evidence.model_dump(mode="json") == original

        altered_signature = evidence.model_copy(
            update={"signature": "altered-signature"}
        )

        assert verify_historical_policy_acceptance(
            envelope,
            altered_signature,
            conn,
        ) is False

        altered_policy = evidence.model_copy(
            update={"policyDecisionId": "unrelated-policy"}
        )

        assert verify_historical_policy_acceptance(
            envelope,
            altered_policy,
            conn,
        ) is False

        altered_payload = dict(evidence.signedPayload)

        altered_payload["decision"] = (
            "REJECTED"
            if decision == "CONFIRMED"
            else "CONFIRMED"
        )

        altered_decision = evidence.model_copy(
            update={"signedPayload": altered_payload}
        )

        assert verify_historical_policy_acceptance(
            envelope,
            altered_decision,
            conn,
        ) is False

        with patch.object(
            policy,
            "get_policy_decision",
            return_value=None,
        ):
            assert verify_historical_policy_acceptance(
                envelope,
                evidence,
                conn,
            ) is None

        assert conn.total_changes == 0

        assert evidence.model_dump(mode="json") == original

        assert conn.in_transaction


@pytest.mark.parametrize(
    "decision",
    ["CONFIRMED", "REJECTED"],
)
def test_real_receipt_verification_dependencies(
    real_policy_acceptance,
    decision,
):
    import asyncio

    from request_management.app.models.receipt_verification import (
        SignedEvidence,
    )

    from app.integration_adapters import (
        AuthoritativeBaseVerificationDependencies,
    )

    from decisions.historical_policy_verification import (
        verify_historical_policy_acceptance,
    )

    (
        client,
        headers,
        service,
        request_id,
        challenge_id,
        receipt,
        observations,
    ) = real_policy_acceptance

    response = client.post(
        f"/api/challenges/{challenge_id}/decision",
        headers=headers,
        json={"decision": decision},
    )

    assert response.status_code == 200, response.text

    with closing(database.get_connection()) as conn:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        stored = decision_store.get_accepted_sender_decision(
            request_id,
            connection=conn,
        )

        evidence = SignedEvidence(**stored)

        request_record = service.get_request(
            request_id,
            connection=conn,
        )

        envelope = SimpleNamespace(
            receipt=SimpleNamespace(
                requestId=request_id,
                requestHash=request_record["requestHash"],
                policyVersion=request_record["policyVersion"],
            )
        )

        original = evidence.model_dump(mode="json")

        dependencies = AuthoritativeBaseVerificationDependencies(
            connection=conn,
        )

        async def verify():
            assert await dependencies.verify_receipt_request_binding(
                envelope
            ) is True

            assert await dependencies.verify_evidence_request_binding(
                envelope,
                evidence,
            ) is True

            assert await dependencies.verify_signature(
                envelope,
                evidence,
            ) is True

            assert await dependencies.verify_historical_device_trust(
                envelope,
                evidence,
            ) is True

            assert await dependencies.verify_current_device_trust(
                envelope,
                evidence,
            ) is True

            altered = evidence.model_copy(
                update={"signature": "altered-signature"}
            )

            assert await dependencies.verify_historical_device_trust(
                envelope,
                altered,
            ) is False

        asyncio.run(verify())

        assert verify_historical_policy_acceptance(
            envelope,
            evidence,
            conn,
        ) is True

        assert evidence.model_dump(mode="json") == original
        assert conn.total_changes == 0
        assert conn.in_transaction

    # Later compromise must not rewrite accepted evidence.

    clock.advance_time(2)

    device_registry.mark_device_compromised(
        "device_mum_01",
        "mum",
    )

    with closing(database.get_connection()) as conn:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        dependencies = AuthoritativeBaseVerificationDependencies(
            connection=conn,
        )

        async def verify_after_compromise():
            assert await dependencies.verify_historical_device_trust(
                envelope,
                evidence,
            ) is True

            assert await dependencies.verify_current_device_trust(
                envelope,
                evidence,
            ) is False

            assert await dependencies.verify_signature(
                envelope,
                evidence,
            ) is True

        asyncio.run(verify_after_compromise())

        assert verify_historical_policy_acceptance(
            envelope,
            evidence,
            conn,
        ) is True

        assert decision_store.get_accepted_sender_decision(
            request_id,
            connection=conn,
        ) == original

        assert conn.total_changes == 0
        assert conn.in_transaction


@pytest.mark.asyncio
async def test_production_receipt_factory_snapshot(
    real_policy_acceptance,
):
    from app.integration_adapters import (
        get_integrated_receipt_verification_service,
    )

    factory = get_integrated_receipt_verification_service()

    try:
        verification_service = await anext(factory)
        assert verification_service is not None
    finally:
        await factory.aclose()
