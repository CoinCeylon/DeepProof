from copy import deepcopy

from decisions.corroboration_validation import (
    verify_corroboration_binding,
    CorroborationEvidenceError,
)


REQUEST = {
    "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
    "requestHash": "a" * 64,
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "policyVersion": 1,
}


CHALLENGE = {
    "challengeId": "ch_550e8400-e29b-41d4-a716-446655440001",
    "requestId": REQUEST["requestId"],
    "requestHash": REQUEST["requestHash"],
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "challengeCommitment": "b" * 64,
    "issuedAt": "2026-11-23T12:00:00Z",
    "expiresAt": "2026-11-23T12:10:00Z",
    "state": "issued",
}


EVIDENCE = {
    "signedPayload": {
        "version": 1,
        "requestId": REQUEST["requestId"],
        "requestHash": REQUEST["requestHash"],
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "corroboratorId": "member_perera_dilini",
        "deviceId": "device_dilini",
        "decision": "CORROBORATED",
        "response": "SUPPORTS_REQUEST",
        "challengeId": CHALLENGE["challengeId"],
        "challengeCommitment": CHALLENGE["challengeCommitment"],
        "policyVersion": 1,
        "expiresAt": CHALLENGE["expiresAt"],
        "signedAt": "2026-11-23T12:06:00Z",
    },
    "signature": "test-signature",
    "verified": True,
    "eligible": True,
    "receivedAt": "2026-11-23T12:06:01Z",
    "acceptedAt": "2026-11-23T12:06:02Z",
    "policyDecisionId": "policy_decision_002",
}


def verify(**overrides):

    arguments = {
        "evidence": deepcopy(EVIDENCE),
        "request": deepcopy(REQUEST),
        "challenge": deepcopy(CHALLENGE),
        "requester_member_id": "member_perera_alex",
        "expected_sender_member_id": "member_perera_mum",
    }

    arguments.update(overrides)

    return verify_corroboration_binding(
        **arguments
    )


def expect_error(expected_code, operation):

    try:
        operation()

    except CorroborationEvidenceError as exc:

        assert exc.reason_code == expected_code, (
            exc.reason_code,
            expected_code,
        )

        return

    raise AssertionError(
        "Expected corroboration verification failure"
    )


# Test 1: Valid supporting evidence.
assert verify() is True

print("Test 1 passed: Supporting evidence accepted")


# Test 2: Valid concern evidence.
changed = deepcopy(EVIDENCE)

changed["signedPayload"]["response"] = (
    "RAISES_CONCERN"
)

assert verify(evidence=changed) is True

print("Test 2 passed: Concern evidence accepted")


# Test 3: Unverified evidence.
changed = deepcopy(EVIDENCE)
changed["verified"] = False

expect_error(
    "INVALID_CORROBORATION_EVIDENCE",
    lambda: verify(evidence=changed),
)

print("Test 3 passed: Unverified evidence rejected")


# Test 4: Ineligible evidence.
changed = deepcopy(EVIDENCE)
changed["eligible"] = False

expect_error(
    "INVALID_CORROBORATION_EVIDENCE",
    lambda: verify(evidence=changed),
)

print("Test 4 passed: Ineligible evidence rejected")


# Test 5: Missing signed field.
changed = deepcopy(EVIDENCE)

del changed["signedPayload"]["policyVersion"]

expect_error(
    "INVALID_CORROBORATION_EVIDENCE",
    lambda: verify(evidence=changed),
)

print("Test 5 passed: Incomplete evidence rejected")


# Test 6: Invalid authoritative membership IDs.
for field in (
    "requester_member_id",
    "expected_sender_member_id",
):

    for invalid_value in ("", " ", None, 123):

        expect_error(
            "INVALID_MEMBERSHIP_CONTEXT",
            lambda: verify(
                **{field: invalid_value}
            ),
        )

print("Test 6 passed: Invalid membership IDs rejected")


# Test 7: Identical requester and sender memberships.
expect_error(
    "INVALID_MEMBERSHIP_CONTEXT",
    lambda: verify(
        expected_sender_member_id="member_perera_alex"
    ),
)

print("Test 7 passed: Identical memberships rejected")


# Test 8: Challenge belongs to another request.
changed = deepcopy(CHALLENGE)

changed["requestId"] = (
    "req_550e8400-e29b-41d4-a716-446655440009"
)

expect_error(
    "REQUEST_CHALLENGE_MISMATCH",
    lambda: verify(challenge=changed),
)

print("Test 8 passed: Incorrect challenge request rejected")


# Test 9: Challenge request hash mismatch.
changed = deepcopy(CHALLENGE)
changed["requestHash"] = "c" * 64

expect_error(
    "REQUEST_CHALLENGE_MISMATCH",
    lambda: verify(challenge=changed),
)

print("Test 9 passed: Challenge hash mismatch rejected")


# Test 10: Challenge requester mismatch.
changed = deepcopy(CHALLENGE)
changed["requesterId"] = "kamal"

expect_error(
    "REQUEST_CHALLENGE_MISMATCH",
    lambda: verify(challenge=changed),
)

print("Test 10 passed: Challenge requester mismatch rejected")


# Test 11: Challenge expected sender mismatch.
changed = deepcopy(CHALLENGE)
changed["expectedSenderId"] = "dilini"

expect_error(
    "REQUEST_CHALLENGE_MISMATCH",
    lambda: verify(challenge=changed),
)

print("Test 11 passed: Challenge sender mismatch rejected")


