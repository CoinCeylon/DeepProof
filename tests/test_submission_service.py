"""
DeepProof - Shared Submission Infrastructure Tests

Owner: Person 2

Tests submission identity, immutable context,
authoritative timestamp capture and lifecycle
clock compatibility.
"""

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from uuid import UUID

import pytest

from request_management.app.services import lifecycle_clock
from request_management.app.services import submission_service

from request_management.app.services.lifecycle_clock import (
    configure_lifecycle_clock,
    lifecycle_now,
    lifecycle_now_datetime,
)

from request_management.app.services.submission_service import (
    SubmissionContext,
    generate_submission_id,
    validate_submission_id,
    validate_submission_timestamp,
    capture_submission_timestamp,
    create_submission_context,
)


# --------------------------------------------------
# 1. Shared test constants and fixtures
# --------------------------------------------------

VALID_SUBMISSION_ID = (
    "sub_550e8400-e29b-41d4-a716-446655440000"
)

SECOND_SUBMISSION_ID = (
    "sub_550e8400-e29b-41d4-a716-446655440001"
)

VALID_TIMESTAMP = datetime(
    2026, 11, 30, 8, 30, 0,
    tzinfo=timezone.utc,
)


@pytest.fixture(autouse=True)
def isolate_authoritative_clock(monkeypatch):
    """
    Isolate the global clock configuration.

    Pytest restores the original configuration
    after each test.
    """

    monkeypatch.setattr(
        lifecycle_clock,
        "_clock",
        None,
    )


# --------------------------------------------------
# 2. Submission ID generation
# --------------------------------------------------

def test_generate_submission_id_prefix():

    assert generate_submission_id().startswith(
        "sub_"
    )


def test_generate_submission_id_length():

    assert len(generate_submission_id()) == 40


def test_generate_submission_id_lowercase():

    submission_id = generate_submission_id()

    assert submission_id == submission_id.lower()


def test_generate_submission_id_uuid4():

    submission_id = generate_submission_id()

    uuid_value = UUID(submission_id[4:])

    assert uuid_value.version == 4

    assert str(uuid_value) == submission_id[4:]


def test_generated_submission_id_is_valid():

    submission_id = generate_submission_id()

    assert validate_submission_id(
        submission_id
    ) == submission_id


def test_generated_submission_ids_are_unique():

    identifiers = {
        generate_submission_id()
        for _ in range(1000)
    }

    assert len(identifiers) == 1000


# --------------------------------------------------
# 3. Submission ID validation
# --------------------------------------------------

def test_validate_submission_id_preserves_value():

    assert validate_submission_id(
        VALID_SUBMISSION_ID
    ) == VALID_SUBMISSION_ID


@pytest.mark.parametrize(
    "invalid_id",
    [
        None,
        True,
        False,
        123,
        1.5,
        [],
        {},
        b"sub_example",
    ],
)
def test_submission_id_rejects_invalid_types(
    invalid_id,
):

    with pytest.raises(TypeError):

        validate_submission_id(invalid_id)


@pytest.mark.parametrize(
    "invalid_id",
    [
        "",
        " ",
        "sub_",
        "invalid",
        "req_550e8400-e29b-41d4-a716-446655440000",
        "ch_550e8400-e29b-41d4-a716-446655440000",
        "SUB_550e8400-e29b-41d4-a716-446655440000",
        "sub_550E8400-E29B-41D4-A716-446655440000",
        "sub_550e8400e29b41d4a716446655440000",
        "550e8400-e29b-41d4-a716-446655440000",
        "sub_550e8400-e29b-41d4-a716-44665544000",
        "sub_550e8400-e29b-41d4-a716-4466554400000",
        "sub_550e840g-e29b-41d4-a716-446655440000",
        " " + VALID_SUBMISSION_ID,
        VALID_SUBMISSION_ID + " ",
        VALID_SUBMISSION_ID + "\n",
        VALID_SUBMISSION_ID + "\t",
        VALID_SUBMISSION_ID + "\x00",
    ],
)
def test_submission_id_rejects_invalid_format(
    invalid_id,
):

    with pytest.raises(ValueError):

        validate_submission_id(invalid_id)


