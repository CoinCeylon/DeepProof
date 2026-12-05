from datetime import datetime, timezone

from shared.schemas import DecisionError
from decisions.validation import DecisionValidationException


def parse_utc(timestamp: str) -> datetime:
    """Convert an ISO 8601 timestamp to UTC."""
    parsed = datetime.fromisoformat(
        timestamp.replace("Z", "+00:00")
    )

    if parsed.tzinfo is None:
        raise ValueError("Timestamp must include timezone")

    return parsed.astimezone(timezone.utc)


def is_trusted_at(
    device: dict,
    checked_at: datetime,
) -> bool:
    """
    Check device trust at a particular time.

    Local test implementation only.
    Person 1's trust service will replace this.
    """
    if checked_at.tzinfo is None:
        raise ValueError("checked_at must be timezone-aware")

    checked_at = checked_at.astimezone(timezone.utc)

    registered_at = parse_utc(device["registeredAt"])

    if checked_at < registered_at:
        return False

    suspended_at = device.get("suspendedAt")

    if suspended_at is not None:
        if checked_at >= parse_utc(suspended_at):
            return False

    return True


def verify_device_trust_at_signing(
    device: dict,
    signed_at: datetime,
) -> None:
    """
    Reject decisions signed by an untrusted device.
    """
    if not is_trusted_at(device, signed_at):
        raise DecisionValidationException(
            DecisionError.DEVICE_SUSPENDED
        )


def get_device_trust_status(
    device: dict,
    signed_at: datetime,
    current_time: datetime,
) -> dict:
    """
    Return historical and current trust separately.
    """
    return {
        "trustedAtSigning": is_trusted_at(
            device, signed_at
        ),
        "trustedNow": is_trusted_at(
            device, current_time
        ),
    }
