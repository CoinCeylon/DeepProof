from copy import deepcopy

from pydantic import ValidationError

from shared.schemas import (
    SignedDecisionPayload,
    OutcomeResponse,
)


VALID_PAYLOAD = {
    "version": 1,
    "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
    "requestHash": "a" * 64,
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "deviceId": "device_mum_001",
    "decision": "CONFIRMED",
    "challengeId": "ch_550e8400-e29b-41d4-a716-446655440001",
    "challengeCommitment": "b" * 64,
    "policyVersion": 1,
    "expiresAt": "2026-11-23T12:10:00Z",
    "signedAt": "2026-11-23T12:04:00Z",
}


def expect_rejected(payload):
    try:
        SignedDecisionPayload.model_validate(payload)
    except ValidationError:
        return

    raise AssertionError("Invalid payload was accepted")


def expect_outcome_rejected(payload):
    try:
        OutcomeResponse.model_validate(payload)
    except ValidationError:
        return

    raise AssertionError("Invalid outcome was accepted")


# Test 1: Valid signed payload
SignedDecisionPayload.model_validate(VALID_PAYLOAD)
print("Test 1 passed: Valid payload accepted")


# Test 2: Unexpected field
changed = deepcopy(VALID_PAYLOAD)
changed["isAdmin"] = True
expect_rejected(changed)
print("Test 2 passed: Extra field rejected")


# Test 3: Unsupported version
changed = deepcopy(VALID_PAYLOAD)
changed["version"] = 2
expect_rejected(changed)
print("Test 3 passed: Unsupported version rejected")


# Test 4: Invalid request hash
changed = deepcopy(VALID_PAYLOAD)
changed["requestHash"] = "invalid"
expect_rejected(changed)
print("Test 4 passed: Invalid request hash rejected")


# Test 5: Uppercase request hash
changed = deepcopy(VALID_PAYLOAD)
changed["requestHash"] = "A" * 64
expect_rejected(changed)
print("Test 5 passed: Uppercase hash rejected")


# Test 6: Invalid challenge commitment
changed = deepcopy(VALID_PAYLOAD)
changed["challengeCommitment"] = "invalid"
expect_rejected(changed)
print("Test 6 passed: Invalid commitment rejected")


# Test 7: Missing device identity
changed = deepcopy(VALID_PAYLOAD)
del changed["deviceId"]
expect_rejected(changed)
print("Test 7 passed: Missing device rejected")


# Test 8: Invalid decision
changed = deepcopy(VALID_PAYLOAD)
changed["decision"] = "APPROVED"
expect_rejected(changed)
print("Test 8 passed: Invalid decision rejected")


# Test 9: Invalid signed timestamp
changed = deepcopy(VALID_PAYLOAD)
changed["signedAt"] = "23-11-2026"
expect_rejected(changed)
print("Test 9 passed: Invalid signedAt rejected")


# Test 10: Invalid expiry timestamp
changed = deepcopy(VALID_PAYLOAD)
changed["expiresAt"] = "2026-11-23 12:10:00"
expect_rejected(changed)
print("Test 10 passed: Invalid expiresAt rejected")


# Test 11: Missing request hash
changed = deepcopy(VALID_PAYLOAD)
del changed["requestHash"]
expect_rejected(changed)
print("Test 11 passed: Missing request hash rejected")


# Test 12: Empty sender identity
changed = deepcopy(VALID_PAYLOAD)
changed["expectedSenderId"] = ""
expect_rejected(changed)
print("Test 12 passed: Empty sender rejected")


# Test 13: Missing version
changed = deepcopy(VALID_PAYLOAD)
del changed["version"]
expect_rejected(changed)
print("Test 13 passed: Missing version rejected")


# Test 14: String version
changed = deepcopy(VALID_PAYLOAD)
changed["version"] = "1"
expect_rejected(changed)
print("Test 14 passed: String version rejected")


# Test 15: Boolean version
changed = deepcopy(VALID_PAYLOAD)
changed["version"] = True
expect_rejected(changed)
print("Test 15 passed: Boolean version rejected")


# Test 16: Floating-point version
changed = deepcopy(VALID_PAYLOAD)
changed["version"] = 1.0
expect_rejected(changed)
print("Test 16 passed: Float version rejected")


# Test 17: Invalid request ID
changed = deepcopy(VALID_PAYLOAD)
changed["requestId"] = "req_001"
expect_rejected(changed)
print("Test 17 passed: Invalid request ID rejected")


# Test 18: Invalid challenge ID
changed = deepcopy(VALID_PAYLOAD)
changed["challengeId"] = "ch_001"
expect_rejected(changed)
print("Test 18 passed: Invalid challenge ID rejected")


