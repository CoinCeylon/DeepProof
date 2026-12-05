import hashlib
import re

from decisions.challenge_commitment import (
    generate_challenge_code,
    calculate_challenge_commitment,
    verify_challenge_commitment,
)
from decisions.validation import DecisionValidationException
from shared.schemas import DecisionError


def expect_invalid(code, commitment):
    try:
        verify_challenge_commitment(code, commitment)
    except DecisionValidationException as exc:
        assert exc.code == DecisionError.CHALLENGE_INVALID
        return

    raise AssertionError("Invalid commitment was accepted")


# Test 1: Generate exactly 16 random bytes
code = generate_challenge_code()

assert isinstance(code, bytes)
assert len(code) == 16
print("Test 1 passed: Secure 16-byte code generated")


# Test 2: Commitment is lowercase SHA-256 hex
commitment = calculate_challenge_commitment(code)

assert re.fullmatch(r"[0-9a-f]{64}", commitment)
print("Test 2 passed: Correct commitment format")


# Test 3: Valid commitment verifies
assert verify_challenge_commitment(code, commitment)
print("Test 3 passed: Valid commitment verified")


# Test 4: Modified challenge code is rejected
modified_code = bytes([code[0] ^ 1]) + code[1:]

expect_invalid(modified_code, commitment)
print("Test 4 passed: Modified code rejected")


# Test 5: Modified commitment is rejected
modified_commitment = (
    ("0" if commitment[0] != "0" else "1")
    + commitment[1:]
)

expect_invalid(code, modified_commitment)
print("Test 5 passed: Modified commitment rejected")


# Test 6: Invalid commitment format is rejected
expect_invalid(code, "invalid-hash")
print("Test 6 passed: Invalid format rejected")


# Test 7: Challenge codes must contain exactly 16 bytes
try:
    calculate_challenge_commitment(b"too-short")
except ValueError:
    print("Test 7 passed: Invalid code length rejected")
else:
    raise AssertionError("Invalid code length was accepted")


# Test 8: Check against independent SHA-256 calculation
known_code = bytes(range(16))

expected = hashlib.sha256(
    b"DeepProof:challenge:v1:" + known_code
).hexdigest()

actual = calculate_challenge_commitment(known_code)

assert actual == expected
print("Test 8 passed: Commitment formula verified")


# Test 9: Two random challenges should differ
another_code = generate_challenge_code()

assert code != another_code
assert commitment != calculate_challenge_commitment(another_code)
print("Test 9 passed: Different challenges produce different commitments")


print("\nAll 9 challenge commitment tests passed!")