@pytest.mark.parametrize(
    "invalid_id",
    [
        "sub_550e8400-e29b-11d4-a716-446655440000",
        "sub_550e8400-e29b-21d4-a716-446655440000",
        "sub_550e8400-e29b-31d4-a716-446655440000",
        "sub_550e8400-e29b-51d4-a716-446655440000",
        "sub_550e8400-e29b-61d4-a716-446655440000",
        "sub_550e8400-e29b-71d4-a716-446655440000",
        "sub_550e8400-e29b-81d4-a716-446655440000",
        "sub_00000000-0000-0000-0000-000000000000",
    ],
)
def test_submission_id_rejects_non_uuid4(
    invalid_id,
):

    with pytest.raises(ValueError):

        validate_submission_id(invalid_id)


@pytest.mark.parametrize(
    "invalid_id",
    [
        "sub_550e8400-e29b-41d4-0716-446655440000",
        "sub_550e8400-e29b-41d4-c716-446655440000",
        "sub_550e8400-e29b-41d4-e716-446655440000",
    ],
)
def test_submission_id_rejects_invalid_uuid_variant(
    invalid_id,
):

    with pytest.raises(ValueError):

        validate_submission_id(invalid_id)


# --------------------------------------------------
# 4. Submission timestamp validation
# --------------------------------------------------

def test_validate_submission_timestamp():

    assert validate_submission_timestamp(
        VALID_TIMESTAMP
    ) is VALID_TIMESTAMP


@pytest.mark.parametrize(
    "invalid_timestamp",
    [
        None,
        True,
        False,
        123,
        1.5,
        "2026-11-30T08:30:00Z",
        [],
        {},
        b"2026-11-30T08:30:00Z",
    ],
)
def test_timestamp_rejects_invalid_types(
    invalid_timestamp,
):

    with pytest.raises(TypeError):

        validate_submission_timestamp(
            invalid_timestamp
        )


def test_timestamp_rejects_naive_datetime():

    with pytest.raises(
        ValueError,
        match="timezone-aware",
    ):

        validate_submission_timestamp(
            VALID_TIMESTAMP.replace(tzinfo=None)
        )


@pytest.mark.parametrize(
    "offset",
    [
        timedelta(hours=1),
        timedelta(hours=-1),
        timedelta(hours=5, minutes=30),
        timedelta(hours=-8),
    ],
)
def test_timestamp_rejects_non_utc_offset(offset):

    timestamp = VALID_TIMESTAMP.astimezone(
        timezone(offset)
    )

    with pytest.raises(
        ValueError,
        match="must be UTC",
    ):

        validate_submission_timestamp(timestamp)


@pytest.mark.parametrize(
    "microsecond",
    [
        1,
        100,
        1000,
        500000,
        999999,
    ],
)
def test_timestamp_rejects_microseconds(
    microsecond,
):

    timestamp = VALID_TIMESTAMP.replace(
        microsecond=microsecond
    )

    with pytest.raises(
        ValueError,
        match="second-level precision",
    ):

        validate_submission_timestamp(timestamp)


# --------------------------------------------------
# 5. Immutable submission context
# --------------------------------------------------

def test_submission_context_construction():

    context = SubmissionContext(
        submission_id=VALID_SUBMISSION_ID,
        received_at=VALID_TIMESTAMP,
    )

    assert context.submission_id == (
        VALID_SUBMISSION_ID
    )

    assert context.received_at is VALID_TIMESTAMP


def test_context_rejects_invalid_submission_id():

    with pytest.raises(ValueError):

        SubmissionContext(
            submission_id="invalid",
            received_at=VALID_TIMESTAMP,
        )


def test_context_rejects_invalid_id_type():

    with pytest.raises(TypeError):

        SubmissionContext(
            submission_id=None,
            received_at=VALID_TIMESTAMP,
        )


def test_context_rejects_invalid_timestamp_type():

    with pytest.raises(TypeError):

        SubmissionContext(
            submission_id=VALID_SUBMISSION_ID,
            received_at="2026-11-30T08:30:00Z",
        )


def test_context_rejects_naive_timestamp():

    with pytest.raises(ValueError):

        SubmissionContext(
            submission_id=VALID_SUBMISSION_ID,
            received_at=VALID_TIMESTAMP.replace(
                tzinfo=None
            ),
        )


