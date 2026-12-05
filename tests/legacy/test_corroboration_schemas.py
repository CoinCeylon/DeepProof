from copy import deepcopy

from pydantic import ValidationError

from shared.corroboration_schemas import (
    SignedCorroborationPayload,
    AcceptedCorroborationEvidence,
)


VALID_PAYLOAD = {
    "version": 1,
    "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
    "requestHash": "a" * 64,
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "corroboratorId": "member_perera_dilini",
    "deviceId": "device_dilini",
    "decision": "CORROBORATED",
    "response": "SUPPORTS_REQUEST",
    "challengeId": "ch_550e8400-e29b-41d4-a716-446655440001",
    "challengeCommitment": "b" * 64,
    "policyVersion": 1,
    "expiresAt": "2026-11-23T12:10:00Z",
    "signedAt": "2026-11-23T12:06:00Z",
}


VALID_EVIDENCE = {
    "signedPayload": VALID_PAYLOAD,
    "signature": "test-signature",
    "verified": True,
    "eligible": True,
    "receivedAt": "2026-11-23T12:06:01Z",
    "acceptedAt": "2026-11-23T12:06:02Z",
    "policyDecisionId": "policy_decision_002",
}


def expect_invalid(model, data):

    try:
        model.model_validate(data)

    except ValidationError:
        return

    raise AssertionError(
        "Expected schema validation failure"
    )


def invalid_payload(field, values):

    for value in values:

        changed = deepcopy(VALID_PAYLOAD)
        changed[field] = value

        expect_invalid(
            SignedCorroborationPayload,
            changed,
        )


def invalid_evidence(field, values):

    for value in values:

        changed = deepcopy(VALID_EVIDENCE)
        changed[field] = value

        expect_invalid(
            AcceptedCorroborationEvidence,
            changed,
        )


# Test 1: Valid supporting corroboration.
result = SignedCorroborationPayload.model_validate(
    VALID_PAYLOAD
)

assert result.response == "SUPPORTS_REQUEST"

print("Test 1 passed: Supporting corroboration accepted")


# Test 2: Valid concern response.
changed = deepcopy(VALID_PAYLOAD)
changed["response"] = "RAISES_CONCERN"

result = SignedCorroborationPayload.model_validate(
    changed
)

assert result.response == "RAISES_CONCERN"

print("Test 2 passed: Concern response accepted")


# Test 3: Complete accepted evidence.
result = AcceptedCorroborationEvidence.model_validate(
    VALID_EVIDENCE
)

assert result.verified is True
assert result.eligible is True

print("Test 3 passed: Valid evidence accepted")


# Test 4: Invalid payload versions.
invalid_payload(
    "version",
    [0, 2, True, "1", 1.0, None],
)

print("Test 4 passed: Invalid versions rejected")


# Test 5: Invalid request IDs.
invalid_payload(
    "requestId",
    ["REQ-001", "", None, 123],
)

print("Test 5 passed: Invalid request IDs rejected")


# Test 6: Invalid challenge IDs.
invalid_payload(
    "challengeId",
    ["CH-001", "", None, 123],
)

print("Test 6 passed: Invalid challenge IDs rejected")


# Test 7: Invalid request hashes.
invalid_payload(
    "requestHash",
    ["a" * 63, "a" * 65, "A" * 64, "g" * 64, None],
)

print("Test 7 passed: Invalid request hashes rejected")


# Test 8: Invalid challenge commitments.
invalid_payload(
    "challengeCommitment",
    ["b" * 63, "b" * 65, "B" * 64, "z" * 64, None],
)

print("Test 8 passed: Invalid commitments rejected")


# Test 9: Invalid identity fields.
for field in (
    "requesterId",
    "expectedSenderId",
    "corroboratorId",
    "deviceId",
):

    invalid_payload(
        field,
        ["", " ", None, 123],
    )

print("Test 9 passed: Invalid identifiers rejected")


# Test 10: Incorrect decision values.
invalid_payload(
    "decision",
    [
        "CORROBORATE",
        "CONFIRMED",
        "REJECTED",
        "corroborated",
        None,
    ],
)

print("Test 10 passed: Incorrect decisions rejected")


# Test 11: Incorrect response values.
invalid_payload(
    "response",
    [
        "CONFIRMED",
        "REJECTED",
        "SUPPORT",
        "",
        None,
    ],
)

