from copy import deepcopy

from decisions.challenge import verify_challenge_binding
from decisions.challenge_commitment import (
    calculate_challenge_commitment,
)
from decisions.validation import DecisionValidationException
from shared.schemas import DecisionError


# Generate a deterministic commitment for testing only.
# The raw code is not passed to the validation function.
commitment = calculate_challenge_commitment(
    bytes(range(16))
)

REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)

CHALLENGE_ID = (
    "ch_550e8400-e29b-41d4-a716-446655440001"
)


request = {
    "requestId": REQUEST_ID,
    "requestHash": "a" * 64,
    "requesterId": "alex",
    "expectedSenderId": "mum",
}

challenge = {
    "challengeId": CHALLENGE_ID,
    "requestId": REQUEST_ID,
    "requestHash": "a" * 64,
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "challengeCommitment": commitment,
    "expiresAt": "2026-11-23T12:10:00Z",
    "state": "issued",
}

signed_payload = {
    "requestId": REQUEST_ID,
    "requestHash": "a" * 64,
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "challengeId": CHALLENGE_ID,
    "challengeCommitment": commitment,
    "expiresAt": "2026-11-23T12:10:00Z",
}


def expect_error(expected_error, r=None, c=None, p=None):
    try:
        verify_challenge_binding(
            request=r if r is not None else request,
            challenge=c if c is not None else challenge,
            signed_payload=p if p is not None else signed_payload,
        )

    except DecisionValidationException as exc:
        assert exc.code == expected_error, (
            f"Expected {expected_error}, got {exc.code}"
        )
        return

    raise AssertionError(
        f"Expected {expected_error}, but verification succeeded"
    )


# Test 1: Correct binding succeeds without raw code
assert verify_challenge_binding(
    request,
    challenge,
    signed_payload,
)
print("Test 1 passed: Valid challenge binding")


# Test 2: Wrong challenge request ID
changed = deepcopy(challenge)
changed["requestId"] = "req_other"

expect_error(
    DecisionError.INVALID_REQUEST,
    c=changed,
)
print("Test 2 passed: Wrong challenge request rejected")


# Test 3: Wrong request hash in challenge
changed = deepcopy(challenge)
changed["requestHash"] = "b" * 64

expect_error(
    DecisionError.REQUEST_HASH_MISMATCH,
    c=changed,
)
print("Test 3 passed: Wrong request hash rejected")


# Test 4: Wrong requester
changed = deepcopy(signed_payload)
changed["requesterId"] = "attacker"

expect_error(
    DecisionError.INVALID_REQUEST,
    p=changed,
)
print("Test 4 passed: Wrong requester rejected")


# Test 5: Wrong expected sender
changed = deepcopy(signed_payload)
changed["expectedSenderId"] = "kamal"

expect_error(
    DecisionError.INVALID_REQUEST,
    p=changed,
)
print("Test 5 passed: Wrong expected sender rejected")


# Test 6: Wrong challenge ID
changed = deepcopy(signed_payload)
changed["challengeId"] = "ch_other"

expect_error(
    DecisionError.INVALID_REQUEST,
    p=changed,
)
print("Test 6 passed: Wrong challenge ID rejected")


# Test 7: Modified signed commitment
changed = deepcopy(signed_payload)
changed["challengeCommitment"] = "b" * 64

expect_error(
    DecisionError.INVALID_REQUEST,
    p=changed,
)
print("Test 7 passed: Modified commitment rejected")


# Test 8: Missing authoritative stored commitment
changed = deepcopy(challenge)
del changed["challengeCommitment"]

expect_error(
    DecisionError.INVALID_REQUEST,
    c=changed,
)
print("Test 8 passed: Missing stored commitment rejected")


# Test 9: Modified expiry
changed = deepcopy(signed_payload)
changed["expiresAt"] = "2026-11-23T12:20:00Z"

expect_error(
    DecisionError.INVALID_REQUEST,
    p=changed,
)
print("Test 9 passed: Modified expiry rejected")


# Test 10: Wrong stored commitment
changed = deepcopy(challenge)
changed["challengeCommitment"] = "c" * 64

