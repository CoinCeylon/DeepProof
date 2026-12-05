from copy import deepcopy

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from shared.signatures import (
    sign_with_test_key,
    verify_signature,
)


private_key = Ed25519PrivateKey.generate()

public_key = private_key.public_key()

payload = {
    "version": 1,
    "requestId": "req_test",
    "decision": "CONFIRMED",
    "policyVersion": 1,
    "challengeCommitment": "a" * 64,
}


signature = sign_with_test_key(
    payload,
    private_key,
)


assert verify_signature(
    payload,
    signature,
    public_key,
)

print("Test 1 passed: Valid signature")


for field, value in (
    ("decision", "REJECTED"),
    ("requestId", "req_other"),
    ("policyVersion", 2),
    ("challengeCommitment", "b" * 64),
):

    changed = deepcopy(payload)
    changed[field] = value

    assert not verify_signature(
        changed,
        signature,
        public_key,
    )

print("Test 2 passed: Signed field tampering rejected")


wrong_key = (
    Ed25519PrivateKey.generate().public_key()
)

assert not verify_signature(
    payload,
    signature,
    wrong_key,
)

print("Test 3 passed: Wrong key rejected")


assert not verify_signature(
    payload,
    "invalid-signature",
    public_key,
)

print("Test 4 passed: Invalid signature rejected")


print("\nAll 4 signature security tests passed!")