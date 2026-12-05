from datetime import datetime, timezone

from decisions.status import (
    change_request_status,
    get_effective_status,
)
from shared.schemas import RequestStatus


NOW = datetime(
    2026, 11, 23, 12, 5, tzinfo=timezone.utc
)


def expect_invalid_transition(current, new):
    try:
        change_request_status(current, new)
    except ValueError:
        return

    raise AssertionError("Invalid transition accepted")


def expect_invalid_status(request, challenge=None, now=NOW):
    try:
        get_effective_status(request, challenge, now)
    except ValueError:
        return

    raise AssertionError("Invalid status accepted")


# Shared request fixture
request = {
    "requestId": "req_001",
    "status": "delivered",
}

# Shared challenge fixture
challenge = {
    "challengeId": "ch_001",
    "requestId": "req_001",
    "state": "issued",
    "expiresAt": "2026-11-23T12:10:00Z",
}


# Test 1: Created -> Delivered
assert change_request_status(
    RequestStatus.CREATED,
    RequestStatus.DELIVERED,
) == RequestStatus.DELIVERED
print("Test 1 passed: Created to delivered")


# Test 2: Delivered -> Confirmed
assert change_request_status(
    RequestStatus.DELIVERED,
    RequestStatus.CONFIRMED,
) == RequestStatus.CONFIRMED
print("Test 2 passed: Delivered to confirmed")


# Test 3: Delivered -> Rejected
assert change_request_status(
    RequestStatus.DELIVERED,
    RequestStatus.REJECTED,
) == RequestStatus.REJECTED
print("Test 3 passed: Delivered to rejected")


# Test 4: Delivered -> Cancelled
assert change_request_status(
    RequestStatus.DELIVERED,
    RequestStatus.CANCELLED,
) == RequestStatus.CANCELLED
print("Test 4 passed: Delivered to cancelled")


# Test 5: Confirmed cannot change
expect_invalid_transition(
    RequestStatus.CONFIRMED,
    RequestStatus.REJECTED,
)
print("Test 5 passed: Confirmed is terminal")


# Test 6: Rejected cannot change
expect_invalid_transition(
    RequestStatus.REJECTED,
    RequestStatus.CONFIRMED,
)
print("Test 6 passed: Rejected is terminal")


# Test 7: Expired cannot change
expect_invalid_transition(
    RequestStatus.EXPIRED,
    RequestStatus.CONFIRMED,
)
print("Test 7 passed: Expired is terminal")


# Test 8: Cancelled cannot change
expect_invalid_transition(
    RequestStatus.CANCELLED,
    RequestStatus.DELIVERED,
)
print("Test 8 passed: Cancelled is terminal")


# Test 9: Delivered request before expiry
assert get_effective_status(
    request,
    challenge,
    NOW,
) == RequestStatus.DELIVERED
print("Test 9 passed: Active request stays delivered")


# Test 10: Delivered request after expiry
assert get_effective_status(
    request,
    {
        **challenge,
        "expiresAt": "2026-11-23T12:04:00Z",
    },
    NOW,
) == RequestStatus.EXPIRED
print("Test 10 passed: Expired request detected")


# Test 11: Exact expiry boundary
assert get_effective_status(
    request,
    {
        **challenge,
        "expiresAt": "2026-11-23T12:05:00Z",
    },
    NOW,
) == RequestStatus.EXPIRED
print("Test 11 passed: Exact expiry boundary")


# Test 12: Created request without challenge
assert get_effective_status(
    {
        "requestId": "req_001",
        "status": "created",
    },
    None,
    NOW,
) == RequestStatus.CREATED
print("Test 12 passed: Created remains created")


# Test 13: Confirmed status remains terminal
assert get_effective_status(
    {
        "requestId": "req_001",
        "status": "confirmed",
    },
    None,
    NOW,
) == RequestStatus.CONFIRMED
print("Test 13 passed: Confirmed remains terminal")


# Test 14: Invalid status rejected
expect_invalid_status(
    {"status": "UNKNOWN"}
)
print("Test 14 passed: Unknown status rejected")


# Test 15: Invalid challenge expiry timestamp
expect_invalid_status(
    request,
    {
        **challenge,
        "expiresAt": "23-11-2026",
    },
)
print("Test 15 passed: Invalid expiry rejected")


# Test 16: Naive current time rejected
expect_invalid_status(
    request,
    challenge,
    datetime(2026, 11, 23, 12, 5),
)
print("Test 16 passed: Naive current time rejected")


# Test 17: Delivered request without challenge
expect_invalid_status(
    request,
    None,
)
print("Test 17 passed: Missing challenge rejected")


# Test 18: Challenge belongs to another request
expect_invalid_status(
    request,
    {
        **challenge,
        "requestId": "req_002",
    },
)
print("Test 18 passed: Mismatched challenge rejected")


# Test 19: Created request with active challenge
assert get_effective_status(
    {
        **request,
        "status": "created",
    },
    challenge,
    NOW,
) == RequestStatus.CREATED
print("Test 19 passed: Created request with active challenge")


# Test 20: Created request with expired challenge
assert get_effective_status(
    {
        **request,
        "status": "created",
    },
    {
        **challenge,
        "expiresAt": "2026-11-23T12:04:00Z",
    },
    NOW,
) == RequestStatus.EXPIRED
print("Test 20 passed: Created request expiry detected")


# Test 21: Confirmed request with expired challenge
assert get_effective_status(
    {
        **request,
        "status": "confirmed",
    },
    {
        **challenge,
        "expiresAt": "2026-11-23T12:04:00Z",
    },
    NOW,
) == RequestStatus.CONFIRMED
print("Test 21 passed: Confirmed status preserved after expiry")


print("\nAll 21 status tests passed!")