# Test 19: Incorrect request ID prefix
changed = deepcopy(VALID_PAYLOAD)
changed["requestId"] = VALID_PAYLOAD["challengeId"]
expect_rejected(changed)
print("Test 19 passed: Incorrect ID prefix rejected")


# Test 20: Uppercase UUID
changed = deepcopy(VALID_PAYLOAD)
changed["requestId"] = (
    "req_550E8400-E29B-41D4-A716-446655440000"
)
expect_rejected(changed)
print("Test 20 passed: Uppercase UUID rejected")


# Test 21: Non-padded timestamp
changed = deepcopy(VALID_PAYLOAD)
changed["signedAt"] = "2026-11-23T12:4:00Z"
expect_rejected(changed)
print("Test 21 passed: Non-padded timestamp rejected")


# Test 22: Timezone offset instead of Z
changed = deepcopy(VALID_PAYLOAD)
changed["signedAt"] = "2026-11-23T12:04:00+00:00"
expect_rejected(changed)
print("Test 22 passed: Timezone offset rejected")


# Test 23: Fractional seconds
changed = deepcopy(VALID_PAYLOAD)
changed["signedAt"] = "2026-11-23T12:04:00.123Z"
expect_rejected(changed)
print("Test 23 passed: Fractional seconds rejected")


# Test 24: Impossible calendar date
changed = deepcopy(VALID_PAYLOAD)
changed["signedAt"] = "2026-02-30T12:04:00Z"
expect_rejected(changed)
print("Test 24 passed: Invalid calendar date rejected")


# Test 25: Numeric identity
changed = deepcopy(VALID_PAYLOAD)
changed["deviceId"] = 123
expect_rejected(changed)
print("Test 25 passed: Numeric identity rejected")


# Test 26: Non-string decision
changed = deepcopy(VALID_PAYLOAD)
changed["decision"] = True
expect_rejected(changed)
print("Test 26 passed: Non-string decision rejected")


# Test 27: Valid rejection
changed = deepcopy(VALID_PAYLOAD)
changed["decision"] = "REJECTED"
SignedDecisionPayload.model_validate(changed)
print("Test 27 passed: Valid rejection accepted")


# Test 28: Valid provisional outcome
outcome = {
    "requestId": VALID_PAYLOAD["requestId"],
    "outcome": "UNVERIFIED",
    "reason": "Waiting for verification",
    "reasonCode": "AWAITING_RESPONSES",
    "policyVersion": 1,
    "isFinal": False,
}

result = OutcomeResponse.model_validate(outcome)

assert result.isFinal is False
assert result.reasonCode.value == "AWAITING_RESPONSES"
assert result.policyVersion == 1

print("Test 28 passed: Provisional outcome accepted")

result = OutcomeResponse.model_validate(outcome)
assert result.isFinal is False
print("Test 28 passed: Provisional outcome accepted")


# Test 29: Valid final outcome
changed = {
    **outcome,
    "outcome": "DIRECTLY_AUTHORISED",
    "reason": "Expected sender confirmed",
    "reasonCode": "SENDER_CONFIRMED",
    "isFinal": True,
}

result = OutcomeResponse.model_validate(changed)

assert result.isFinal is True
assert result.reasonCode.value == "SENDER_CONFIRMED"
assert result.policyVersion == 1

print("Test 29 passed: Final outcome accepted")


# Test 30: Missing isFinal
changed = deepcopy(outcome)
del changed["isFinal"]
expect_outcome_rejected(changed)
print("Test 30 passed: Missing isFinal rejected")


# Test 31: String isFinal
changed = {
    **outcome,
    "isFinal": "false",
}
expect_outcome_rejected(changed)
print("Test 31 passed: String isFinal rejected")


# Test 32: Numeric isFinal
changed = {
    **outcome,
    "isFinal": 1,
}
expect_outcome_rejected(changed)
print("Test 32 passed: Numeric isFinal rejected")


# Test 33: Null isFinal
changed = {
    **outcome,
    "isFinal": None,
}
expect_outcome_rejected(changed)
print("Test 33 passed: Null isFinal rejected")


# Test 34: Missing policy version
changed = deepcopy(VALID_PAYLOAD)
del changed["policyVersion"]
expect_rejected(changed)
print("Test 34 passed: Missing policyVersion rejected")


# Test 35: Zero policy version
changed = deepcopy(VALID_PAYLOAD)
changed["policyVersion"] = 0
expect_rejected(changed)
print("Test 35 passed: Zero policyVersion rejected")


# Test 36: Negative policy version
changed = deepcopy(VALID_PAYLOAD)
changed["policyVersion"] = -1
expect_rejected(changed)
print("Test 36 passed: Negative policyVersion rejected")


