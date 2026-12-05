from shared.canonical import (
    canonical_serialize,
    sha256_hash,
)

from decisions.integrity import (
    build_canonical_request_payload,
    verify_request_integrity,
)


# Person 2's official v5 request hash test vector.
request = {
    "schemaVersion": "1.1",
    "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
    "circleId": "circle_perera",
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "channel": "email",
    "requestType": "money",
    "amountMinor": 485000,
    "currency": "USD",
    "recipientName": "Northbridge Supplies",
    "destinationAccount": "example-account",
    "description": "Please confirm the request to transfer USD 4,850.00 to Northbridge Supplies for invoice NB-208.",
    "policyVersion": 1,
    "createdAt": "2026-11-23T12:00:00Z",
}


# Expected canonical JSON supplied by Person 2.
expected_canonical_json = (
    '{"amountMinor":485000,'
    '"channel":"email",'
    '"circleId":"circle_perera",'
    '"createdAt":"2026-11-23T12:00:00Z",'
    '"currency":"USD",'
    '"description":"Please confirm the request to transfer USD 4,850.00 to Northbridge Supplies for invoice NB-208.",'
    '"destinationAccount":"example-account",'
    '"expectedSenderId":"mum",'
    '"policyVersion":1,'
    '"recipientName":"Northbridge Supplies",'
    '"requestId":"req_550e8400-e29b-41d4-a716-446655440000",'
    '"requestType":"money",'
    '"requesterId":"alex",'
    '"schemaVersion":"1.1"}'
)


# Expected SHA-256 hash supplied by Person 2.
expected_hash = (
    "ab1d301ab1f6e503e9a2257a3895e689b"
    "c2bbb5556d61b21e1be287e1b4d07c7"
)


canonical_payload = build_canonical_request_payload(request)

canonical_bytes = canonical_serialize(canonical_payload)

calculated_hash = sha256_hash(canonical_payload)


print("Canonical JSON:")
print(canonical_bytes.decode("utf-8"))

print("\nImmutable fields:", len(canonical_payload))

print("\nExpected hash:")
print(expected_hash)

print("\nCalculated hash:")
print(calculated_hash)


# Test 1: Exactly 14 immutable fields.
assert len(canonical_payload) == 14
print("\nTest 1 passed: Exactly 14 immutable fields")


# Test 2: Exact canonical UTF-8 bytes.
assert canonical_bytes == expected_canonical_json.encode("utf-8")
print("Test 2 passed: Canonical bytes match v5 vector")


# Test 3: Expected SHA-256 hash.
assert calculated_hash == expected_hash
print("Test 3 passed: SHA-256 hash matches v5 vector")


# Test 4: Request integrity verification.
assert verify_request_integrity(
    request,
    expected_hash,
)
print("Test 4 passed: Request integrity verified")


print("\nSUCCESS: Person 2's v5 request hash test vector matches.")