from copy import deepcopy
from datetime import datetime, timezone

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from decisions.challenge_commitment import (
    calculate_challenge_commitment,
)
from decisions.decision_pipeline import validate_signed_decision
from decisions.integrity import build_canonical_request_payload
from decisions.validation import DecisionValidationException
from shared.canonical import sha256_hash
from shared.schemas import DecisionError
from shared.signatures import sign_with_test_key


NOW = datetime(2026, 11, 23, 12, 5, tzinfo=timezone.utc)

request_details = {
    "schemaVersion": "1.1",
    "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
    "circleId": "circle_perera",
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "channel": "voice",
    "requestType": "money",
    "amountMinor": 5000000,
    "currency": "LKR",
    "recipientName": "Nirmala",
    "destinationAccount": "example-account",
    "description": "Please transfer Rs. 50,000 urgently",
    "policyVersion": 1,
    "createdAt": "2026-11-23T12:00:00Z",
}

request_hash = sha256_hash(
    build_canonical_request_payload(request_details)
)

request = {
    **request_details,
    "requestHash": request_hash,
    "status": "delivered",
    "acceptedDecision": None,
    "earlyCorroborationRequestedAt": None,
}

# Deterministic challenge bytes for testing only.
# The raw bytes are not passed to the decision pipeline.
commitment = calculate_challenge_commitment(
    bytes(range(16))
)

challenge = {
    "schemaVersion": "1.0",
    "challengeId": "ch_550e8400-e29b-41d4-a716-446655440001",
    "requestId": request["requestId"],
    "requestHash": request_hash,
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "challengeCommitment": commitment,
    "issuedAt": "2026-11-23T12:00:00Z",
    "expiresAt": "2026-11-23T12:10:00Z",
    "state": "issued",
}

device = {
    "deviceId": "device_mum",
    "ownerId": "mum",
    "status": "ACTIVE",
    "registeredAt": "2026-11-23T11:00:00Z",
    "suspendedAt": None,
}

payload = {
    "version": 1,
    "requestId": request["requestId"],
    "requestHash": request_hash,
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "deviceId": "device_mum",
    "decision": "CONFIRMED",
    "challengeId": challenge["challengeId"],
    "challengeCommitment": commitment,
    "policyVersion": 1,
    "expiresAt": "2026-11-23T12:10:00Z",
    "signedAt": "2026-11-23T12:05:00Z",
}

private_key = Ed25519PrivateKey.generate()
public_key = private_key.public_key()


def check(
    *,
    r=None,
    c=None,
    d=None,
    p=None,
    details=None,
    user_id="mum",
    now=NOW,
    signing_key=None,
    signature_override=None,
):
    actual_payload = p if p is not None else payload

    if signature_override is not None:
        signature = signature_override
    else:
        signature = sign_with_test_key(
            actual_payload,
            signing_key if signing_key is not None else private_key,
        )

    return validate_signed_decision(
        request=r if r is not None else request,
        challenge=c if c is not None else challenge,
        device=d if d is not None else device,
        request_details=(
            details if details is not None else request_details
        ),
        signed_payload=actual_payload,
        signature_b64=signature,
        public_key=public_key,
        current_user_id=user_id,
        current_time=now,
    )


def expect_error(expected, **kwargs):
    try:
        check(**kwargs)

    except DecisionValidationException as exc:
        assert exc.code == expected, (
            f"Expected {expected}, got {exc.code}"
        )
        return

    raise AssertionError(
        f"Expected {expected}, but validation succeeded"
    )


# Test 1: Valid signed confirmation.
assert check()
print("Test 1 passed: Valid signed confirmation")


# Test 2: Wrong authenticated sender.
expect_error(
    DecisionError.UNAUTHORISED_SENDER,
    user_id="alex",
)
print("Test 2 passed: Wrong sender rejected")


# Test 3: Wrong device owner.
wrong_device = deepcopy(device)
wrong_device["ownerId"] = "kamal"

expect_error(
    DecisionError.UNAUTHORISED_SENDER,
    d=wrong_device,
)
print("Test 3 passed: Wrong device owner rejected")


# Test 4: Suspended device.
suspended = deepcopy(device)
suspended["status"] = "SUSPENDED"

expect_error(
    DecisionError.DEVICE_NOT_TRUSTED,
    d=suspended,
)
print("Test 4 passed: Suspended device rejected")