expect_error(
    DecisionError.INVALID_REQUEST,
    c=changed,
)
print("Test 10 passed: Wrong stored commitment rejected")


# Test 11: Missing signed commitment
changed = deepcopy(signed_payload)
del changed["challengeCommitment"]

expect_error(
    DecisionError.INVALID_REQUEST,
    p=changed,
)
print("Test 11 passed: Missing signed commitment rejected")


# Test 12: Null stored commitment
changed = deepcopy(challenge)
changed["challengeCommitment"] = None

expect_error(
    DecisionError.INVALID_REQUEST,
    c=changed,
)
print("Test 12 passed: Null stored commitment rejected")


# Test 13: Malformed signed commitment
changed = deepcopy(signed_payload)
changed["challengeCommitment"] = "invalid"

expect_error(
    DecisionError.INVALID_REQUEST,
    p=changed,
)
print("Test 13 passed: Malformed signed commitment rejected")


# Test 14: Malformed stored commitment
changed = deepcopy(challenge)
changed["challengeCommitment"] = "invalid"

expect_error(
    DecisionError.INVALID_REQUEST,
    c=changed,
)
print("Test 14 passed: Malformed stored commitment rejected")


# Test 15: Uppercase signed commitment
changed = deepcopy(signed_payload)
changed["challengeCommitment"] = commitment.upper()

expect_error(
    DecisionError.INVALID_REQUEST,
    p=changed,
)
print("Test 15 passed: Uppercase signed commitment rejected")


# Test 16: Uppercase stored commitment
changed = deepcopy(challenge)
changed["challengeCommitment"] = commitment.upper()

expect_error(
    DecisionError.INVALID_REQUEST,
    c=changed,
)
print("Test 16 passed: Uppercase stored commitment rejected")


# Test 17: Numeric signed commitment
changed = deepcopy(signed_payload)
changed["challengeCommitment"] = 123

expect_error(
    DecisionError.INVALID_REQUEST,
    p=changed,
)
print("Test 17 passed: Numeric signed commitment rejected")


# Test 18: Numeric stored commitment
changed = deepcopy(challenge)
changed["challengeCommitment"] = 123

expect_error(
    DecisionError.INVALID_REQUEST,
    c=changed,
)
print("Test 18 passed: Numeric stored commitment rejected")


# Test 19: Incorrect requester in challenge record
changed = deepcopy(challenge)
changed["requesterId"] = "kamal"

expect_error(
    DecisionError.INVALID_REQUEST,
    c=changed,
)
print("Test 19 passed: Incorrect challenge requester rejected")


# Test 20: Incorrect sender in challenge record
changed = deepcopy(challenge)
changed["expectedSenderId"] = "dilini"

expect_error(
    DecisionError.INVALID_REQUEST,
    c=changed,
)
print("Test 20 passed: Incorrect challenge sender rejected")


# Test 21: Modified signed request hash
changed = deepcopy(signed_payload)
changed["requestHash"] = "c" * 64

expect_error(
    DecisionError.INVALID_REQUEST,
    p=changed,
)
print("Test 21 passed: Modified signed request hash rejected")


# Test 22: Modified signed request ID
changed = deepcopy(signed_payload)
changed["requestId"] = "req_other"

expect_error(
    DecisionError.INVALID_REQUEST,
    p=changed,
)
print("Test 22 passed: Modified signed request ID rejected")


# Test 23: Non-ASCII identity handled safely
changed = deepcopy(signed_payload)
changed["expectedSenderId"] = "අම්මා"

expect_error(
    DecisionError.INVALID_REQUEST,
    p=changed,
)
print("Test 23 passed: Non-ASCII identity mismatch rejected")


# Test 24: Identical but malformed commitments
changed_challenge = deepcopy(challenge)
changed_payload = deepcopy(signed_payload)

changed_challenge["challengeCommitment"] = "invalid"
changed_payload["challengeCommitment"] = "invalid"

expect_error(
    DecisionError.INVALID_REQUEST,
    c=changed_challenge,
    p=changed_payload,
)
print("Test 24 passed: Matching malformed commitments rejected")


print("\nAll 24 challenge binding tests passed!")