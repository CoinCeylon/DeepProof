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