# Test 5: Expired challenge.
expired = deepcopy(challenge)
expired["expiresAt"] = "2026-11-23T12:04:00Z"

expect_error(
    DecisionError.CHALLENGE_EXPIRED,
    c=expired,
)
print("Test 5 passed: Expired challenge rejected")


# Test 6: Used challenge.
used = deepcopy(challenge)
used["state"] = "used"

expect_error(
    DecisionError.CHALLENGE_ALREADY_USED,
    c=used,
)
print("Test 6 passed: Used challenge rejected")


# Test 7: Request tampering.
tampered = deepcopy(request_details)
tampered["amountMinor"] = 9000000

expect_error(
    DecisionError.REQUEST_HASH_MISMATCH,
    details=tampered,
)
print("Test 7 passed: Request tampering detected")


# Test 8: Wrong signing key.
wrong_key = Ed25519PrivateKey.generate()

expect_error(
    DecisionError.INVALID_SIGNATURE,
    signing_key=wrong_key,
)
print("Test 8 passed: Invalid signature rejected")


# Test 9: Duplicate direct decision.
answered = deepcopy(request)
answered["acceptedDecision"] = "CONFIRMED"

expect_error(
    DecisionError.DECISION_ALREADY_ACCEPTED,
    r=answered,
)
print("Test 9 passed: Duplicate decision rejected")


# Test 10: Modified signed challenge commitment.
wrong_payload = deepcopy(payload)
wrong_payload["challengeCommitment"] = "b" * 64

expect_error(
    DecisionError.INVALID_REQUEST,
    p=wrong_payload,
)
print("Test 10 passed: Invalid commitment rejected")


# Test 11: Valid signed rejection.
rejected_payload = deepcopy(payload)
rejected_payload["decision"] = "REJECTED"

assert check(p=rejected_payload)
print("Test 11 passed: Valid signed rejection")


# Test 12: Correctly signed but incorrect policyVersion.
wrong_policy = deepcopy(payload)
wrong_policy["policyVersion"] = 2

expect_error(
    DecisionError.INVALID_REQUEST,
    p=wrong_policy,
)
print("Test 12 passed: Signed policy mismatch rejected")


# Test 13: Missing signed policyVersion.
missing_policy = deepcopy(payload)
del missing_policy["policyVersion"]

expect_error(
    DecisionError.INVALID_REQUEST,
    p=missing_policy,
)
print("Test 13 passed: Missing signed policyVersion rejected")


# Test 14: Invalid signed policyVersion types and values.
for invalid_version in (
    0,
    -1,
    "1",
    True,
    1.0,
    None,
    9007199254740992,
):
    invalid_policy = deepcopy(payload)
    invalid_policy["policyVersion"] = invalid_version

    expect_error(
        DecisionError.INVALID_REQUEST,
        p=invalid_policy,
        signature_override="invalid-test-signature",
    )

print("Test 14 passed: Invalid signed policy versions rejected")

# Test 15: Authoritative request policyVersion mismatch.
wrong_request_policy = deepcopy(request)
wrong_request_policy["policyVersion"] = 2

expect_error(
    DecisionError.INVALID_REQUEST,
    r=wrong_request_policy,
)
print("Test 15 passed: Request policy mismatch rejected")


# Test 16: Missing authoritative request policyVersion.
missing_request_policy = deepcopy(request)
del missing_request_policy["policyVersion"]

expect_error(
    DecisionError.INVALID_REQUEST,
    r=missing_request_policy,
)
print("Test 16 passed: Missing request policyVersion rejected")


# Test 17: Canonical request policyVersion tampering.
tampered_policy_details = deepcopy(request_details)
tampered_policy_details["policyVersion"] = 2

expect_error(
    DecisionError.REQUEST_HASH_MISMATCH,
    details=tampered_policy_details,
)
print("Test 17 passed: Canonical policy tampering detected")


# Test 18: Missing authoritative stored commitment.
missing_commitment = deepcopy(challenge)
del missing_commitment["challengeCommitment"]

expect_error(
    DecisionError.INVALID_REQUEST,
    c=missing_commitment,
)
print("Test 18 passed: Missing stored commitment rejected")


# Test 19: Malformed authoritative stored commitment.
malformed_commitment = deepcopy(challenge)
malformed_commitment["challengeCommitment"] = "invalid"

