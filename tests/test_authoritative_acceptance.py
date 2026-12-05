from datetime import timedelta
from unittest.mock import patch

import pytest

from fastapi.testclient import TestClient

from app import (
    clock,
    database,
    device_registry,
    membership_service,
)

from api.service_factory import (
    create_authoritative_services,
)

from decisions import decision_store

from shared.canonical import sha256_hash
from shared.signatures import verify_signature

from main import create_app

import test_direct_acceptance_v54 as legacy


DEVICE_ID = "device_mum_01"

DECISION_URL = (
    f"/api/challenges/{legacy.CHALLENGE_ID}/decision"
)


@pytest.fixture
def authoritative(tmp_path, monkeypatch):

    db_path = tmp_path / "authoritative.db"

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        db_path,
    )

    monkeypatch.setattr(
        decision_store,
        "DATABASE_PATH",
        None,
    )

    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    clock.reset_time()

    try:

        # Provision Person 1's actual foundation.
        device_registry.provision_demo_devices()

        membership_service.provision_demo_memberships(
            admin_user_id="alex",
            grant_suspend=True,
        )

        # Provision circle-specific trust in the isolated test database.
        # Global device registration alone does not grant circle access.
        from app import circle_trust_service

        with database.transaction() as conn:
            member = membership_service.get_membership(
                circle_id=legacy.CIRCLE_ID,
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
                    legacy.CIRCLE_ID,
                    DEVICE_ID,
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
                    legacy.CIRCLE_ID,
                    DEVICE_ID,
                    stamp,
                    "Isolated authoritative acceptance fixture",
                ),
            )

            assert circle_trust_service.is_device_trusted_now(
                circle_id=legacy.CIRCLE_ID,
                device_id=DEVICE_ID,
                connection=conn,
            ) is True

        clock.advance_time(2)

        issued = clock.now()
        expires = issued + timedelta(minutes=10)

        # Align the existing test fixture with
        # the authoritative clock and device.
        monkeypatch.setattr(
            legacy,
            "DEVICE_ID",
            DEVICE_ID,
        )

        monkeypatch.setattr(
            legacy,
            "ISSUED_AT",
            clock.format_timestamp(issued),
        )

        monkeypatch.setattr(
            legacy,
            "EXPIRES_AT",
            clock.format_timestamp(expires),
        )

        monkeypatch.setattr(
            legacy,
            "CURRENT_AT",
            clock.format_timestamp(issued),
        )

        env = legacy.TestEnvironment(
            str(db_path)
        )

        services = create_authoritative_services(
            request_service=env.request_service,
            policy_service=env.policy_service,
            corroboration_service=(
                env.corroboration_service
            ),
            receipt_service=env.receipt_service,
        )

        application = create_app(services)

        with TestClient(application) as client:

            yield env, services, client

    finally:

        clock.reset_time()