print("Test 11 passed: Incorrect responses rejected")


# Test 12: Invalid policy versions.
invalid_payload(
    "policyVersion",
    [
        0,
        -1,
        True,
        "1",
        1.0,
        None,
        9007199254740992,
    ],
)

print("Test 12 passed: Invalid policy versions rejected")


# Test 13: Invalid signed timestamps.
invalid_timestamps = [
    "2026-11-23T12:06:00+00:00",
    "2026-11-23T12:06:00.123Z",
    "2026-11-23 12:06:00",
    "2026-02-30T12:06:00Z",
    "2026-11-23T25:06:00Z",
    "",
    None,
]

for field in ("signedAt", "expiresAt"):

    invalid_payload(
        field,
        invalid_timestamps,
    )

print("Test 13 passed: Invalid signed timestamps rejected")


# Test 14: Every signed field is mandatory.
for field in VALID_PAYLOAD:

    changed = deepcopy(VALID_PAYLOAD)
    del changed[field]

    expect_invalid(
        SignedCorroborationPayload,
        changed,
    )

print("Test 14 passed: Missing signed fields rejected")


# Test 15: Unexpected signed fields.
changed = deepcopy(VALID_PAYLOAD)
changed["memberId"] = "member_perera_dilini"

expect_invalid(
    SignedCorroborationPayload,
    changed,
)

print("Test 15 passed: Unexpected signed fields rejected")


# Test 16: Old memberId naming rejected.
changed = deepcopy(VALID_PAYLOAD)

changed["memberId"] = changed.pop(
    "corroboratorId"
)

expect_invalid(
    SignedCorroborationPayload,
    changed,
)

print("Test 16 passed: Old memberId naming rejected")


# Test 17: Unverified evidence.
invalid_evidence(
    "verified",
    [False, None, 1, 0, "true"],
)

print("Test 17 passed: Unverified evidence rejected")


# Test 18: Ineligible evidence.
invalid_evidence(
    "eligible",
    [False, None, 1, 0, "true"],
)

print("Test 18 passed: Ineligible evidence rejected")


# Test 19: Missing signature.
invalid_evidence(
    "signature",
    ["", " ", None, 123],
)

print("Test 19 passed: Missing signatures rejected")


# Test 20: Missing policy decision reference.
invalid_evidence(
    "policyDecisionId",
    ["", " ", None, 123],
)

print("Test 20 passed: Invalid policy references rejected")


# Test 21: Invalid evidence timestamps.
for field in ("receivedAt", "acceptedAt"):

    invalid_evidence(
        field,
        invalid_timestamps,
    )

print("Test 21 passed: Invalid evidence timestamps rejected")


# Test 22: Every evidence field is mandatory.
for field in VALID_EVIDENCE:

    changed = deepcopy(VALID_EVIDENCE)
    del changed[field]

    expect_invalid(
        AcceptedCorroborationEvidence,
        changed,
    )

print("Test 22 passed: Missing evidence fields rejected")


# Test 23: Unexpected evidence fields.
changed = deepcopy(VALID_EVIDENCE)
changed["trustedNow"] = True

expect_invalid(
    AcceptedCorroborationEvidence,
    changed,
)

print("Test 23 passed: Unexpected evidence fields rejected")


# Test 24: Invalid nested signed payload.
changed = deepcopy(VALID_EVIDENCE)

changed["signedPayload"]["decision"] = "CONFIRMED"

expect_invalid(
    AcceptedCorroborationEvidence,
    changed,
)

print("Test 24 passed: Invalid nested payload rejected")


# Test 25: Original evidence remains unchanged.
supplied = deepcopy(VALID_EVIDENCE)
original = deepcopy(supplied)

AcceptedCorroborationEvidence.model_validate(
    supplied
)

assert supplied == original

print("Test 25 passed: Original evidence preserved")


# Test 26: Valid historical policy version.
changed = deepcopy(VALID_EVIDENCE)
changed["signedPayload"]["policyVersion"] = 3

result = AcceptedCorroborationEvidence.model_validate(
    changed
)

assert result.signedPayload.policyVersion == 3

print("Test 26 passed: Historical policy version accepted")


print("\nAll 26 corroboration schema tests passed!")