# Test 12: Evidence belongs to another request.
changed = deepcopy(EVIDENCE)

changed["signedPayload"]["requestId"] = (
    "req_550e8400-e29b-41d4-a716-446655440009"
)

expect_error(
    "CORROBORATION_REQUEST_MISMATCH",
    lambda: verify(evidence=changed),
)

print("Test 12 passed: Cross-request evidence rejected")


# Test 13: Incorrect signed requester.
changed = deepcopy(EVIDENCE)

changed["signedPayload"]["requesterId"] = "kamal"

expect_error(
    "CORROBORATION_REQUEST_MISMATCH",
    lambda: verify(evidence=changed),
)

print("Test 13 passed: Incorrect signed requester rejected")


# Test 14: Incorrect signed expected sender.
changed = deepcopy(EVIDENCE)

changed["signedPayload"]["expectedSenderId"] = "dilini"

expect_error(
    "CORROBORATION_REQUEST_MISMATCH",
    lambda: verify(evidence=changed),
)

print("Test 14 passed: Incorrect signed sender rejected")


# Test 15: Incorrect signed request hash.
changed = deepcopy(EVIDENCE)

changed["signedPayload"]["requestHash"] = "c" * 64

expect_error(
    "REQUEST_HASH_MISMATCH",
    lambda: verify(evidence=changed),
)

print("Test 15 passed: Incorrect request hash rejected")


# Test 16: Incorrect signed challenge ID.
changed = deepcopy(EVIDENCE)

changed["signedPayload"]["challengeId"] = (
    "ch_550e8400-e29b-41d4-a716-446655440009"
)

expect_error(
    "CORROBORATION_CHALLENGE_MISMATCH",
    lambda: verify(evidence=changed),
)

print("Test 16 passed: Incorrect challenge ID rejected")


# Test 17: Missing stored challenge commitment.
changed = deepcopy(CHALLENGE)

del changed["challengeCommitment"]

expect_error(
    "INVALID_CHALLENGE_COMMITMENT",
    lambda: verify(challenge=changed),
)

print("Test 17 passed: Missing commitment rejected")


# Test 18: Incorrect signed challenge commitment.
changed = deepcopy(EVIDENCE)

changed["signedPayload"]["challengeCommitment"] = (
    "c" * 64
)

expect_error(
    "CHALLENGE_COMMITMENT_MISMATCH",
    lambda: verify(evidence=changed),
)

print("Test 18 passed: Incorrect commitment rejected")


# Test 19: Incorrect signed expiry.
changed = deepcopy(EVIDENCE)

changed["signedPayload"]["expiresAt"] = (
    "2026-11-23T12:20:00Z"
)

expect_error(
    "CHALLENGE_EXPIRY_MISMATCH",
    lambda: verify(evidence=changed),
)

print("Test 19 passed: Incorrect expiry rejected")


# Test 20: Incorrect signed policy version.
changed = deepcopy(EVIDENCE)

changed["signedPayload"]["policyVersion"] = 2

expect_error(
    "POLICY_VERSION_MISMATCH",
    lambda: verify(evidence=changed),
)

print("Test 20 passed: Incorrect policy version rejected")


# Test 21: Invalid authoritative policy versions.
for invalid_version in (
    0,
    -1,
    True,
    "1",
    1.0,
    None,
    9007199254740992,
):

    changed = deepcopy(REQUEST)

    changed["policyVersion"] = invalid_version

    expect_error(
        "POLICY_VERSION_MISMATCH",
        lambda: verify(request=changed),
    )

print("Test 21 passed: Invalid policy versions rejected")


# Test 22: Requester attempts corroboration.
changed = deepcopy(EVIDENCE)

changed["signedPayload"]["corroboratorId"] = (
    "member_perera_alex"
)

expect_error(
    "IS_REQUESTER",
    lambda: verify(evidence=changed),
)

print("Test 22 passed: Requester corroboration rejected")


# Test 23: Expected sender attempts corroboration.
changed = deepcopy(EVIDENCE)

changed["signedPayload"]["corroboratorId"] = (
    "member_perera_mum"
)

expect_error(
    "IS_EXPECTED_SENDER",
    lambda: verify(evidence=changed),
)

print("Test 23 passed: Sender corroboration rejected")


# Test 24: Matching historical policy version.
changed_request = deepcopy(REQUEST)
changed_request["policyVersion"] = 3

changed_evidence = deepcopy(EVIDENCE)
changed_evidence["signedPayload"]["policyVersion"] = 3

assert verify(
    request=changed_request,
    evidence=changed_evidence,
) is True

print("Test 24 passed: Historical policy version accepted")


# Test 25: Original evidence remains unchanged.
supplied = deepcopy(EVIDENCE)
original = deepcopy(supplied)

assert verify(evidence=supplied) is True

assert supplied == original

print("Test 25 passed: Original evidence preserved")


# Test 26: Previously accepted evidence remains bound
# after challenge expiry.
changed = deepcopy(CHALLENGE)
changed["state"] = "expired"

assert verify(challenge=changed) is True

print("Test 26 passed: Historical evidence binding preserved")


# Test 27: Missing authoritative request fields.
for field in (
    "requestId",
    "requestHash",
    "requesterId",
    "expectedSenderId",
):

    changed = deepcopy(REQUEST)
    del changed[field]

    expect_error(
        "REQUEST_CHALLENGE_MISMATCH",
        lambda: verify(request=changed),
    )

print("Test 27 passed: Incomplete request rejected")


print("\nAll 27 corroboration binding tests passed!")