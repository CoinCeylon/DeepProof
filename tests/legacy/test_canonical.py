from shared.canonical import canonical_serialize, sha256_hash


data1 = {
    "requestId": "REQ-001",
    "decision": "CONFIRMED",
}

data2 = {
    "decision": "CONFIRMED",
    "requestId": "REQ-001",
}

data3 = {
    "requestId": "REQ-001",
    "decision": "REJECTED",
}


assert canonical_serialize(data1) == canonical_serialize(data2)
assert sha256_hash(data1) == sha256_hash(data2)
assert sha256_hash(data1) != sha256_hash(data3)

print("All 3 canonical serialization tests passed!")
