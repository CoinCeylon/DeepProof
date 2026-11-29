"""Person 2 clock adapter; configure with authoritative clock at integration."""
from collections.abc import Callable
from datetime import datetime, timezone

_clock: Callable[[], datetime] | None = None


def configure_lifecycle_clock(clock: Callable[[], datetime]) -> None:
    if not callable(clock):
        raise TypeError('Clock must be callable.')
    global _clock
    _clock = clock


def lifecycle_now() -> str:
    if _clock is None:
        raise RuntimeError('Lifecycle clock has not been configured.')
    value = _clock()
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError('Clock must return an aware datetime.')
    return value.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
