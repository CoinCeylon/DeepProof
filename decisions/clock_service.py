from datetime import datetime, timezone
from typing import Protocol


class ClockService(Protocol):

    def now(self) -> datetime:
        ...


def get_authoritative_time(
    clock_service: ClockService,
) -> datetime:

    value = clock_service.now()

    if (
        not isinstance(value, datetime)
        or value.utcoffset() is None
    ):
        raise ValueError(
            "INVALID_AUTHORITATIVE_CLOCK"
        )

    return value.astimezone(timezone.utc)


def format_timestamp(
    value: datetime,
) -> str:

    if (
        not isinstance(value, datetime)
        or value.utcoffset() is None
    ):
        raise ValueError("INVALID_TIMESTAMP")

    return value.astimezone(
        timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%SZ")