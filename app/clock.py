from datetime import datetime, timedelta, timezone
from threading import RLock
from contextlib import contextmanager

_demo_offset_seconds = 0
_lock = RLock()


def real_now() -> datetime:
    return datetime.now(timezone.utc)


def now() -> datetime:
    with _lock:
        return real_now() + timedelta(seconds=_demo_offset_seconds)


def advance_time(seconds: int) -> datetime:
    global _demo_offset_seconds
    if type(seconds) is not int or seconds < 0:
        raise ValueError('seconds must be a non-negative integer')
    with _lock:
        _demo_offset_seconds += seconds
        return now()


def reset_time() -> datetime:
    global _demo_offset_seconds
    with _lock:
        _demo_offset_seconds = 0
        return now()


# Compatibility with the earlier app.clock function names.
advance_demo_time = advance_time
reset_demo_time = reset_time


def format_timestamp(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('Timestamp must be timezone-aware')
    return value.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


@contextmanager
def preserve_clock_on_failure():
    """Restore the original demo offset if an operation fails.

    Intended for controlled offline operations only.

    This does not provide database transaction isolation
    or make concurrent backend reset safe.
    """

    global _demo_offset_seconds

    with _lock:
        original_offset = _demo_offset_seconds

        try:
            yield

        except BaseException:
            _demo_offset_seconds = original_offset
            raise
