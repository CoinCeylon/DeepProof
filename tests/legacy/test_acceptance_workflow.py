from datetime import datetime, timezone
from unittest.mock import Mock

from decisions.acceptance_workflow import (
    accept_sender_decision,
)


def arguments():

    return {
        "request_service": Mock(),
        "membership_service": Mock(),
        "identity_service": Mock(),
        "policy_service": Mock(),
        "clock_service": Mock(),
        "authenticated_user_id": "mum",
        "challenge_id": "ch_test",
        "device_id": "device_mum",
        "decision": "CONFIRMED",
        "submission_id": "sub_550e8400-e29b-41d4-a716-446655440000",
        "submitted_at": datetime.now(
            timezone.utc
        ),
    }


def expect_error(code, **overrides):

    values = arguments()
    values.update(overrides)

    try:

        accept_sender_decision(**values)

    except ValueError as exc:

        assert str(exc) == code

    else:

        raise AssertionError(
            f"Expected {code}"
        )


# Test 1: Invalid decision

expect_error(
    "INVALID_REQUEST",
    decision="UNKNOWN",
)

print("Test 1 passed: Invalid decision rejected")


# Test 2: Timezone-naive timestamp

expect_error(
    "INVALID_SUBMITTED_TIME",
    submitted_at=datetime.now(),
)

print("Test 2 passed: Naive timestamp rejected")


# Test 3: Missing timestamp

expect_error(
    "INVALID_SUBMITTED_TIME",
    submitted_at=None,
)

print("Test 3 passed: Missing timestamp rejected")


print("\nAll 3 acceptance precondition tests passed!")