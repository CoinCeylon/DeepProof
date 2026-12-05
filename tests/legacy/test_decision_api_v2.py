from fastapi.testclient import TestClient

from main import app


client = TestClient(app)


# Test 1: Valid decision must remain blocked.
response = client.post(
    "/api/challenges/ch_001/decision",
    json={"decision": "CONFIRMED"},
)

assert response.status_code == 503
assert response.json()["detail"]["code"] == "INTEGRATION_PENDING"

print("Test 1 passed: Decision submission blocked")


# Test 2: Rejection must also remain blocked.
response = client.post(
    "/api/challenges/ch_001/decision",
    json={"decision": "REJECTED"},
)

assert response.status_code == 503

print("Test 2 passed: Rejection submission blocked")


# Test 3: Invalid decision must be rejected.
response = client.post(
    "/api/challenges/ch_001/decision",
    json={"decision": "APPROVED"},
)

assert response.status_code == 422

print("Test 3 passed: Invalid decision rejected")


# Test 4: Old endpoint must not exist.
response = client.post(
    "/api/requests/req_001/decision",
    json={"decision": "CONFIRMED"},
)

assert response.status_code == 404

print("Test 4 passed: Old endpoint removed")


print("\nAll 4 decision API tests passed!")
