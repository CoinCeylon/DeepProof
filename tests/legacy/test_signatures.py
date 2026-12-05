from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from shared.signatures import (
    sign_with_test_key,
    verify_signature,
)


# Temporary device keypair for testing
private_key = Ed25519PrivateKey.generate()
public_key = private_key.public_key()

# Example Mum decision
decision = {
    "version": 1,
    "requestId": "REQ-001",
    "decision": "CONFIRMED",
    "deviceId": "DEVICE-MUM-PHONE",
}

# Test 1: Sign and verify
signature = sign_with_test_key(
    decision,
    private_key,
)

assert verify_signature(
    decision,
    signature,
    public_key,
)

print("Test 1 passed: Valid signature")


# Test 2: Changed decision must fail
tampered_decision = {
    **decision,
    "decision": "REJECTED",
}

assert not verify_signature(
    tampered_decision,
    signature,
    public_key,
)

print("Test 2 passed: Tampered decision rejected")


# Test 3: Wrong device key must fail
wrong_private_key = Ed25519PrivateKey.generate()
wrong_public_key = wrong_private_key.public_key()

assert not verify_signature(
    decision,
    signature,
    wrong_public_key,
)

print("Test 3 passed: Wrong public key rejected")


# Test 4: Invalid signature must fail
assert not verify_signature(
    decision,
    "invalid-signature",
    public_key,
)

print("Test 4 passed: Invalid signature rejected")


print("\nAll 4 signature tests passed!")
