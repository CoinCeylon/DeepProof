from datetime import datetime, timedelta, timezone

from decisions.outcome_engine import evaluate_outcome
from shared.schemas import OutcomeType


UTC = timezone.utc

ISSUED = datetime(2026, 11, 23, 12, 0, tzinfo=UTC)
EXPIRES = ISSUED + timedelta(minutes=10)

ALEX = "member_perera_alex"
MUM = "member_perera_mum"
DILINI = "member_perera_dilini"
KAMAL = "member_perera_kamal"
EXTRA = "member_perera_extra"


def timestamp(minute):
    return (
        ISSUED + timedelta(minutes=minute)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")


def sender_decision(
    decision="CONFIRMED",
    minute=8,
    policy_version=1,
    received_minute=None,
    accepted_minute=None,
):
    return {
        "signedPayload": {
            "decision": decision,
            "policyVersion": policy_version,
            "signedAt": timestamp(minute),
        },
        "signature": "test-signature",
        "policyDecisionId": "pd_sender_test",
        "receivedAt": timestamp(
            minute if received_minute is None
            else received_minute
        ),
        "acceptedAt": timestamp(
            minute if accepted_minute is None
            else accepted_minute
        ),
    }


def corroboration(
    member,
    minute,
    response="SUPPORTS_REQUEST",
    verified=True,
    eligible=True,
    policy_version=1,
    received_minute=None,
    accepted_minute=None,
):
    return {
        "signedPayload": {
            "corroboratorId": member,
            "decision": "CORROBORATED",
            "response": response,
            "policyVersion": policy_version,
            "signedAt": timestamp(minute),
        },
        "verified": verified,
        "eligible": eligible,
        "signature": "test-signature",
        "policyDecisionId": f"pd_{member}",
        "receivedAt": timestamp(
            minute if received_minute is None
            else received_minute
        ),
        "acceptedAt": timestamp(
            minute if accepted_minute is None
            else accepted_minute
        ),
    }


def check(
    sender=None,
    evidence=None,
    minute=11,
    threshold=2,
    policy_version=1,
    unlock_minutes=5,
    early_at=None,
    early_allowed=True,
    expires_at=EXPIRES,
    issued_at=ISSUED,
    current_time=None,
    requester_member_id=ALEX,
    expected_sender_member_id=MUM,
):
    return evaluate_outcome(
        sender_decision=sender,
        corroborations=(
            evidence if evidence is not None else []
        ),
        issued_at=issued_at,
        expires_at=expires_at,
        current_time=(
            ISSUED + timedelta(minutes=minute)
            if current_time is None
            else current_time
        ),
        requester_member_id=requester_member_id,
        expected_sender_member_id=expected_sender_member_id,
        policy_version=policy_version,
        required_corroborations=threshold,
        corroboration_unlock_minutes=unlock_minutes,
        early_corroboration_allowed=early_allowed,
        early_corroboration_requested_at=early_at,
    )


def assert_result(
    result,
    outcome,
    reason_code,
    is_final,
    policy_version=1,
):
    assert result["outcome"] == outcome.value
    assert result["reasonCode"] == reason_code
    assert result["isFinal"] is is_final
    assert result["policyVersion"] == policy_version
    assert isinstance(result["reason"], str)
    assert result["reason"].strip()

    assert set(result) == {
        "outcome",
        "reason",
        "reasonCode",
        "policyVersion",
        "isFinal",
    }


def expect_error(**kwargs):
    try:
        check(**kwargs)
    except ValueError:
        return

    raise AssertionError("Expected ValueError")


# Test 1: Direct confirmation.
assert_result(
    check(sender=sender_decision("CONFIRMED")),
    OutcomeType.DIRECTLY_AUTHORISED,
    "SENDER_CONFIRMED",
    True,
)
print("Test 1 passed: Direct confirmation")


# Test 2: Direct rejection.
assert_result(
    check(sender=sender_decision("REJECTED")),
    OutcomeType.REJECTED,
    "SENDER_REJECTED",
    True,
)
print("Test 2 passed: Direct rejection")


# Test 3: Rejection overrides supporting responses.
assert_result(
    check(
        sender=sender_decision("REJECTED"),
        evidence=[
            corroboration(DILINI, 6),
            corroboration(KAMAL, 7),
        ],
    ),
    OutcomeType.REJECTED,
    "SENDER_REJECTED",
    True,
)
print("Test 3 passed: Rejection takes precedence")


# Test 4: Confirmation overrides concerns.
assert_result(
    check(
        sender=sender_decision("CONFIRMED"),
        evidence=[
            corroboration(
                DILINI, 6, "RAISES_CONCERN"
            ),
        ],
    ),
    OutcomeType.DIRECTLY_AUTHORISED,
    "SENDER_CONFIRMED",
    True,
)
print("Test 4 passed: Confirmation overrides concerns")


# Test 5: Direct outcome is final before expiry.
assert_result(
    check(
        sender=sender_decision("CONFIRMED", minute=3),
        minute=4,
    ),
    OutcomeType.DIRECTLY_AUTHORISED,
    "SENDER_CONFIRMED",
    True,
)
print("Test 5 passed: Immediate direct final outcome")


# Test 6: Sufficient support before expiry is provisional.
assert_result(
    check(
        evidence=[
            corroboration(DILINI, 6),
            corroboration(KAMAL, 7),
        ],
        minute=8,
    ),
    OutcomeType.UNVERIFIED,
    "AWAITING_RESPONSES",
    False,
)
print("Test 6 passed: No final corroboration before expiry")


# Test 7: Threshold met after expiry.
assert_result(
    check(
        evidence=[
            corroboration(DILINI, 6),
            corroboration(KAMAL, 7),
        ],
    ),
    OutcomeType.CORROBORATED_NOT_AUTHORISED,
    "THRESHOLD_MET",
    True,
)
print("Test 7 passed: Threshold met")


# Test 8: Insufficient support.
assert_result(
    check(evidence=[corroboration(DILINI, 6)]),
    OutcomeType.UNVERIFIED,
    "THRESHOLD_NOT_MET",
    True,
)
print("Test 8 passed: Threshold not met")


# Test 9: Supporting response and concern.
assert_result(
    check(
        evidence=[
            corroboration(DILINI, 6),
            corroboration(KAMAL, 7, "RAISES_CONCERN"),
        ],
    ),
    OutcomeType.UNVERIFIED,
    "CORROBORATION_CONFLICT",
    True,
)
print("Test 9 passed: Conflicting corroboration")


# Test 10: Concerns only.
assert_result(
    check(
        evidence=[
            corroboration(DILINI, 6, "RAISES_CONCERN"),
        ],
    ),
    OutcomeType.UNVERIFIED,
    "CORROBORATION_CONCERN",
    True,
)
print("Test 10 passed: Concern-only outcome")


# Test 11: No accepted responses after expiry.
assert_result(
    check(),
    OutcomeType.UNVERIFIED,
    "NO_CORROBORATION",
    True,
)
print("Test 11 passed: No corroboration")


# Test 12: Concern blocks even when threshold is met.
assert_result(
    check(
        evidence=[
            corroboration(DILINI, 6),
            corroboration(KAMAL, 7),
            corroboration(EXTRA, 8, "RAISES_CONCERN"),
        ],
    ),
    OutcomeType.UNVERIFIED,
    "CORROBORATION_CONFLICT",
    True,
)
print("Test 12 passed: Concern blocks sufficient support")


# Test 13: Duplicate accepted member is an integrity error.
expect_error(
    evidence=[
        corroboration(DILINI, 6),
        corroboration(DILINI, 7),
    ],
)
print("Test 13 passed: Duplicate member rejected")


# Test 14: Requester membership excluded.
expect_error(
    evidence=[corroboration(ALEX, 6)],
)
print("Test 14 passed: Requester excluded")


# Test 15: Expected sender membership excluded.
expect_error(
    evidence=[corroboration(MUM, 6)],
)
print("Test 15 passed: Expected sender excluded")


# Test 16: Unverified evidence rejected.
expect_error(
    evidence=[
        corroboration(DILINI, 6, verified=False),
    ],
)
print("Test 16 passed: Unverified evidence rejected")


# Test 17: Ineligible evidence rejected.
expect_error(
    evidence=[
        corroboration(DILINI, 6, eligible=False),
    ],
)
print("Test 17 passed: Ineligible evidence rejected")


# Test 18: Missing verification flag rejected.
missing_verified = corroboration(DILINI, 6)
del missing_verified["verified"]

expect_error(evidence=[missing_verified])
print("Test 18 passed: Missing verification flag rejected")


# Test 19: Missing eligibility flag rejected.
missing_eligible = corroboration(DILINI, 6)
del missing_eligible["eligible"]

expect_error(evidence=[missing_eligible])
print("Test 19 passed: Missing eligibility flag rejected")


# Test 20: Historical acceptance is not re-evaluated
# against current membership or device trust.
historical = corroboration(DILINI, 6)
historical["trustedNow"] = False
historical["currentMembershipStatus"] = "removed"

assert_result(
    check(
        evidence=[
            historical,
            corroboration(KAMAL, 7),
        ],
    ),
    OutcomeType.CORROBORATED_NOT_AUTHORISED,
    "THRESHOLD_MET",
    True,
)
print("Test 20 passed: Historical acceptance preserved")


# Test 21: Corroboration before normal unlock rejected.
expect_error(
    evidence=[corroboration(DILINI, 3)],
)
print("Test 21 passed: Premature corroboration rejected")


# Test 22: Exact normal unlock accepted.
assert_result(
    check(
        evidence=[
            corroboration(DILINI, 5),
            corroboration(KAMAL, 6),
        ],
    ),
    OutcomeType.CORROBORATED_NOT_AUTHORISED,
    "THRESHOLD_MET",
    True,
)
print("Test 22 passed: Exact unlock boundary accepted")


# Test 23: Requester-initiated early corroboration.
assert_result(
    check(
        evidence=[
            corroboration(DILINI, 2),
            corroboration(KAMAL, 3),
        ],
        early_at=ISSUED + timedelta(minutes=2),
    ),
    OutcomeType.CORROBORATED_NOT_AUTHORISED,
    "THRESHOLD_MET",
    True,
)
print("Test 23 passed: Early corroboration accepted")


# Test 24: Early corroboration disabled by policy.
expect_error(
    early_at=ISSUED + timedelta(minutes=2),
    early_allowed=False,
)
print("Test 24 passed: Early corroboration policy enforced")


# Test 25: Late early request must not delay normal unlock.
assert_result(
    check(
        evidence=[
            corroboration(DILINI, 5),
            corroboration(KAMAL, 6),
        ],
        early_at=ISSUED + timedelta(minutes=6),
    ),
    OutcomeType.CORROBORATED_NOT_AUTHORISED,
    "THRESHOLD_MET",
    True,
)

print("Test 25 passed: Late early request does not delay availability")


# Test 26: Corroboration signed exactly at expiry rejected.
expect_error(
    evidence=[corroboration(DILINI, 10)],
)
print("Test 26 passed: Exact expiry signing rejected")


# Test 27: Signed before expiry but received at expiry.
expect_error(
    evidence=[
        corroboration(
            DILINI,
            9,
            received_minute=10,
            accepted_minute=10,
        ),
    ],
)
print("Test 27 passed: Late receipt rejected")


# Test 28: Received before expiry but accepted at expiry.
expect_error(
    evidence=[
        corroboration(
            DILINI,
            8,
            received_minute=9,
            accepted_minute=10,
        ),
    ],
)
print("Test 28 passed: Late acceptance rejected")


# Test 29: Direct decision accepted at expiry rejected.
expect_error(
    sender=sender_decision(
        minute=8,
        received_minute=9,
        accepted_minute=10,
    ),
)
print("Test 29 passed: Late direct acceptance rejected")


# Test 30: Final corroboration evaluation at exact expiry.
assert_result(
    check(
        minute=10,
        evidence=[
            corroboration(DILINI, 6),
            corroboration(KAMAL, 7),
        ],
    ),
    OutcomeType.CORROBORATED_NOT_AUTHORISED,
    "THRESHOLD_MET",
    True,
)
print("Test 30 passed: Final evaluation at expiry")


# Test 31: Configurable threshold of one.
assert_result(
    check(
        threshold=1,
        evidence=[corroboration(DILINI, 6)],
    ),
    OutcomeType.CORROBORATED_NOT_AUTHORISED,
    "THRESHOLD_MET",
    True,
)
print("Test 31 passed: Configurable lower threshold")


# Test 32: Configurable threshold of three.
assert_result(
    check(
        threshold=3,
        evidence=[
            corroboration(DILINI, 6),
            corroboration(KAMAL, 7),
        ],
    ),
    OutcomeType.UNVERIFIED,
    "THRESHOLD_NOT_MET",
    True,
)
print("Test 32 passed: Configurable higher threshold")


# Test 33: Configurable timing and stored deadline.
assert_result(
    check(
        unlock_minutes=3,
        expires_at=ISSUED + timedelta(minutes=15),
        minute=15,
        evidence=[
            corroboration(DILINI, 3),
            corroboration(KAMAL, 12),
        ],
    ),
    OutcomeType.CORROBORATED_NOT_AUTHORISED,
    "THRESHOLD_MET",
    True,
)
print("Test 33 passed: Policy-configured timing")


# Test 34: Direct decision policy mismatch.
expect_error(
    sender=sender_decision(policy_version=2),
)
print("Test 34 passed: Direct policy mismatch rejected")


# Test 35: Corroboration policy mismatch.
expect_error(
    evidence=[
        corroboration(DILINI, 6, policy_version=2),
    ],
)
print("Test 35 passed: Corroboration policy mismatch rejected")


# Test 36: Original policy version two preserved.
assert_result(
    check(
        policy_version=2,
        threshold=1,
        evidence=[
            corroboration(DILINI, 6, policy_version=2),
        ],
    ),
    OutcomeType.CORROBORATED_NOT_AUTHORISED,
    "THRESHOLD_MET",
    True,
    policy_version=2,
)
print("Test 36 passed: Original policy version preserved")


# Test 37: Invalid policy configurations rejected.
for invalid_threshold in (0, -1, True, "2", 2.0):
    expect_error(threshold=invalid_threshold)

for invalid_version in (
    0, -1, True, "1", 1.0, None, 9007199254740992
):
    expect_error(policy_version=invalid_version)

for invalid_unlock in (-1, True, "5", 5.0, 10, 11):
    expect_error(unlock_minutes=invalid_unlock)

print("Test 37 passed: Invalid policy configuration rejected")


# Test 38: Invalid signed response and decision rejected.
expect_error(
    evidence=[
        corroboration(DILINI, 6, "UNKNOWN_RESPONSE"),
    ],
)

invalid_decision = corroboration(DILINI, 6)
invalid_decision["signedPayload"]["decision"] = "CONFIRMED"

expect_error(evidence=[invalid_decision])

expect_error(
    sender=sender_decision("UNKNOWN_DECISION"),
)
print("Test 38 passed: Invalid evidence values rejected")


# Test 39: Invalid timestamps and timestamp ordering.
expect_error(
    current_time=datetime(2026, 11, 23, 12, 11),
)

expect_error(
    evidence=[
        corroboration(
            DILINI,
            7,
            received_minute=6,
            accepted_minute=8,
        ),
    ],
)

expect_error(
    sender=sender_decision(minute=8),
    minute=7,
)

expect_error(
    expires_at=ISSUED,
)

print("Test 39 passed: Invalid timestamps rejected")


# Test 40: No evidence before expiry remains provisional.
assert_result(
    check(minute=2),
    OutcomeType.UNVERIFIED,
    "AWAITING_RESPONSES",
    False,
)
print("Test 40 passed: Provisional outcome without evidence")


print("\nAll 40 outcome engine tests passed!")