# Test 37: String policy version
changed = deepcopy(VALID_PAYLOAD)
changed["policyVersion"] = "1"
expect_rejected(changed)
print("Test 37 passed: String policyVersion rejected")


# Test 38: Boolean policy version
changed = deepcopy(VALID_PAYLOAD)
changed["policyVersion"] = True
expect_rejected(changed)
print("Test 38 passed: Boolean policyVersion rejected")


# Test 39: Floating-point policy version
changed = deepcopy(VALID_PAYLOAD)
changed["policyVersion"] = 1.0
expect_rejected(changed)
print("Test 39 passed: Float policyVersion rejected")


# Test 40: Null policy version
changed = deepcopy(VALID_PAYLOAD)
changed["policyVersion"] = None
expect_rejected(changed)
print("Test 40 passed: Null policyVersion rejected")


# Test 41: Valid newer policy version
changed = deepcopy(VALID_PAYLOAD)
changed["policyVersion"] = 2

result = SignedDecisionPayload.model_validate(changed)

assert result.policyVersion == 2
assert result.version == 1

print("Test 41 passed: Newer policyVersion accepted")


# Test 42: Maximum JavaScript safe integer
changed = deepcopy(VALID_PAYLOAD)
changed["policyVersion"] = 9007199254740991

result = SignedDecisionPayload.model_validate(changed)

assert result.policyVersion == 9007199254740991

print("Test 42 passed: Maximum safe policyVersion accepted")


# Test 43: Policy version exceeds safe integer limit
changed = deepcopy(VALID_PAYLOAD)
changed["policyVersion"] = 9007199254740992
expect_rejected(changed)
print("Test 43 passed: Unsafe policyVersion rejected")


# Test 44: Missing outcome reason code
changed = deepcopy(outcome)
del changed["reasonCode"]
expect_outcome_rejected(changed)
print("Test 44 passed: Missing reasonCode rejected")


# Test 45: Unsupported outcome reason code
changed = deepcopy(outcome)
changed["reasonCode"] = "UNKNOWN_REASON"
expect_outcome_rejected(changed)
print("Test 45 passed: Unsupported reasonCode rejected")


# Test 46: Missing outcome policy version
changed = deepcopy(outcome)
del changed["policyVersion"]
expect_outcome_rejected(changed)
print("Test 46 passed: Missing outcome policyVersion rejected")


# Test 47: Zero outcome policy version
changed = deepcopy(outcome)
changed["policyVersion"] = 0
expect_outcome_rejected(changed)
print("Test 47 passed: Zero outcome policyVersion rejected")


# Test 48: Negative outcome policy version
changed = deepcopy(outcome)
changed["policyVersion"] = -1
expect_outcome_rejected(changed)
print("Test 48 passed: Negative outcome policyVersion rejected")


# Test 49: String outcome policy version
changed = deepcopy(outcome)
changed["policyVersion"] = "1"
expect_outcome_rejected(changed)
print("Test 49 passed: String outcome policyVersion rejected")


# Test 50: Boolean outcome policy version
changed = deepcopy(outcome)
changed["policyVersion"] = True
expect_outcome_rejected(changed)
print("Test 50 passed: Boolean outcome policyVersion rejected")


# Test 51: Floating-point outcome policy version
changed = deepcopy(outcome)
changed["policyVersion"] = 1.0
expect_outcome_rejected(changed)
print("Test 51 passed: Float outcome policyVersion rejected")


# Test 52: Null outcome policy version
changed = deepcopy(outcome)
changed["policyVersion"] = None
expect_outcome_rejected(changed)
print("Test 52 passed: Null outcome policyVersion rejected")


# Test 53: Valid newer outcome policy version
changed = deepcopy(outcome)
changed["policyVersion"] = 2

result = OutcomeResponse.model_validate(changed)

assert result.policyVersion == 2
assert outcome["policyVersion"] == 1

print("Test 53 passed: Newer outcome policyVersion accepted")


# Test 54: Maximum safe outcome policy version
changed = deepcopy(outcome)
changed["policyVersion"] = 9007199254740991

result = OutcomeResponse.model_validate(changed)

assert result.policyVersion == 9007199254740991

print("Test 54 passed: Maximum safe outcome policyVersion accepted")


# Test 55: Unsafe outcome policy version
changed = deepcopy(outcome)
changed["policyVersion"] = 9007199254740992
expect_outcome_rejected(changed)
print("Test 55 passed: Unsafe outcome policyVersion rejected")


# Test 56: Unexpected outcome response field
changed = deepcopy(outcome)
changed["unexpectedField"] = True
expect_outcome_rejected(changed)
print("Test 56 passed: Unexpected outcome field rejected")


