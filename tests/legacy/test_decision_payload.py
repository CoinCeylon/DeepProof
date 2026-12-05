from copy import deepcopy
from datetime import datetime, timezone

from decisions.decision_payload import (
    build_signed_decision_payload,
)


REQUEST = {
    "requestId":
        "req_550e8400-e29b-41d4-a716-446655440000",
    "requestHash": "a" * 64,
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "policyVersion": 1,
}

CHALLENGE = {
    "challengeId":
        "ch_550e8400-e29b-41d4-a716-446655440001",
    "requestId": REQUEST["requestId"],
    "requestHash": REQUEST["requestHash"],
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "challengeCommitment": "b" * 64,
    "expiresAt": "2026-11-23T12:10:00Z",
}


def build(decision="CONFIRMED", **overrides):

    arguments = {
        "request": deepcopy(REQUEST),
        "challenge": deepcopy(CHALLENGE),
        "device_id": "device_mum",
        "decision": decision,
        "signed_at": datetime(
            2026, 11, 23, 12, 6,
            tzinfo=timezone.utc,
        ),
    }

    arguments.update(overrides)

    return build_signed_decision_payload(
        **arguments
    )


payload = build()

assert payload["decision"] == "CONFIRMED"
assert payload["policyVersion"] == 1
assert payload["version"] == 1
assert payload["requestHash"] == "a" * 64
assert payload["challengeCommitment"] == "b" * 64
assert payload["signedAt"] == (
    "2026-11-23T12:06:00Z"
)

print("Test 1 passed: Confirmed payload")


assert build("REJECTED")["decision"] == (
    "REJECTED"
)

print("Test 2 passed: Rejected payload")


request = deepcopy(REQUEST)
request["policyVersion"] = 3

assert build(
    request=request
)["policyVersion"] == 3

print("Test 3 passed: Historical policy version")


try:
    build("UNKNOWN")

except ValueError:
    pass

else:
    raise AssertionError(
        "Invalid decision accepted"
    )

print("Test 4 passed: Invalid decision rejected")


print("\nAll 4 decision payload tests passed!")