def test_context_rejects_non_utc_timestamp():

    with pytest.raises(ValueError):

        SubmissionContext(
            submission_id=VALID_SUBMISSION_ID,
            received_at=VALID_TIMESTAMP.astimezone(
                timezone(timedelta(hours=5))
            ),
        )


def test_context_rejects_timestamp_microseconds():

    with pytest.raises(ValueError):

        SubmissionContext(
            submission_id=VALID_SUBMISSION_ID,
            received_at=VALID_TIMESTAMP.replace(
                microsecond=1
            ),
        )


def test_context_submission_id_is_immutable():

    context = SubmissionContext(
        submission_id=VALID_SUBMISSION_ID,
        received_at=VALID_TIMESTAMP,
    )

    with pytest.raises(FrozenInstanceError):

        context.submission_id = SECOND_SUBMISSION_ID

    assert context.submission_id == (
        VALID_SUBMISSION_ID
    )


def test_context_timestamp_is_immutable():

    context = SubmissionContext(
        submission_id=VALID_SUBMISSION_ID,
        received_at=VALID_TIMESTAMP,
    )

    with pytest.raises(FrozenInstanceError):

        context.received_at = (
            VALID_TIMESTAMP + timedelta(seconds=1)
        )

    assert context.received_at is VALID_TIMESTAMP


# --------------------------------------------------
# 6. Authoritative clock configuration
# --------------------------------------------------

def test_configure_authoritative_clock():

    clock = Mock(return_value=VALID_TIMESTAMP)

    configure_lifecycle_clock(clock)

    assert lifecycle_now_datetime() == (
        VALID_TIMESTAMP
    )

    clock.assert_called_once_with()


@pytest.mark.parametrize(
    "invalid_clock",
    [
        None,
        True,
        123,
        "clock",
        [],
        {},
    ],
)
def test_configure_rejects_non_callable_clock(
    invalid_clock,
):

    with pytest.raises(
        TypeError,
        match="Clock must be callable",
    ):

        configure_lifecycle_clock(invalid_clock)


def test_invalid_configuration_preserves_clock():

    clock = Mock(return_value=VALID_TIMESTAMP)

    configure_lifecycle_clock(clock)

    with pytest.raises(TypeError):

        configure_lifecycle_clock(None)

    assert lifecycle_now_datetime() == (
        VALID_TIMESTAMP
    )

    clock.assert_called_once_with()


def test_authoritative_clock_can_be_reconfigured():

    first_clock = Mock(
        return_value=VALID_TIMESTAMP
    )

    later_timestamp = (
        VALID_TIMESTAMP + timedelta(seconds=10)
    )

    second_clock = Mock(
        return_value=later_timestamp
    )

    configure_lifecycle_clock(first_clock)

    assert lifecycle_now_datetime() == (
        VALID_TIMESTAMP
    )

    configure_lifecycle_clock(second_clock)

    assert lifecycle_now_datetime() == (
        later_timestamp
    )

    first_clock.assert_called_once_with()

    second_clock.assert_called_once_with()


# --------------------------------------------------
# 7. Authoritative clock normalisation
# --------------------------------------------------

@pytest.mark.parametrize(
    "offset",
    [
        timedelta(0),
        timedelta(hours=5, minutes=30),
        timedelta(hours=-8),
        timedelta(hours=14),
        timedelta(hours=-12),
    ],
)
def test_clock_normalises_to_utc(offset):

    local_timestamp = VALID_TIMESTAMP.astimezone(
        timezone(offset)
    )

    clock = Mock(return_value=local_timestamp)

    configure_lifecycle_clock(clock)

    result = lifecycle_now_datetime()

    assert result == VALID_TIMESTAMP

    assert result.tzinfo is timezone.utc

    clock.assert_called_once_with()


@pytest.mark.parametrize(
    "microsecond",
    [
        0,
        1,
        1000,
        500000,
        999999,
    ],
)
def test_clock_truncates_microseconds(
    microsecond,
):

    clock = Mock(
        return_value=VALID_TIMESTAMP.replace(
            microsecond=microsecond
        )
    )

    configure_lifecycle_clock(clock)

    result = lifecycle_now_datetime()

    assert result == VALID_TIMESTAMP

    assert result.microsecond == 0

    clock.assert_called_once_with()


