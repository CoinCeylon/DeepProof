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

import test_direct_acceptance_v54 as legacy


@pytest.fixture
def integrated_acceptance(
    integrated_request,
    monkeypatch,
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

    with database.transaction() as conn:
        request_circle_id = service.get_request(
            request_id, connection=conn
        )["circleId"]

    # Provision circle-specific trust in the isolated test database.
    # Global device registration alone does not grant circle access.
    from app import circle_trust_service

    with database.transaction() as conn:
        member = membership_service.get_membership(
            circle_id=request_circle_id,
            user_id="mum",
            connection=conn,
        )

        assert member is not None
        assert member["status"] == "ACTIVE"

        stamp = clock.format_internal_timestamp(clock.now())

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
            VALUES (?, ?, ?, 'TRUSTED', ?, ?)
            ''',
            (
                request_circle_id,
                "device_mum_01",
                member["memberId"],
                stamp,
                stamp,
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
            VALUES (?, ?, NULL, 'TRUSTED', ?, ?)
            ''',
            (
                request_circle_id,
                "device_mum_01",
                stamp,
                "Isolated authoritative acceptance fixture",
            ),
        )

        assert circle_trust_service.is_device_trusted_now(
            circle_id=request_circle_id,
            device_id="device_mum_01",
            connection=conn,
        ) is True

    clock.advance_time(2)

    monkeypatch.setattr(
        legacy,
        "REQUEST_ID",
        request_id,
    )

    monkeypatch.setattr(
        legacy,
        "DEVICE_ID",
        "device_mum_01",
    )

    monkeypatch.setattr(
        legacy,
        "CURRENT_AT",
        clock.format_timestamp(clock.now()),
    )

    with database.transaction() as conn:

        conn.execute("""
            CREATE TABLE test_policy_records (
                policy_decision_id TEXT PRIMARY KEY,
                received_at TEXT,
                accepted_at TEXT
            )
        """)

    # Reuse only the existing policy mock methods.
    # Do not initialise the legacy database schema.

    env = legacy.TestEnvironment.__new__(
        legacy.TestEnvironment
    )

    env.db_path = str(database.DATABASE_PATH)
    env.request_service = service

    policy = Mock()

    policy.check_eligibility.side_effect = (
        env.check_eligibility
    )

    policy.get_policy_decision.side_effect = (
        env.get_policy_decision
    )

    policy.record_accepted_policy_decision.side_effect = (
        env.record_accepted_policy_decision
    )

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
def test_integrated_sender_acceptance(
    integrated_acceptance,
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
    ) = integrated_acceptance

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
            "SELECT COUNT(*) FROM test_policy_records"
        ).fetchone()[0] == 1

    receipt.create_receipt_for_request.assert_called_once_with(
        request_id
    )

    assert observations == [request_id]


def test_integrated_duplicate_decision(
    integrated_acceptance,
):

    (
        client,
        headers,
        service,
        request_id,
        challenge_id,
        receipt,
        observations,
    ) = integrated_acceptance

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
            "SELECT COUNT(*) FROM test_policy_records"
        ).fetchone()[0] == 1

    receipt.create_receipt_for_request.assert_called_once()

    assert observations == [request_id]


def test_integrated_finalisation_failure_rollback(
    integrated_acceptance,
):

    (
        client,
        headers,
        service,
        request_id,
        challenge_id,
        receipt,
        observations,
    ) = integrated_acceptance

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
            "test_policy_records",
        ):

            assert conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0] == 0

    receipt.create_receipt_for_request.assert_not_called()

    assert observations == []