expect_error(
    DecisionError.INVALID_REQUEST,
    c=malformed_commitment,
)
print("Test 19 passed: Malformed stored commitment rejected")


# Test 20: Exact expiry boundary is rejected.
exact_expiry = datetime(
    2026, 11, 23, 12, 10, 0,
    tzinfo=timezone.utc,
)

expect_error(
    DecisionError.CHALLENGE_EXPIRED,
    now=exact_expiry,
)
print("Test 20 passed: Exact expiry boundary rejected")


# Test 21: One second before expiry is accepted.
before_expiry = datetime(
    2026, 11, 23, 12, 9, 59,
    tzinfo=timezone.utc,
)

late_payload = deepcopy(payload)
late_payload["signedAt"] = "2026-11-23T12:09:59Z"

assert check(
    p=late_payload,
    now=before_expiry,
)
print("Test 21 passed: Pre-expiry validation accepted")


# Test 22: Signing before challenge issuance is rejected.
early_payload = deepcopy(payload)
early_payload["signedAt"] = "2026-11-23T11:59:59Z"

expect_error(
    DecisionError.CHALLENGE_EXPIRED,
    p=early_payload,
)
print("Test 22 passed: Pre-issuance signing rejected")


# Test 23: Future signing timestamp is rejected.
future_payload = deepcopy(payload)
future_payload["signedAt"] = "2026-11-23T12:06:00Z"

expect_error(
    DecisionError.CHALLENGE_EXPIRED,
    p=future_payload,
)
print("Test 23 passed: Future signing timestamp rejected")


# Test 24: Naive server timestamp is rejected.
naive_time = datetime(
    2026, 11, 23, 12, 5, 0
)

expect_error(
    DecisionError.INVALID_REQUEST,
    now=naive_time,
)
print("Test 24 passed: Naive server timestamp rejected")


# Test 25: Unknown challenge state is rejected.
unknown_state = deepcopy(challenge)
unknown_state["state"] = "unknown"

expect_error(
    DecisionError.INVALID_REQUEST,
    c=unknown_state,
)
print("Test 25 passed: Unknown challenge state rejected")


# Test 26: Request metadata inconsistent with canonical details.
wrong_metadata = deepcopy(request)
wrong_metadata["requesterId"] = "dilini"

expect_error(
    DecisionError.INVALID_REQUEST,
    r=wrong_metadata,
)
print("Test 26 passed: Request metadata mismatch rejected")


# Test 27: Signed device identity mismatch.
wrong_device_payload = deepcopy(payload)
wrong_device_payload["deviceId"] = "device_kamal"

expect_error(
    DecisionError.UNAUTHORISED_SENDER,
    p=wrong_device_payload,
)
print("Test 27 passed: Signed device mismatch rejected")


# Test 28: Payload modified after signing.
original_signature = sign_with_test_key(
    payload,
    private_key,
)

modified_after_signing = deepcopy(payload)
modified_after_signing["decision"] = "REJECTED"

expect_error(
    DecisionError.INVALID_SIGNATURE,
    p=modified_after_signing,
    signature_override=original_signature,
)
print("Test 28 passed: Post-signing tampering detected")


# Test 29: Noncanonical stored timestamp format.
invalid_timestamp = deepcopy(challenge)
invalid_timestamp["issuedAt"] = "2026-11-23T12:0:00Z"

expect_error(
    DecisionError.INVALID_REQUEST,
    c=invalid_timestamp,
)
print("Test 29 passed: Noncanonical timestamp rejected")


# Test 30: Consistent policyVersion 2 is accepted.
version_two_details = deepcopy(request_details)
version_two_details["policyVersion"] = 2

version_two_hash = sha256_hash(
    build_canonical_request_payload(
        version_two_details
    )
)

version_two_request = deepcopy(request)
version_two_request["policyVersion"] = 2
version_two_request["requestHash"] = version_two_hash

version_two_challenge = deepcopy(challenge)
version_two_challenge["requestHash"] = version_two_hash

version_two_payload = deepcopy(payload)
version_two_payload["policyVersion"] = 2
version_two_payload["requestHash"] = version_two_hash

assert check(
    r=version_two_request,
    c=version_two_challenge,
    p=version_two_payload,
    details=version_two_details,
)

# Ensure the original version 1 fixture remains valid.
assert check()

print("Test 30 passed: Consistent policyVersion 2 accepted")


print("\nAll 30 decision pipeline tests passed!")