# Test 57: Empty outcome reason
changed = deepcopy(outcome)
changed["reason"] = ""
expect_outcome_rejected(changed)
print("Test 57 passed: Empty outcome reason rejected")


# Test 58: Empty outcome request ID
changed = deepcopy(outcome)
changed["requestId"] = ""
expect_outcome_rejected(changed)
print("Test 58 passed: Empty outcome request ID rejected")


# Test 59: Unsupported outcome value
changed = deepcopy(outcome)
changed["outcome"] = "AUTHORISED"
expect_outcome_rejected(changed)
print("Test 59 passed: Unsupported outcome rejected")


# Test 60: All eight valid outcome combinations
valid_combinations = [
    (
        "DIRECTLY_AUTHORISED",
        "SENDER_CONFIRMED",
        True,
    ),
    (
        "REJECTED",
        "SENDER_REJECTED",
        True,
    ),
    (
        "CORROBORATED_NOT_AUTHORISED",
        "THRESHOLD_MET",
        True,
    ),
    (
        "UNVERIFIED",
        "CORROBORATION_CONFLICT",
        True,
    ),
    (
        "UNVERIFIED",
        "CORROBORATION_CONCERN",
        True,
    ),
    (
        "UNVERIFIED",
        "THRESHOLD_NOT_MET",
        True,
    ),
    (
        "UNVERIFIED",
        "NO_CORROBORATION",
        True,
    ),
    (
        "UNVERIFIED",
        "AWAITING_RESPONSES",
        False,
    ),
]

for outcome_value, reason_code, is_final in valid_combinations:

    changed = {
        **outcome,
        "outcome": outcome_value,
        "reasonCode": reason_code,
        "isFinal": is_final,
    }

    result = OutcomeResponse.model_validate(changed)

    assert result.outcome.value == outcome_value
    assert result.reasonCode.value == reason_code
    assert result.isFinal is is_final
    assert result.policyVersion == 1

    assert result.model_dump(mode="json") == changed

print("Test 60 passed: All eight outcome combinations accepted")


# Test 61: Contradictory direct outcome
changed = {
    **outcome,
    "outcome": "DIRECTLY_AUTHORISED",
    "reasonCode": "SENDER_REJECTED",
    "isFinal": True,
}
expect_outcome_rejected(changed)
print("Test 61 passed: Contradictory direct outcome rejected")


# Test 62: Direct confirmation must be final
changed = {
    **outcome,
    "outcome": "DIRECTLY_AUTHORISED",
    "reasonCode": "SENDER_CONFIRMED",
    "isFinal": False,
}
expect_outcome_rejected(changed)
print("Test 62 passed: Provisional confirmation rejected")


# Test 63: Threshold met must be final
changed = {
    **outcome,
    "outcome": "CORROBORATED_NOT_AUTHORISED",
    "reasonCode": "THRESHOLD_MET",
    "isFinal": False,
}
expect_outcome_rejected(changed)
print("Test 63 passed: Provisional threshold outcome rejected")


# Test 64: Awaiting responses cannot be final
changed = {
    **outcome,
    "reasonCode": "AWAITING_RESPONSES",
    "isFinal": True,
}
expect_outcome_rejected(changed)
print("Test 64 passed: Final awaiting outcome rejected")


# Test 65: Concern cannot produce direct rejection
changed = {
    **outcome,
    "outcome": "REJECTED",
    "reasonCode": "CORROBORATION_CONCERN",
    "isFinal": True,
}
expect_outcome_rejected(changed)
print("Test 65 passed: Concern cannot directly reject")


# Test 66: Exhaustive outcome consistency validation
outcome_values = [
    "DIRECTLY_AUTHORISED",
    "REJECTED",
    "CORROBORATED_NOT_AUTHORISED",
    "UNVERIFIED",
]

reason_codes = [
    combination[1]
    for combination in valid_combinations
]

accepted_count = 0
rejected_count = 0

for outcome_value in outcome_values:
    for reason_code in reason_codes:
        for is_final in (True, False):

            changed = {
                **outcome,
                "outcome": outcome_value,
                "reasonCode": reason_code,
                "isFinal": is_final,
            }

            combination = (
                outcome_value,
                reason_code,
                is_final,
            )

            if combination in valid_combinations:
                OutcomeResponse.model_validate(changed)
                accepted_count += 1
            else:
                expect_outcome_rejected(changed)
                rejected_count += 1

assert accepted_count == 8
assert rejected_count == 56

print("Test 66 passed: All 64 combinations validated")
print("Valid combinations accepted:", accepted_count)
print("Invalid combinations rejected:", rejected_count)


print("\nAll 66 schema security tests passed!")