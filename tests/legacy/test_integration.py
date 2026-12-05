from datetime import datetime, timezone

from decisions.outcome_engine import (
    evaluate_outcome,
)

from decisions.result_service import (
    build_result_response,
)


UTC = timezone.utc

issued = datetime(
    2026, 11, 23, 12, 0,
    tzinfo=UTC,
)

expires = datetime(
    2026, 11, 23, 12, 10,
    tzinfo=UTC,
)


def evaluate(sender=None):

    result = evaluate_outcome(
        sender_decision=sender,
        corroborations=[],
        issued_at=issued,
        expires_at=expires,
        current_time=expires,
        requester_member_id="member_alex",
        expected_sender_member_id="member_mum",
        policy_version=1,
        required_corroborations=2,
        corroboration_unlock_minutes=5,
        early_corroboration_allowed=True,
    )

    return build_result_response({
        "requestId": "req_test",
        **result,
    })


assert evaluate()["reasonCode"] == (
    "NO_CORROBORATION"
)

print("Test 1 passed: Final unverified result")


sender = {
    "signedPayload": {
        "decision": "CONFIRMED",
        "policyVersion": 1,
        "signedAt": "2026-11-23T12:06:00Z",
    },
    "receivedAt": "2026-11-23T12:06:01Z",
    "acceptedAt": "2026-11-23T12:06:02Z",
}

assert evaluate(sender)["outcome"] == (
    "DIRECTLY_AUTHORISED"
)

print("Test 2 passed: Direct result integration")


sender["signedPayload"]["decision"] = "REJECTED"

assert evaluate(sender)["outcome"] == (
    "REJECTED"
)

print("Test 3 passed: Rejected result integration")


print("\nAll 3 outcome integration tests passed!")