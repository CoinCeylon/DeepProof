from copy import deepcopy

from shared.canonical import sha256_hash
from shared.schemas import DecisionError
from decisions.integrity import (
    build_canonical_request_payload,
    verify_request_integrity,
)
from decisions.validation import DecisionValidationException


# Valid request fixture aligned with Person 2's v5 specification.
request = {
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
    "status": "delivered",
    "earlyCorroborationRequestedAt": None,
}

stored_hash = sha256_hash(
    build_canonical_request_payload(request)
)


# Helper: Verify that an operation raises the expected error.
def expect_error(modified_request, expected_error, request_hash=stored_hash):
    try:
        verify_request_integrity(
            modified_request,
            request_hash,
        )
    except DecisionValidationException as exc:
        assert exc.code == expected_error, (
            f"Expected {expected_error}, received {exc.code}"
        )
        return

    raise AssertionError(
        f"Expected {expected_error}"
    )


# Helper: Verify that modified immutable data is detected.
def expect_hash_mismatch(modified_request):
    expect_error(
        modified_request,
        DecisionError.REQUEST_HASH_MISMATCH,
    )


# Test 1: Original request is valid.
assert verify_request_integrity(request, stored_hash)
print("Test 1 passed: Original request verified")


# Test 2: Changing the amount invalidates the hash.
changed_amount = deepcopy(request)
changed_amount["amountMinor"] = 9000000

expect_hash_mismatch(changed_amount)
print("Test 2 passed: Modified amount detected")


# Test 3: Changing the destination invalidates the hash.
changed_destination = deepcopy(request)
changed_destination["destinationAccount"] = "attacker-account"

expect_hash_mismatch(changed_destination)
print("Test 3 passed: Modified destination detected")


# Test 4: Changing the expected sender invalidates the hash.
changed_sender = deepcopy(request)
changed_sender["expectedSenderId"] = "kamal"

expect_hash_mismatch(changed_sender)
print("Test 4 passed: Modified sender detected")


# Test 5: Changing status does not affect the request hash.
changed_status = deepcopy(request)
changed_status["status"] = "confirmed"

assert verify_request_integrity(
    changed_status,
    stored_hash,
)
print("Test 5 passed: Status excluded from request hash")


# Test 6: Missing immutable field is rejected.
missing_field = deepcopy(request)
del missing_field["requesterId"]

expect_error(
    missing_field,
    DecisionError.INVALID_REQUEST,
)
print("Test 6 passed: Missing field rejected")


# Test 7: Invalid stored hash is rejected.
expect_error(
    request,
    DecisionError.REQUEST_HASH_MISMATCH,
    "invalid-hash",
)
print("Test 7 passed: Invalid hash rejected")


# Test 8: Changing recipientName invalidates the hash.
changed_recipient = deepcopy(request)
changed_recipient["recipientName"] = "Different Recipient"

expect_hash_mismatch(changed_recipient)
print("Test 8 passed: Modified recipient name detected")


# Test 9: Missing recipientName is rejected.
missing_recipient = deepcopy(request)
del missing_recipient["recipientName"]

expect_error(
    missing_recipient,
    DecisionError.INVALID_REQUEST,
)
print("Test 9 passed: Missing recipientName rejected")


# Test 10: All four explicit null fields are preserved.
non_money_request = deepcopy(request)
non_money_request["requestType"] = "non-money"
non_money_request["amountMinor"] = None
non_money_request["currency"] = None
non_money_request["recipientName"] = None
non_money_request["destinationAccount"] = None
non_money_request["description"] = "Please call me urgently"

non_money_payload = build_canonical_request_payload(
    non_money_request
)

for field in (
    "amountMinor",
    "currency",
    "recipientName",
    "destinationAccount",
):
    assert field in non_money_payload
    assert non_money_payload[field] is None

non_money_hash = sha256_hash(non_money_payload)

assert verify_request_integrity(
    non_money_request,
    non_money_hash,
)
print("Test 10 passed: All four explicit null fields preserved")


# Test 11: Email channel is included in the hash.
email_request = deepcopy(request)
email_request["channel"] = "email"

email_payload = build_canonical_request_payload(
    email_request
)

assert email_payload["channel"] == "email"

email_hash = sha256_hash(email_payload)

assert verify_request_integrity(
    email_request,
    email_hash,
)

assert email_hash != stored_hash

expect_hash_mismatch(email_request)
print("Test 11 passed: Email channel included in hash")


# Test 12: Exactly 14 immutable fields are included.
canonical_payload = build_canonical_request_payload(
    request
)

expected_fields = {
    "schemaVersion",
    "requestId",
    "circleId",
    "requesterId",
    "expectedSenderId",
    "channel",
    "requestType",
    "amountMinor",
    "currency",
    "recipientName",
    "destinationAccount",
    "description",
    "policyVersion",
    "createdAt",
}

assert set(canonical_payload.keys()) == expected_fields
assert len(canonical_payload) == 14

print("Test 12 passed: All 14 immutable fields verified")


# Test 13: Changing policyVersion invalidates the original hash.
changed_policy = deepcopy(request)
changed_policy["policyVersion"] = 2

expect_hash_mismatch(changed_policy)
print("Test 13 passed: Modified policyVersion detected")


