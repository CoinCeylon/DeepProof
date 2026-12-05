from fastapi.testclient import TestClient

from main import app


client = TestClient(app)


# Test 1: Request review must remain disabled.
response = client.get(
    "/api/requests/req_001/review"
)

assert response.status_code == 503
assert response.json()["detail"]["code"] == "INTEGRATION_PENDING"

print("Test 1 passed: Review access safely blocked")


# Test 2: Another request must also remain blocked.
response = client.get(
    "/api/requests/req_002/review"
)

assert response.status_code == 503

print("Test 2 passed: Other request access blocked")


# Test 3: No request details should be exposed.
response = client.get(
    "/api/requests/req_001/review"
)

response_body = response.json()

assert "expectedSenderId" not in response_body
assert "amountMinor" not in response_body
assert "destinationAccount" not in response_body

print("Test 3 passed: Sensitive request details hidden")


print("\nAll 3 Review API tests passed!")
