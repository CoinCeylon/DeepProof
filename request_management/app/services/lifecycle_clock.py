"""
DeepProof - Authoritative Lifecycle Clock Adapter

Owner: Person 2

Configure with the shared authoritative clock
during integration.

Supports both timezone-aware UTC datetime values
and UTC timestamp strings with second precision.
"""

from collections.abc import Callable
from datetime import datetime, timezone


# --------------------------------------------------
# 1. Authoritative clock configuration
# --------------------------------------------------

_clock: Callable[[], datetime] | None = None


def configure_lifecycle_clock(
    clock: Callable[[], datetime],
) -> None:

    if not callable(clock):

        raise TypeError(
            "Clock must be callable."
        )

    global _clock

    _clock = clock


# --------------------------------------------------
# 2. Authoritative UTC datetime
# --------------------------------------------------

def lifecycle_now_datetime() -> datetime:
    """
    Read the configured authoritative clock once.

    Return a timezone-aware UTC datetime with
    second-level precision.

    No fallback to the local system clock is
    permitted.
    """

    if _clock is None:

        raise RuntimeError(
            "Lifecycle clock has not been configured."
        )

    value = _clock()

    if (
        not isinstance(value, datetime)
        or value.utcoffset() is None
    ):

        raise ValueError(
            "Clock must return an aware datetime."
        )

    return value.astimezone(
        timezone.utc
    ).replace(
        microsecond=0
    )


# --------------------------------------------------
# 3. Authoritative UTC timestamp string
# --------------------------------------------------

def lifecycle_now() -> str:
    """
    Return the authoritative UTC timestamp using
    the existing lifecycle timestamp contract.

    Format: YYYY-MM-DDTHH:MM:SSZ
    """

    return lifecycle_now_datetime().strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