# Test 14: Missing policyVersion is rejected.
missing_policy = deepcopy(request)
del missing_policy["policyVersion"]

expect_error(
    missing_policy,
    DecisionError.INVALID_REQUEST,
)
print("Test 14 passed: Missing policyVersion rejected")


# Test 15: Zero policyVersion is rejected.
zero_policy = deepcopy(request)
zero_policy["policyVersion"] = 0

expect_error(
    zero_policy,
    DecisionError.INVALID_REQUEST,
)
print("Test 15 passed: Zero policyVersion rejected")


# Test 16: Negative policyVersion is rejected.
negative_policy = deepcopy(request)
negative_policy["policyVersion"] = -1

expect_error(
    negative_policy,
    DecisionError.INVALID_REQUEST,
)
print("Test 16 passed: Negative policyVersion rejected")


# Test 17: String policyVersion is rejected.
string_policy = deepcopy(request)
string_policy["policyVersion"] = "1"

expect_error(
    string_policy,
    DecisionError.INVALID_REQUEST,
)
print("Test 17 passed: String policyVersion rejected")


# Test 18: Boolean policyVersion is rejected.
boolean_policy = deepcopy(request)
boolean_policy["policyVersion"] = True

expect_error(
    boolean_policy,
    DecisionError.INVALID_REQUEST,
)
print("Test 18 passed: Boolean policyVersion rejected")


# Test 19: Floating-point policyVersion is rejected.
float_policy = deepcopy(request)
float_policy["policyVersion"] = 1.0

expect_error(
    float_policy,
    DecisionError.INVALID_REQUEST,
)
print("Test 19 passed: Floating-point policyVersion rejected")


# Test 20: Null policyVersion is rejected.
null_policy = deepcopy(request)
null_policy["policyVersion"] = None

expect_error(
    null_policy,
    DecisionError.INVALID_REQUEST,
)
print("Test 20 passed: Null policyVersion rejected")


# Test 21: Maximum JavaScript safe integer is accepted.
maximum_policy = deepcopy(request)
maximum_policy["policyVersion"] = 9007199254740991

maximum_payload = build_canonical_request_payload(
    maximum_policy
)

maximum_hash = sha256_hash(maximum_payload)

assert verify_request_integrity(
    maximum_policy,
    maximum_hash,
)
print("Test 21 passed: Maximum safe policyVersion accepted")


# Test 22: Policy version exceeding safe integer range is rejected.
oversized_policy = deepcopy(request)
oversized_policy["policyVersion"] = 9007199254740992

expect_error(
    oversized_policy,
    DecisionError.INVALID_REQUEST,
)
print("Test 22 passed: Oversized policyVersion rejected")


# Test 23: Previous schema version is rejected.
old_schema = deepcopy(request)
old_schema["schemaVersion"] = "1.0"

expect_error(
    old_schema,
    DecisionError.INVALID_REQUEST,
)
print("Test 23 passed: Previous schema version rejected")


# Test 24: Unsupported future schema version is rejected.
future_schema = deepcopy(request)
future_schema["schemaVersion"] = "2.0"

expect_error(
    future_schema,
    DecisionError.INVALID_REQUEST,
)
print("Test 24 passed: Unsupported schema version rejected")


# Test 25: Early corroboration timestamp does not affect the hash.
early_request = deepcopy(request)
early_request["earlyCorroborationRequestedAt"] = (
    "2026-11-23T12:02:00Z"
)

assert verify_request_integrity(
    early_request,
    stored_hash,
)

assert "earlyCorroborationRequestedAt" not in (
    build_canonical_request_payload(early_request)
)

print("Test 25 passed: Early corroboration timestamp excluded")


# Test 26: Additional mutable fields do not affect the hash.
mutable_request = deepcopy(request)

mutable_request.update({
    "requestHash": stored_hash,
    "challengeState": "used",
    "outcome": "DIRECTLY_AUTHORISED",
    "reasonCode": "SENDER_CONFIRMED",
    "isFinal": True,
    "finalisedAt": "2026-11-23T12:03:00Z",
    "corroborations": [],
    "receiptId": "rcpt_example",
})

assert verify_request_integrity(
    mutable_request,
    stored_hash,
)

assert build_canonical_request_payload(
    mutable_request
) == canonical_payload

print("Test 26 passed: Additional mutable fields excluded")


# Test 27: A valid new request may use policyVersion 2.
new_policy_request = deepcopy(request)
new_policy_request["requestId"] = (
    "req_550e8400-e29b-41d4-a716-446655440002"
)
new_policy_request["policyVersion"] = 2

new_policy_payload = build_canonical_request_payload(
    new_policy_request
)

new_policy_hash = sha256_hash(new_policy_payload)

assert verify_request_integrity(
    new_policy_request,
    new_policy_hash,
)

assert request["policyVersion"] == 1

assert verify_request_integrity(
    request,
    stored_hash,
)

print("Test 27 passed: Separate policy versions supported")


# Test 28: Every immutable field is mandatory.
for field in expected_fields:
    incomplete_request = deepcopy(request)
    del incomplete_request[field]

    expect_error(
        incomplete_request,
        DecisionError.INVALID_REQUEST,
    )

print("Test 28 passed: Every immutable field is mandatory")


print("\nAll 28 request integrity tests passed!")