@pytest.mark.parametrize(
    "local_timestamp, expected_timestamp",
    [
        (
            datetime(
                2026, 12, 1, 0, 15,
                tzinfo=timezone(
                    timedelta(hours=5, minutes=30)
                ),
            ),
            datetime(
                2026, 11, 30, 18, 45,
                tzinfo=timezone.utc,
            ),
        ),
        (
            datetime(
                2026, 11, 30, 23, 45,
                tzinfo=timezone(
                    timedelta(hours=-8)
                ),
            ),
            datetime(
                2026, 12, 1, 7, 45,
                tzinfo=timezone.utc,
            ),
        ),
        (
            datetime(
                2027, 1, 1, 0, 15,
                tzinfo=timezone(
                    timedelta(hours=1)
                ),
            ),
            datetime(
                2026, 12, 31, 23, 15,
                tzinfo=timezone.utc,
            ),
        ),
    ],
)
def test_clock_handles_date_boundaries(
    local_timestamp,
    expected_timestamp,
):

    configure_lifecycle_clock(
        lambda: local_timestamp
    )

    assert lifecycle_now_datetime() == (
        expected_timestamp
    )


# --------------------------------------------------
# 8. Clock failure handling
# --------------------------------------------------

def test_unconfigured_datetime_clock_fails():

    with pytest.raises(
        RuntimeError,
        match="has not been configured",
    ):

        lifecycle_now_datetime()


def test_unconfigured_string_clock_fails():

    with pytest.raises(
        RuntimeError,
        match="has not been configured",
    ):

        lifecycle_now()


@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        True,
        False,
        123,
        1.5,
        "2026-11-30T08:30:00Z",
        [],
        {},
    ],
)
def test_clock_rejects_invalid_return_types(
    invalid_value,
):

    clock = Mock(return_value=invalid_value)

    configure_lifecycle_clock(clock)

    with pytest.raises(
        ValueError,
        match="aware datetime",
    ):

        lifecycle_now_datetime()

    clock.assert_called_once_with()


def test_clock_rejects_naive_datetime():

    clock = Mock(
        return_value=VALID_TIMESTAMP.replace(
            tzinfo=None
        )
    )

    configure_lifecycle_clock(clock)

    with pytest.raises(
        ValueError,
        match="aware datetime",
    ):

        lifecycle_now_datetime()

    clock.assert_called_once_with()


@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("Clock unavailable"),
        ValueError("Clock failure"),
        OSError("Clock dependency failure"),
    ],
)
def test_clock_preserves_provider_exception(error):

    clock = Mock(side_effect=error)

    configure_lifecycle_clock(clock)

    with pytest.raises(type(error)) as captured:

        lifecycle_now_datetime()

    assert captured.value is error

    clock.assert_called_once_with()


# --------------------------------------------------
# 9. Submission timestamp capture
# --------------------------------------------------

def test_capture_submission_timestamp():

    clock = Mock(return_value=VALID_TIMESTAMP)

    configure_lifecycle_clock(clock)

    result = capture_submission_timestamp()

    assert result == VALID_TIMESTAMP

    assert result.tzinfo is timezone.utc

    clock.assert_called_once_with()


def test_capture_submission_timestamp_normalises():

    clock = Mock(
        return_value=VALID_TIMESTAMP.astimezone(
            timezone(
                timedelta(hours=5, minutes=30)
            )
        ).replace(
            microsecond=987654
        )
    )

    configure_lifecycle_clock(clock)

    result = capture_submission_timestamp()

    assert result == VALID_TIMESTAMP

    assert result.microsecond == 0

    clock.assert_called_once_with()


def test_capture_timestamp_without_clock_fails():

    with pytest.raises(RuntimeError):

        capture_submission_timestamp()


def test_capture_revalidates_clock_adapter_result(
    monkeypatch,
):

    monkeypatch.setattr(
        submission_service,
        "lifecycle_now_datetime",
        lambda: VALID_TIMESTAMP.replace(
            microsecond=1
        ),
    )

    with pytest.raises(ValueError):

        capture_submission_timestamp()


