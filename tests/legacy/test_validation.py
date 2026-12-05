from datetime import datetime, timezone
from copy import deepcopy

from decisions.validation import (
    validate_decision,
    DecisionValidationException,
)
from shared.schemas import DecisionError


NOW = datetime(2026, 11, 23, 10, 30, tzinfo=timezone.utc)

request = {
    "requestId": "REQ-001",
    "expectedSenderId": "USER-MUM",
    "acceptedDecision": None,
}

challenge = {
    "state": "issued",
    "expiresAt": "2026-11-23T10:40:00Z",
}

device = {
    "ownerId": "USER-MUM",
    "status": "ACTIVE",
}


def check_failure(expected_error, **changes):
    r = deepcopy(request)
    c = deepcopy(challenge)
    d = deepcopy(device)

    r.update(changes.get("request", {}))
    c.update(changes.get("challenge", {}))
    d.update(changes.get("device", {}))

    try:
        validate_decision(
            request=r,
            challenge=c,
            current_user_id=changes.get(
                "user_id", "USER-MUM"
            ),
            device=d,
            current_time=changes.get("now", NOW),
        )
    except DecisionValidationException as exc:
        assert exc.code == expected_error
        return

    raise AssertionError(
        f"Expected {expected_error.value} but validation passed"
    )


# Test 1: Valid sender and device
validate_decision(
    request=request,
    challenge=challenge,
    current_user_id="USER-MUM",
    device=device,
    current_time=NOW,
)
print("Test 1 passed: Valid sender and device")


# Test 2: Wrong sender
check_failure(
    DecisionError.UNAUTHORISED_SENDER,
    user_id="USER-ALEX",
)
print("Test 2 passed: Wrong sender rejected")


# Test 3: Suspended device
check_failure(
    DecisionError.DEVICE_NOT_TRUSTED,
    device={"status": "SUSPENDED"},
)
print("Test 3 passed: Suspended device rejected")


# Test 4: Expired challenge
check_failure(
    DecisionError.CHALLENGE_EXPIRED,
    now=datetime(2026, 11, 23, 10, 41, tzinfo=timezone.utc),
)
print("Test 4 passed: Expired challenge rejected")


# Test 5: Used challenge
check_failure(
    DecisionError.CHALLENGE_ALREADY_USED,
    challenge={"state": "used"},
)
print("Test 5 passed: Used challenge rejected")


# Test 6: Duplicate decision
check_failure(
    DecisionError.DECISION_ALREADY_ACCEPTED,
    request={"acceptedDecision": "CONFIRMED"},
)
print("Test 6 passed: Duplicate decision rejected")


# Test 7: Explicitly expired challenge state
check_failure(
    DecisionError.CHALLENGE_EXPIRED,
    challenge={"state": "expired"},
)
print("Test 7 passed: Expired challenge state rejected")


# Test 8: Unrecognised challenge state
check_failure(
    DecisionError.INVALID_REQUEST,
    challenge={"state": "unknown"},
)
print("Test 8 passed: Invalid challenge state rejected")


print("\nAll 8 validation tests passed!")
