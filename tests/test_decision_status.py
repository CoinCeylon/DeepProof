import pytest
from test_integrated_sender_acceptance import integrated_acceptance
from test_request_repository_integration import integrated_request

@pytest.mark.parametrize("decision", ["CONFIRMED", "REJECTED"])
def test_status_before_and_after_acceptance(integrated_acceptance, decision):
    client, headers, _, request_id, challenge_id, receipt, observations = integrated_acceptance
    path = f"/api/challenges/{challenge_id}/decision-status"
    assert client.get(path).status_code == 401
    pending = client.get(path, headers=headers)
    assert pending.status_code == 200, pending.text
    assert pending.json() == {"requestId": request_id, "challengeId": challenge_id, "state": "PENDING", "decision": None}
    response = client.post(f"/api/challenges/{challenge_id}/decision", headers=headers, json={"decision": decision})
    assert response.status_code == 200, response.text
    count = len(observations)
    result = client.get(path, headers=headers)
    assert result.status_code == 200, result.text
    assert result.json()["state"] == "ACCEPTED"
    assert result.json()["decision"]["value"] == decision
    assert result.json()["decision"]["deviceId"] == "device_mum_01"
    assert result.headers["cache-control"] == "no-store"
    assert len(observations) == count
