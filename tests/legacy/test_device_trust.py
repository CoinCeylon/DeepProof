from datetime import datetime, timezone

from decisions.device_trust import (
    is_trusted_at,
    verify_device_trust_at_signing,
    get_device_trust_status,
)
from decisions.validation import DecisionValidationException
from shared.schemas import DecisionError


def utc(hour, minute):
    return datetime(
        2026, 11, 23, hour, minute,
        tzinfo=timezone.utc
    )


# Mum's phone was registered at 9 AM
# and suspended at 11 AM.
device = {
    "deviceId": "DEVICE-MUM-PHONE",
    "ownerId": "USER-MUM",
    "registeredAt": "2026-11-23T09:00:00Z",
    "suspendedAt": "2026-11-23T11:00:00Z",
}


# Test 1: Trusted before suspension
assert is_trusted_at(device, utc(10, 30))
print("Test 1 passed: Device trusted before suspension")


# Test 2: Not trusted after suspension
assert not is_trusted_at(device, utc(11, 30))
print("Test 2 passed: Suspended device rejected")


# Test 3: Valid signing before suspension
verify_device_trust_at_signing(
    device,
    utc(10, 30),
)
print("Test 3 passed: Earlier signing remains valid")


# Test 4: Signing after suspension rejected
try:
    verify_device_trust_at_signing(
        device,
        utc(11, 30),
    )
    raise AssertionError("Suspended device was accepted")
except DecisionValidationException as exc:
    assert exc.code == DecisionError.DEVICE_SUSPENDED

print("Test 4 passed: Signing after suspension rejected")


# Test 5: Historical and current trust differ
status = get_device_trust_status(
    device,
    signed_at=utc(10, 30),
    current_time=utc(11, 30),
)

assert status == {
    "trustedAtSigning": True,
    "trustedNow": False,
}

print("Test 5 passed: Historical trust preserved")


# Test 6: Device cannot sign before registration
assert not is_trusted_at(device, utc(8, 30))
print("Test 6 passed: Unregistered device rejected")


print("\nAll 6 device trust tests passed!")