# --------------------------------------------------
# 10. Submission context factory
# --------------------------------------------------

def test_create_submission_context():

    configure_lifecycle_clock(
        lambda: VALID_TIMESTAMP
    )

    context = create_submission_context()

    assert isinstance(
        context,
        SubmissionContext,
    )

    assert validate_submission_id(
        context.submission_id
    ) == context.submission_id

    assert context.received_at == VALID_TIMESTAMP


def test_factory_reads_clock_exactly_once():

    clock = Mock(return_value=VALID_TIMESTAMP)

    configure_lifecycle_clock(clock)

    create_submission_context()

    clock.assert_called_once_with()


def test_factory_generates_id_exactly_once(
    monkeypatch,
):

    configure_lifecycle_clock(
        lambda: VALID_TIMESTAMP
    )

    generator = Mock(
        return_value=VALID_SUBMISSION_ID
    )

    monkeypatch.setattr(
        submission_service,
        "generate_submission_id",
        generator,
    )

    context = create_submission_context()

    assert context.submission_id == (
        VALID_SUBMISSION_ID
    )

    generator.assert_called_once_with()


def test_factory_creates_distinct_submission_ids():

    configure_lifecycle_clock(
        lambda: VALID_TIMESTAMP
    )

    first = create_submission_context()

    second = create_submission_context()

    assert first.submission_id != (
        second.submission_id
    )

    assert first.received_at == second.received_at


def test_factory_captures_new_submission_time():

    later_timestamp = (
        VALID_TIMESTAMP + timedelta(seconds=10)
    )

    clock = Mock(
        side_effect=[
            VALID_TIMESTAMP,
            later_timestamp,
        ]
    )

    configure_lifecycle_clock(clock)

    first = create_submission_context()

    second = create_submission_context()

    assert first.received_at == VALID_TIMESTAMP

    assert second.received_at == later_timestamp

    assert first.submission_id != (
        second.submission_id
    )

    assert clock.call_count == 2


def test_factory_captures_time_before_id(
    monkeypatch,
):

    events = []

    def clock():

        events.append("clock")

        return VALID_TIMESTAMP

    def generator():

        events.append("identifier")

        return VALID_SUBMISSION_ID

    configure_lifecycle_clock(clock)

    monkeypatch.setattr(
        submission_service,
        "generate_submission_id",
        generator,
    )

    create_submission_context()

    assert events == [
        "clock",
        "identifier",
    ]


def test_factory_rejects_invalid_generated_id(
    monkeypatch,
):

    configure_lifecycle_clock(
        lambda: VALID_TIMESTAMP
    )

    monkeypatch.setattr(
        submission_service,
        "generate_submission_id",
        lambda: "invalid",
    )

    with pytest.raises(ValueError):

        create_submission_context()


# --------------------------------------------------
# 11. Factory failure handling
# --------------------------------------------------

def test_factory_without_clock_does_not_generate_id(
    monkeypatch,
):

    generator = Mock(
        return_value=VALID_SUBMISSION_ID
    )

    monkeypatch.setattr(
        submission_service,
        "generate_submission_id",
        generator,
    )

    with pytest.raises(RuntimeError):

        create_submission_context()

    generator.assert_not_called()


@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        "2026-11-30T08:30:00Z",
        VALID_TIMESTAMP.replace(tzinfo=None),
    ],
)
def test_invalid_clock_prevents_id_generation(
    monkeypatch,
    invalid_value,
):

    configure_lifecycle_clock(
        lambda: invalid_value
    )

    generator = Mock(
        return_value=VALID_SUBMISSION_ID
    )

    monkeypatch.setattr(
        submission_service,
        "generate_submission_id",
        generator,
    )

    with pytest.raises(ValueError):

        create_submission_context()

    generator.assert_not_called()


def test_clock_exception_prevents_id_generation(
    monkeypatch,
):

    error = RuntimeError("Clock unavailable")

    configure_lifecycle_clock(
        Mock(side_effect=error)
    )

    generator = Mock(
        return_value=VALID_SUBMISSION_ID
    )

    monkeypatch.setattr(
        submission_service,
        "generate_submission_id",
        generator,
    )

    with pytest.raises(RuntimeError) as captured:

        create_submission_context()

    assert captured.value is error

    generator.assert_not_called()