def create_session(
    client,
    user_id="mum",
    device_id=DEVICE_ID,
):

    response = client.post(
        "/api/demo/session",
        json={
            "userId": user_id,
            "deviceId": device_id,
        },
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["simulated"] is True

    return {
        "Authorization": (
            "Bearer " + data["accessToken"]
        )
    }


def submit_decision(
    client,
    headers=None,
    decision="CONFIRMED",
):

    return client.post(
        DECISION_URL,
        headers=headers,
        json={
            "decision": decision,
        },
    )


def assert_no_acceptance(env):

    env.assert_rolled_back()

    env.receipt_service.create_receipt_for_request\
        .assert_not_called()


# Test 1: Actual authenticated session.

def test_authoritative_session(authoritative):

    env, services, client = authoritative

    headers = create_session(client)

    response = client.get(
        "/api/demo/session",
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json() == {
        "userId": "mum",
        "deviceId": DEVICE_ID,
        "simulated": True,
    }


# Tests 2 and 3: Actual confirmation and rejection.

@pytest.mark.parametrize(
    "decision,expected_status,expected_outcome",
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
def test_authoritative_decision(
    authoritative,
    decision,
    expected_status,
    expected_outcome,
):

    env, services, client = authoritative

    headers = create_session(client)

    response = submit_decision(
        client,
        headers=headers,
        decision=decision,
    )

    assert response.status_code == 200, response.text

    assert response.json()["success"] is True

    assert env.status() == expected_status

    finalisation = env.finalisation()

    assert finalisation["outcome"] == expected_outcome
    assert finalisation["isFinal"] is True

    evidence = env.evidence()

    assert evidence is not None

    payload = evidence["signedPayload"]

    assert payload["deviceId"] == DEVICE_ID
    assert payload["expectedSenderId"] == "mum"
    assert payload["decision"] == decision

    # Retrieve the actual persistent public key.
    public_key = (
        device_registry.get_device_public_key(
            DEVICE_ID
        )
    )

    assert public_key is not None

    assert verify_signature(
        payload,
        evidence["signature"],
        public_key,
    ) is True

    assert evidence["acceptedAt"] == (
        finalisation["finalisedAt"]
    )

    assert env.policy_count() == 1

    env.receipt_service.create_receipt_for_request\
        .assert_called_once_with(legacy.REQUEST_ID)


# Test 4: Missing authentication token.

def test_missing_authentication(authoritative):

    env, services, client = authoritative

    response = submit_decision(client)

    assert response.status_code == 401

    assert_no_acceptance(env)


# Test 5: Forged authentication token.

def test_forged_authentication(authoritative):

    env, services, client = authoritative

    response = submit_decision(
        client,
        headers={
            "Authorization": "Bearer forged-token"
        },
    )

    assert response.status_code == 401

    assert_no_acceptance(env)


# Test 6: Authenticated but incorrect sender.

def test_wrong_authenticated_sender(authoritative):

    env, services, client = authoritative

    headers = create_session(
        client,
        user_id="alex",
        device_id="device_alex_01",
    )

    response = submit_decision(
        client,
        headers=headers,
    )

    assert response.status_code == 403

    assert_no_acceptance(env)


# Test 7: Device compromised after authentication.

def test_compromised_authenticated_device(
    authoritative,
):

    env, services, client = authoritative

    headers = create_session(client)

    clock.advance_time(2)

    device_registry.mark_device_compromised(
        DEVICE_ID,
        "mum",
    )

    response = submit_decision(
        client,
        headers=headers,
    )

    assert response.status_code == 403

    assert_no_acceptance(env)


# Test 8: Wrong device ownership.

def test_wrong_device_ownership(authoritative):

    env, services, client = authoritative

    response = client.post(
        "/api/demo/session",
        json={
            "userId": "alex",
            "deviceId": DEVICE_ID,
        },
    )

    assert response.status_code == 403

    assert_no_acceptance(env)


# Test 9: Atomic rollback after signing.

def test_authoritative_atomic_rollback(
    authoritative,
):

    env, services, client = authoritative

    headers = create_session(client)

    with patch(
        "decisions.acceptance_workflow.save_finalisation",
        side_effect=RuntimeError(
            "SIMULATED_FINALISATION_FAILURE"
        ),
    ):

        response = submit_decision(
            client,
            headers=headers,
        )

    assert response.status_code == 500

    assert_no_acceptance(env)


# Test 10: Duplicate authenticated submission.

def test_duplicate_authenticated_decision(
    authoritative,
):

    env, services, client = authoritative

    headers = create_session(client)

    first = submit_decision(
        client,
        headers=headers,
    )

    assert first.status_code == 200, first.text

    original = env.finalisation()

    second = submit_decision(
        client,
        headers=headers,
    )

    assert second.status_code == 409

    assert env.finalisation() == original

    assert env.policy_count() == 1

    assert (
        env.request_service.consume_challenge.call_count
        == 1
    )

# Test 11: Membership suspended after authentication.

def test_suspended_authenticated_member(
    authoritative,
):

    env, services, client = authoritative

    headers = create_session(client)

    member = membership_service.get_membership(
        circle_id="circle_perera",
        user_id="mum",
    )

    assert member is not None
    assert member["status"] == "ACTIVE"

    clock.advance_time(2)

    membership_service.update_demo_membership(
        member["memberId"],
        status="SUSPENDED",
        roles=member["roles"],
        permissions=member["permissions"],
        reason="Integration test suspension",
    )

    updated_member = membership_service.get_membership(
        circle_id="circle_perera",
        user_id="mum",
    )

    assert updated_member["status"] == "SUSPENDED"

    response = submit_decision(
        client,
        headers=headers,
    )

    assert response.status_code == 403

    assert_no_acceptance(env)

    env.policy_service.check_eligibility.assert_not_called()


def test_authoritative_signing_circle_forwarded(authoritative):
    env, services, client = authoritative
    headers = create_session(client)
    original = services.identity_service.sign_as_device
    with patch.object(services.identity_service, "sign_as_device", wraps=original) as signer:
        response = submit_decision(client, headers=headers)
    assert response.status_code == 200, response.text
    signer.assert_called_once()
    kwargs = signer.call_args.kwargs
    assert kwargs["circle_id"] == env.details["circleId"]
    assert "circleId" not in kwargs["payload"]
    assert kwargs["connection"] is not None

# Batch 33: Historical trust persistence regression

from contextlib import closing

from app.historical_trust_service import (
    validate_historical_trust_reference,
)

from decisions.historical_trust_store import (
    get_decision_trust,
    save_decision_trust,
)


def read_persisted_trust():
    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        return get_decision_trust(
            request_id=legacy.REQUEST_ID,
            connection=conn,
        )


@pytest.mark.parametrize(
    "decision",
    ["CONFIRMED", "REJECTED"],
)
def test_historical_trust_persisted(
    authoritative,
    decision,
):
    env, services, client = authoritative

    headers = create_session(client)

    response = submit_decision(
        client,
        headers=headers,
        decision=decision,
    )

    assert response.status_code == 200, response.text

    references = read_persisted_trust()

    assert references is not None

    assert set(references) == {
        "signingReference",
        "acceptanceReference",
    }

    signing = references["signingReference"]
    acceptance = references["acceptanceReference"]

    assert signing["userId"] == "mum"
    assert acceptance["userId"] == "mum"

    assert signing["deviceId"] == DEVICE_ID
    assert acceptance["deviceId"] == DEVICE_ID

    assert signing["circleId"] == legacy.CIRCLE_ID
    assert acceptance["circleId"] == legacy.CIRCLE_ID

    assert clock.parse_internal_timestamp(
        signing["observedAt"]
    ) <= clock.parse_internal_timestamp(
        acceptance["observedAt"]
    )

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        for reference in (signing, acceptance):
            assert validate_historical_trust_reference(
                reference=reference,
                user_id="mum",
                member_id=reference["memberId"],
                circle_id=legacy.CIRCLE_ID,
                device_id=DEVICE_ID,
                connection=conn,
            ) is True

    evidence = env.evidence()

    assert set(evidence) == {
        "signedPayload",
        "signature",
        "receivedAt",
        "acceptedAt",
        "policyDecisionId",
    }

    assert verify_signature(
        evidence["signedPayload"],
        evidence["signature"],
        device_registry.get_device_public_key(DEVICE_ID),
    ) is True


def test_historical_trust_duplicate_preservation(
    authoritative,
):
    env, services, client = authoritative

    headers = create_session(client)

    first = submit_decision(
        client,
        headers=headers,
    )

    assert first.status_code == 200, first.text

    original_references = read_persisted_trust()
    original_evidence = env.evidence()
    original_finalisation = env.finalisation()

    assert original_references is not None

    second = submit_decision(
        client,
        headers=headers,
        decision="REJECTED",
    )

    assert second.status_code == 409, second.text

    assert read_persisted_trust() == original_references
    assert env.evidence() == original_evidence
    assert env.finalisation() == original_finalisation

    assert env.policy_count() == 1

    with closing(database.get_connection()) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM decision_historical_trust"
        ).fetchone()[0] == 1


def test_historical_trust_atomic_rollback(
    authoritative,
):
    env, services, client = authoritative

    headers = create_session(client)

    observations = []

    def persist_then_fail(**kwargs):
        save_decision_trust(**kwargs)

        stored = get_decision_trust(
            request_id=kwargs["request_id"],
            connection=kwargs["connection"],
        )

        assert stored is not None

        observations.append(stored)

        raise RuntimeError(
            "FORCED_FAILURE_AFTER_TRUST_PERSISTENCE"
        )

    with patch(
        "decisions.acceptance_workflow.save_decision_trust",
        side_effect=persist_then_fail,
    ) as persistence:

        response = submit_decision(
            client,
            headers=headers,
        )

    assert response.status_code == 500, response.text

    persistence.assert_called_once()

    assert len(observations) == 1

    assert_no_acceptance(env)

    assert read_persisted_trust() is None


def test_historical_trust_survives_later_compromise(
    authoritative,
):
    env, services, client = authoritative

    headers = create_session(client)

    response = submit_decision(
        client,
        headers=headers,
    )

    assert response.status_code == 200, response.text

    original = read_persisted_trust()
    original_evidence = env.evidence()

    assert original is not None

    clock.advance_time(2)

    device_registry.mark_device_compromised(
        DEVICE_ID,
        "mum",
    )

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        for reference in original.values():

            assert validate_historical_trust_reference(
                reference=reference,
                user_id="mum",
                member_id=reference["memberId"],
                circle_id=legacy.CIRCLE_ID,
                device_id=DEVICE_ID,
                connection=conn,
            ) is True

    assert read_persisted_trust() == original
    assert env.evidence() == original_evidence


def test_historical_trust_rejects_wrong_circle(
    authoritative,
):
    env, services, client = authoritative

    headers = create_session(client)

    response = submit_decision(
        client,
        headers=headers,
    )

    assert response.status_code == 200, response.text

    references = read_persisted_trust()

    assert references is not None

    reference = references["acceptanceReference"]

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        assert validate_historical_trust_reference(
            reference=reference,
            user_id="mum",
            member_id=reference["memberId"],
            circle_id="unrelated_circle",
            device_id=DEVICE_ID,
            connection=conn,
        ) is False
