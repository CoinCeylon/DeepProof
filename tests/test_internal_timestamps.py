"""Internal event precision and canonical compatibility."""

from datetime import datetime, timedelta, timezone

import pytest

from app import clock


BASE = datetime(
    2026, 12, 3, 10, 0, 0,
    tzinfo=timezone.utc,
)


def test_canonical_timestamp_unchanged():
    value = BASE.replace(microsecond=123456)

    assert clock.format_timestamp(value) == (
        "2026-12-03T10:00:00Z"
    )


def test_internal_timestamp_preserves_precision():
    value = BASE.replace(microsecond=123456)

    assert clock.format_internal_timestamp(value) == (
        "2026-12-03T10:00:00.123456Z"
    )


def test_internal_timestamp_zero_microseconds():
    assert clock.format_internal_timestamp(BASE) == (
        "2026-12-03T10:00:00.000000Z"
    )


def test_internal_timestamp_normalizes_timezone():
    local = datetime(
        2026, 12, 3, 15, 30, 0, 123456,
        tzinfo=timezone(timedelta(hours=5, minutes=30)),
    )

    assert clock.format_internal_timestamp(local) == (
        "2026-12-03T10:00:00.123456Z"
    )


def test_internal_timestamp_roundtrip():
    original = BASE.replace(microsecond=987654)

    formatted = clock.format_internal_timestamp(
        original
    )

    assert clock.parse_internal_timestamp(
        formatted
    ) == original


def test_internal_timestamp_reads_legacy_records():
    assert clock.parse_internal_timestamp(
        "2026-12-03T10:00:00Z"
    ) == BASE


def test_internal_timestamp_distinguishes_same_second():
    first = BASE.replace(microsecond=100000)
    second = BASE.replace(microsecond=400000)
    third = BASE.replace(microsecond=800000)

    assert (
        clock.format_timestamp(first)
        == clock.format_timestamp(second)
        == clock.format_timestamp(third)
    )

    parsed = [
        clock.parse_internal_timestamp(
            clock.format_internal_timestamp(value)
        )
        for value in (first, second, third)
    ]

    assert parsed[0] < parsed[1] < parsed[2]


def test_internal_timestamp_mixed_format_ordering():
    legacy = clock.parse_internal_timestamp(
        "2026-12-03T10:00:00Z"
    )

    precise = clock.parse_internal_timestamp(
        "2026-12-03T10:00:00.000001Z"
    )

    assert legacy < precise


@pytest.mark.parametrize(
    "value",
    [
        None,
        "2026-12-03",
        datetime(2026, 12, 3, 10, 0, 0),
    ],
)
def test_internal_formatter_refuses_invalid_values(value):
    with pytest.raises(ValueError):
        clock.format_internal_timestamp(value)


@pytest.mark.parametrize(
    "value",
    [
        None,
        123,
        "",
        "2026-12-03T10:00:00",
        "2026-12-03T10:00:00+00:00",
        "2026-12-03T10:00:00.123Z",
        "2026-12-03T10:00:00.1234567Z",
        "2026-12-03T10:00:00.123456z",
        "2026-13-03T10:00:00Z",
        "2026-12-03T10:00:60Z",
    ],
)
def test_internal_parser_refuses_invalid_values(value):
    with pytest.raises(ValueError):
        clock.parse_internal_timestamp(value)


def test_internal_timestamp_preserves_original_clock(
    monkeypatch,
):
    original = BASE.replace(microsecond=654321)

    monkeypatch.setattr(
        clock,
        "now",
        lambda: original,
    )

    formatted = clock.format_internal_timestamp(
        clock.now()
    )

    assert formatted == (
        "2026-12-03T10:00:00.654321Z"
    )

    assert clock.now() == original
