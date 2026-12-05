from fastapi.testclient import TestClient

from main import app


client = TestClient(app)


# Test 1: New outcome endpoint exists but is disabled.
response = client.get(
    "/api/requests/req_001/result"
)

assert response.status_code == 503
assert response.json()["detail"]["code"] == "INTEGRATION_PENDING"

print("Test 1 passed: Outcome retrieval safely blocked")


# Test 2: Old outcome endpoint is removed.
response = client.get(
    "/api/requests/req_001/outcome"
)

assert response.status_code == 404

print("Test 2 passed: Old outcome endpoint removed")


# Test 3: Another request also remains blocked.
response = client.get(
    "/api/requests/req_002/result"
)

assert response.status_code == 503

print("Test 3 passed: Other request retrieval blocked")


print("\nAll 3 outcome API tests passed!")
