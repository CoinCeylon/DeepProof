from shared.canonical import canonical_serialize, sha256_hash

payload1 = {
    "version": 1,
    "requestId": "REQ-001",
    "decision": "CONFIRMED",
    "deviceId": "DEVICE-MUM-PHONE"
}

payload2 = {
    "deviceId": "DEVICE-MUM-PHONE",
    "decision": "CONFIRMED",
    "requestId": "REQ-001",
    "version": 1
}

# Same data, different key order
hash1 = sha256_hash(payload1)
hash2 = sha256_hash(payload2)

assert hash1 == hash2
print("Test 1 passed: Key order does not change hash")

# Hash format
assert len(hash1) == 64
assert hash1 == hash1.lower()
print("Test 2 passed: SHA-256 lowercase hex")

# Canonical serialization
assert canonical_serialize(payload1) == canonical_serialize(payload2)
print("Test 3 passed: RFC 8785 serialization is consistent")

# Modified decision
changed = {**payload1, "decision": "REJECTED"}
assert sha256_hash(changed) != hash1
print("Test 4 passed: Modified decision changes hash")

print("\nAll 4 shared hashing tests passed!")
print("Shared test hash:", hash1)
