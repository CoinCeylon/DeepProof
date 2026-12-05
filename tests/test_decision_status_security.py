from contextlib import closing
from unittest.mock import patch

import pytest

from app import database, clock, device_registry
from test_integrated_sender_acceptance import integrated_acceptance
from test_request_repository_integration import integrated_request


def test_status_requires_authentication(integrated_acceptance):
    client, _, _, _, challenge_id, _, _ = integrated_acceptance
    response = client.get(
        f"/api/challenges/{challenge_id}/decision-status"
    )
    assert response.status_code == 401


def test_status_denies_requester(integrated_acceptance):
    client, _, _, _, challenge_id, _, _ = integrated_acceptance

    session = client.post(
        "/api/demo/session",
        json={
            "userId": "alex",
            "deviceId": "device_alex_01",
        },
    )

    assert session.status_code == 200, session.text

    headers = {
        "Authorization": "Bearer " + session.json()["accessToken"]
    }

    response = client.get(
        f"/api/challenges/{challenge_id}/decision-status",
        headers=headers,
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "ACCESS_DENIED"


def test_status_missing_challenge(integrated_acceptance):
    client, headers, _, _, _, _, _ = integrated_acceptance

    response = client.get(
        "/api/challenges/ch_00000000-0000-4000-8000-000000000001/decision-status",
        headers=headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "CHALLENGE_NOT_FOUND"


def test_status_untrusted_device(integrated_acceptance):
    client, headers, _, _, challenge_id, _, _ = integrated_acceptance

    clock.advance_time(2)

    device_registry.mark_device_compromised(
        "device_mum_01",
        "mum",
    )

    response = client.get(
        f"/api/challenges/{challenge_id}/decision-status",
        headers=headers,
    )

    assert response.status_code in (401, 403)


def test_status_expired_without_mutation(integrated_acceptance):
    client, headers, service, request_id, challenge_id, receipt, _ = (
        integrated_acceptance
    )

    clock.advance_time(601)

    response = client.get(
        f"/api/challenges/{challenge_id}/decision-status",
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["state"] == "EXPIRED"
    assert response.json()["decision"] is None

    assert service.get_request(request_id)["status"] == "delivered"
    assert service.get_challenge(challenge_id)["state"] == "issued"

    receipt.create_receipt_for_request.assert_not_called()


@pytest.mark.parametrize("decision", ["CONFIRMED", "REJECTED"])
def test_status_historical_after_expiry(
    integrated_acceptance,
    decision,
):
    client, headers, _, _, challenge_id, receipt, _ = integrated_acceptance

    response = client.post(
        f"/api/challenges/{challenge_id}/decision",
        headers=headers,
        json={"decision": decision},
    )

    assert response.status_code == 200, response.text

    clock.advance_time(601)

    response = client.get(
        f"/api/challenges/{challenge_id}/decision-status",
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["state"] == "ACCEPTED"
    assert response.json()["decision"]["value"] == decision

    receipt.create_receipt_for_request.assert_called_once()


def test_status_read_only(integrated_acceptance):
    client, headers, _, _, challenge_id, receipt, _ = integrated_acceptance

    tables = ("decisions", "finalisations", "test_policy_records")

    def snapshot():
        with closing(database.get_connection()) as conn:
            return {
                table: conn.execute(
                    f"SELECT COUNT(*) FROM {table}"
                ).fetchone()[0]
                for table in tables
            }

    before = snapshot()

    for _ in range(3):
        response = client.get(
            f"/api/challenges/{challenge_id}/decision-status",
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["state"] == "PENDING"
        assert response.headers["cache-control"] == "no-store"

    assert snapshot() == before
    receipt.create_receipt_for_request.assert_not_called()


def test_status_rejects_missing_accepted_evidence(integrated_acceptance):
    client, headers, _, _, challenge_id, _, _ = integrated_acceptance

    response = client.post(
        f"/api/challenges/{challenge_id}/decision",
        headers=headers,
        json={"decision": "CONFIRMED"},
    )

    assert response.status_code == 200, response.text

    with patch(
        "decisions.decision_status.get_accepted_sender_decision",
        return_value=None,
    ):
        response = client.get(
            f"/api/challenges/{challenge_id}/decision-status",
            headers=headers,
        )

    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "INTERNAL_ERROR"


@pytest.mark.parametrize(
    "request_status,challenge_state,expected",
    [
        ("cancelled", "cancelled", "CANCELLED"),
        ("expired", "expired", "EXPIRED"),
        ("created", "issued", "CLOSED"),
    ],
)
def test_status_terminal_lifecycle(
    integrated_acceptance,
    request_status,
    challenge_state,
    expected,
):
    client, headers, service, request_id, challenge_id, receipt, _ = (
        integrated_acceptance
    )

    request = dict(service.get_request(request_id))
    challenge = dict(service.get_challenge(challenge_id))

    request["status"] = request_status
    challenge["state"] = challenge_state

    with (
        patch.object(service.__class__, "get_request", return_value=request),
        patch.object(service.__class__, "get_challenge", return_value=challenge),
    ):
        response = client.get(
            f"/api/challenges/{challenge_id}/decision-status",
            headers=headers,
        )

    assert response.status_code == 200, response.text
    assert response.json()["state"] == expected
    assert response.json()["decision"] is None

    receipt.create_receipt_for_request.assert_not_called()