def test_factory_preserves_id_generation_exception(
    monkeypatch,
):

    clock = Mock(return_value=VALID_TIMESTAMP)

    configure_lifecycle_clock(clock)

    error = OSError("UUID generation failed")

    monkeypatch.setattr(
        submission_service,
        "generate_submission_id",
        Mock(side_effect=error),
    )

    with pytest.raises(OSError) as captured:

        create_submission_context()

    assert captured.value is error

    clock.assert_called_once_with()


# --------------------------------------------------
# 12. Submission context preservation
# --------------------------------------------------

def test_context_preserved_across_simulated_retries(
    monkeypatch,
):

    clock = Mock(return_value=VALID_TIMESTAMP)

    generator = Mock(
        return_value=VALID_SUBMISSION_ID
    )

    configure_lifecycle_clock(clock)

    monkeypatch.setattr(
        submission_service,
        "generate_submission_id",
        generator,
    )

    context = create_submission_context()

    observed_contexts = []

    def simulated_acceptance(submission_context):

        observed_contexts.append(
            submission_context
        )

        return (
            submission_context.submission_id,
            submission_context.received_at,
        )

    for _ in range(5):

        submission_id, received_at = (
            simulated_acceptance(context)
        )

        assert submission_id == (
            VALID_SUBMISSION_ID
        )

        assert received_at == VALID_TIMESTAMP

    assert all(
        observed is context
        for observed in observed_contexts
    )

    clock.assert_called_once_with()

    generator.assert_called_once_with()


def test_existing_context_unaffected_by_clock_change():

    configure_lifecycle_clock(
        lambda: VALID_TIMESTAMP
    )

    context = create_submission_context()

    original_id = context.submission_id

    later_timestamp = (
        VALID_TIMESTAMP + timedelta(minutes=5)
    )

    configure_lifecycle_clock(
        lambda: later_timestamp
    )

    new_context = create_submission_context()

    assert context.submission_id == original_id

    assert context.received_at == VALID_TIMESTAMP

    assert new_context.received_at == (
        later_timestamp
    )

    assert new_context.submission_id != original_id


# --------------------------------------------------
# 13. Existing lifecycle clock compatibility
# --------------------------------------------------

def test_lifecycle_now_preserves_string_format():

    configure_lifecycle_clock(
        lambda: VALID_TIMESTAMP
    )

    assert lifecycle_now() == (
        "2026-11-30T08:30:00Z"
    )


def test_lifecycle_now_returns_string():

    configure_lifecycle_clock(
        lambda: VALID_TIMESTAMP
    )

    assert isinstance(lifecycle_now(), str)


def test_lifecycle_now_reads_clock_once():

    clock = Mock(return_value=VALID_TIMESTAMP)

    configure_lifecycle_clock(clock)

    lifecycle_now()

    clock.assert_called_once_with()


def test_lifecycle_now_normalises_timezone():

    configure_lifecycle_clock(
        lambda: VALID_TIMESTAMP.astimezone(
            timezone(
                timedelta(hours=5, minutes=30)
            )
        )
    )

    assert lifecycle_now() == (
        "2026-11-30T08:30:00Z"
    )


def test_lifecycle_now_removes_microseconds():

    configure_lifecycle_clock(
        lambda: VALID_TIMESTAMP.replace(
            microsecond=999999
        )
    )

    assert lifecycle_now() == (
        "2026-11-30T08:30:00Z"
    )


def test_clock_interfaces_share_configuration():

    clock = Mock(return_value=VALID_TIMESTAMP)

    configure_lifecycle_clock(clock)

    assert lifecycle_now_datetime() == (
        VALID_TIMESTAMP
    )

    assert lifecycle_now() == (
        "2026-11-30T08:30:00Z"
    )

    assert clock.call_count == 2


def test_lifecycle_now_rejects_invalid_clock_value():

    configure_lifecycle_clock(
        lambda: None
    )

    with pytest.raises(
        ValueError,
        match="aware datetime",
    ):

        lifecycle_now()
