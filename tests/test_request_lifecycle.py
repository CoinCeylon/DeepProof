
"""
DeepProof - Request Lifecycle Tests

Owner: Person 2
Reference: Integration Specification v5.4

Uses controlled clock and accepted-decision fixtures.
No other team member's implementation is imported.
"""

import sqlite3

from datetime import datetime, timezone, timedelta
from uuid import uuid4

import pytest

from request_management.app.models.request import CanonicalRequest

from request_management.app.services.request_locking_service import (
    lock_request,
)

from request_management.app.services.challenge_service import (
    build_challenge,
)

from request_management.app.services.lifecycle_clock import (
    configure_lifecycle_clock,
    lifecycle_now,
)

from request_management.app.repositories.request_repository import (
    initialize_request_tables,
    insert_request,
    get_request,
    update_request_status,
)

from request_management.app.repositories.challenge_repository import (
    initialize_challenge_tables,
    insert_challenge,
    get_challenge,
    consume_challenge,
    expire_challenge,
)

from request_management.app.services import request_lifecycle_service

from request_management.app.services.request_lifecycle_service import (
    configure_accepted_decision_lookup,
    has_accepted_direct_decision,
    calculate_normal_unlock_at,
    calculate_effective_unlock_at,
    calculate_corroboration_availability,
    validate_lifecycle_consistency,
    get_waiting_timing_status,
    request_early_corroboration,
    process_request_expiry,
    LifecycleConflictError,
    LifecycleIntegrityError,
    LifecycleDependencyError,
    LifecycleNotFoundError,
    LifecycleForbiddenError,
)


# --------------------------------------------------
# 1. Controlled fixtures
# --------------------------------------------------

@pytest.fixture
def clock(monkeypatch):

    start = datetime(
        2026, 11, 23, 12, 0, 0,
        tzinfo=timezone.utc,
    )

    state = {"now": start}

    # Restore clock module configuration after each test.
    from request_management.app.services import lifecycle_clock

    with monkeypatch.context() as patch:

        for name, value in vars(lifecycle_clock).copy().items():

            if name.startswith("_") and not name.startswith("__"):
                patch.setattr(lifecycle_clock, name, value)

        configure_lifecycle_clock(
            lambda: state["now"]
        )

        def set_seconds(seconds):

            state["now"] = start + timedelta(
                seconds=seconds
            )

        yield set_seconds


@pytest.fixture
def accepted_decisions(monkeypatch):

    accepted = set()

    monkeypatch.setattr(
        request_lifecycle_service,
        "_accepted_decision_lookup",
        lambda request_id, connection=None:
            request_id in accepted,
    )

    return accepted


@pytest.fixture
def connection():

    conn = sqlite3.connect(":memory:")

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")

    conn.execute("BEGIN IMMEDIATE")

    initialize_request_tables(conn)
    initialize_challenge_tables(conn)

    conn.commit()

    conn.execute("BEGIN IMMEDIATE")

    try:

        yield conn

    finally:

        conn.rollback()
        conn.close()


@pytest.fixture
def create_request(
    connection,
    clock,
    accepted_decisions,
):

    def create(deliver=True):

        canonical = CanonicalRequest(
            schemaVersion="1.1",
            requestId=f"req_{uuid4()}",
            circleId="circle_perera",
            requesterId="alex",
            expectedSenderId="mum",
            channel="email",
            requestType="money",
            amountMinor=485000,
            currency="USD",
            recipientName="Northbridge Supplies",
            destinationAccount="example-account",
            description="Please confirm this request.",
            policyVersion=1,
            createdAt=lifecycle_now(),
        )

        locked = lock_request(canonical)

        challenge = build_challenge(locked)

        insert_request(
            locked,
            connection=connection,
        )

        insert_challenge(
            challenge,
            connection=connection,
        )

        if deliver:

            assert update_request_status(
                request_id=locked.requestId,
                status="delivered",
                connection=connection,
            ) is True

        return locked, challenge

    return create


@pytest.fixture
def records(create_request):

    return create_request()


@pytest.fixture
def waiting(connection, records):

    request, _ = records

    def retrieve():

        return get_waiting_timing_status(
            request_id=request.requestId,
            connection=connection,
        )

    return retrieve


@pytest.fixture
def early(connection, records):

    request, _ = records

    def invoke(user="alex", allowed=True):

        return request_early_corroboration(
            request_id=request.requestId,
            authenticated_requester_id=user,
            early_corroboration_allowed=allowed,
            connection=connection,
        )

    return invoke


@pytest.fixture
def expire(connection, records):

    request, _ = records

    def invoke():

        return process_request_expiry(
            request_id=request.requestId,
            connection=connection,
        )

    return invoke


# --------------------------------------------------
# 2. Clock and timing calculations
# --------------------------------------------------

@pytest.mark.parametrize(
    "seconds,expected",
    [
        (0, "2026-11-23T12:00:00Z"),
        (1, "2026-11-23T12:00:01Z"),
        (299, "2026-11-23T12:04:59Z"),
        (300, "2026-11-23T12:05:00Z"),
        (599, "2026-11-23T12:09:59Z"),
        (600, "2026-11-23T12:10:00Z"),
        (601, "2026-11-23T12:10:01Z"),
    ],
)
def test_authoritative_clock(
    clock,
    seconds,
    expected,
):

    clock(seconds)

    assert lifecycle_now() == expected


@pytest.mark.parametrize(
    "created_at,expected",
    [
        (
            "2026-11-23T12:00:00Z",
            "2026-11-23T12:05:00Z",
        ),
        (
            "2026-11-23T12:58:00Z",
            "2026-11-23T13:03:00Z",
        ),
        (
            "2026-11-23T23:58:00Z",
            "2026-11-24T00:03:00Z",
        ),
        (
            "2026-11-30T23:58:00Z",
            "2026-12-01T00:03:00Z",
        ),
        (
            "2026-12-31T23:58:00Z",
            "2027-01-01T00:03:00Z",
        ),
        (
            "2028-02-28T23:58:00Z",
            "2028-02-29T00:03:00Z",
        ),
    ],
)
def test_normal_unlock_calendar_boundaries(
    created_at,
    expected,
):

    assert calculate_normal_unlock_at(
        created_at
    ) == expected


@pytest.mark.parametrize(
    "invalid_timestamp",
    [
        "",
        "invalid",
        "2026-02-30T12:00:00Z",
        "2026-11-23T25:00:00Z",
    ],
)
def test_invalid_unlock_timestamp(
    invalid_timestamp,
):

    with pytest.raises(ValueError):

        calculate_normal_unlock_at(
            invalid_timestamp
        )


# --------------------------------------------------
# 3. Request lifecycle mutations
# --------------------------------------------------

def test_created_request_status(
    connection,
    create_request,
):

    request, _ = create_request(
        deliver=False
    )

    stored = get_request(
        request.requestId,
        connection=connection,
    )

    assert stored["status"] == "created"


def test_delivered_request_status(
    connection,
    records,
):

    request, _ = records

    assert get_request(
        request.requestId,
        connection=connection,
    )["status"] == "delivered"


@pytest.mark.parametrize(
    "status",
    [
        "confirmed",
        "rejected",
        "expired",
        "cancelled",
    ],
)
def test_invalid_created_transition(
    connection,
    create_request,
    status,
):

    request, _ = create_request(
        deliver=False
    )

    assert update_request_status(
        request_id=request.requestId,
        status=status,
        connection=connection,
    ) is False


@pytest.mark.parametrize(
    "status",
    ["created", "delivered", "cancelled"],
)
def test_invalid_delivered_transition(
    connection,
    records,
    status,
):

    request, _ = records

    assert update_request_status(
        request_id=request.requestId,
        status=status,
        connection=connection,
    ) is False


@pytest.mark.parametrize(
    "status",
    ["confirmed", "rejected"],
)
def test_direct_terminal_transition(
    connection,
    records,
    accepted_decisions,
    status,
):

    request, challenge = records

    assert consume_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    )

    assert update_request_status(
        request_id=request.requestId,
        status=status,
        connection=connection,
    )

    accepted_decisions.add(
        request.requestId
    )

    assert get_request(
        request.requestId,
        connection=connection,
    )["status"] == status


@pytest.mark.parametrize(
    "status",
    ["confirmed", "rejected"],
)
@pytest.mark.parametrize(
    "seconds",
    [600, 601, 900],
)
def test_direct_transition_at_or_after_deadline(
    connection,
    records,
    clock,
    status,
    seconds,
):

    request, _ = records

    clock(seconds)

    assert update_request_status(
        request_id=request.requestId,
        status=status,
        connection=connection,
    ) is False


def test_missing_request_transition(
    connection,
    clock,
):

    assert update_request_status(
        request_id="req_missing",
        status="delivered",
        connection=connection,
    ) is False


# --------------------------------------------------
# 4. Challenge consumption and expiry
# --------------------------------------------------

@pytest.mark.parametrize(
    "seconds",
    [0, 1, 299, 300, 599],
)
def test_consumption_before_deadline(
    connection,
    records,
    clock,
    seconds,
):

    _, challenge = records

    clock(seconds)

    assert consume_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    ) is True

    stored = get_challenge(
        challenge.challengeId,
        connection=connection,
    )

    assert stored["state"] == "used"


@pytest.mark.parametrize(
    "seconds",
    [600, 601, 900],
)
def test_consumption_at_or_after_deadline(
    connection,
    records,
    clock,
    seconds,
):

    _, challenge = records

    clock(seconds)

    assert consume_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    ) is False


@pytest.mark.parametrize(
    "seconds",
    [0, 299, 300, 599],
)
def test_premature_challenge_expiry(
    connection,
    records,
    clock,
    seconds,
):

    _, challenge = records

    clock(seconds)

    assert expire_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    ) is False


@pytest.mark.parametrize(
    "seconds",
    [600, 601, 900],
)
def test_challenge_expiry_at_deadline(
    connection,
    records,
    clock,
    seconds,
):

    _, challenge = records

    clock(seconds)

    assert expire_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    ) is True


def test_duplicate_consumption(
    connection,
    records,
):

    _, challenge = records

    assert consume_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    )

    assert consume_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    ) is False


def test_expired_challenge_cannot_be_consumed(
    connection,
    records,
    clock,
):

    _, challenge = records

    clock(600)

    assert expire_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    )

    assert consume_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    ) is False


def test_used_challenge_cannot_expire(
    connection,
    records,
    clock,
):

    _, challenge = records

    assert consume_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    )

    clock(600)

    assert expire_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    ) is False


@pytest.mark.parametrize(
    "operation",
    [consume_challenge, expire_challenge],
)
def test_missing_challenge_mutation(
    connection,
    clock,
    operation,
):

    assert operation(
        challenge_id="ch_missing",
        connection=connection,
    ) is False


# --------------------------------------------------
# 5. Lifecycle consistency
# --------------------------------------------------

@pytest.mark.parametrize(
    "status,state,accepted",
    [
        ("created", "issued", False),
        ("delivered", "issued", False),
        ("confirmed", "used", True),
        ("rejected", "used", True),
        ("expired", "expired", False),
    ],
)
def test_valid_lifecycle_pairs(
    status,
    state,
    accepted,
):

    validate_lifecycle_consistency(
        {"status": status},
        {"state": state},
        accepted,
    )


@pytest.mark.parametrize(
    "status,state,accepted",
    [
        ("created", "used", False),
        ("created", "expired", False),
        ("delivered", "used", False),
        ("delivered", "expired", False),
        ("confirmed", "issued", True),
        ("confirmed", "expired", True),
        ("rejected", "issued", True),
        ("rejected", "expired", True),
        ("expired", "issued", False),
        ("expired", "used", False),
        ("confirmed", "used", False),
        ("rejected", "used", False),
        ("delivered", "issued", True),
        ("created", "issued", True),
        ("expired", "expired", True),
        ("cancelled", "issued", False),
    ],
)
def test_invalid_lifecycle_pairs(
    status,
    state,
    accepted,
):

    with pytest.raises(
        LifecycleIntegrityError
    ):

        validate_lifecycle_consistency(
            {"status": status},
            {"state": state},
            accepted,
        )


# --------------------------------------------------
# 6. Waiting status
# --------------------------------------------------

@pytest.mark.parametrize(
    "seconds,available",
    [
        (0, False),
        (1, False),
        (120, False),
        (299, False),
        (300, True),
        (301, True),
        (599, True),
        (600, False),
        (601, False),
        (900, False),
    ],
)
def test_normal_corroboration_availability(
    waiting,
    clock,
    seconds,
    available,
):

    clock(seconds)

    assert waiting()[
        "corroborationAvailable"
    ] is available


def test_waiting_status_exact_fields(waiting):

    assert set(waiting()) == {
        "requestId",
        "requestStatus",
        "challengeState",
        "serverTime",
        "expiresAt",
        "corroborationAvailableAt",
        "corroborationAvailable",
        "earlyCorroborationRequestedAt",
        "policyVersion",
    }


def test_waiting_status_preserves_deadline(
    waiting,
    records,
    clock,
):

    _, challenge = records

    clock(400)

    assert waiting()["expiresAt"] == (
        challenge.expiresAt
    )


def test_waiting_status_is_read_only(
    connection,
    records,
    waiting,
    clock,
):

    request, challenge = records

    before_request = get_request(
        request.requestId,
        connection=connection,
    )

    before_challenge = get_challenge(
        challenge.challengeId,
        connection=connection,
    )

    clock(600)

    waiting()

    assert get_request(
        request.requestId,
        connection=connection,
    ) == before_request

    assert get_challenge(
        challenge.challengeId,
        connection=connection,
    ) == before_challenge


# --------------------------------------------------
# 7. Early corroboration
# --------------------------------------------------

@pytest.mark.parametrize(
    "seconds",
    [0, 1, 60, 120, 299],
)
def test_valid_early_corroboration(
    early,
    waiting,
    clock,
    seconds,
):

    clock(seconds)

    result = early()

    assert result[
        "earlyCorroborationRequestedAt"
    ] == lifecycle_now()

    assert result[
        "corroborationAvailableAt"
    ] == lifecycle_now()

    assert result[
        "corroborationAvailable"
    ] is True

    assert waiting()[
        "corroborationAvailable"
    ] is True


@pytest.mark.parametrize(
    "user",
    [
        "mum",
        "dilini",
        "kamal",
        "unknown",
        "",
        " ",
        None,
        123,
    ],
)
def test_unauthorised_early_corroboration(
    early,
    user,
):

    with pytest.raises(
        LifecycleForbiddenError
    ):

        early(user=user)


def test_policy_disallows_early_corroboration(
    early,
):

    with pytest.raises(
        LifecycleForbiddenError
    ):

        early(allowed=False)


@pytest.mark.parametrize(
    "allowed",
    [None, 1, 0, "true", [], {}],
)
def test_invalid_policy_permission(
    early,
    allowed,
):

    with pytest.raises(
        LifecycleDependencyError
    ):

        early(allowed=allowed)


@pytest.mark.parametrize(
    "seconds",
    [300, 301, 599, 600, 601, 900],
)
def test_late_first_early_request(
    early,
    clock,
    seconds,
):

    clock(seconds)

    with pytest.raises(
        LifecycleConflictError
    ):

        early()


@pytest.mark.parametrize(
    "repeat_at",
    [120, 121, 180, 300, 599],
)
def test_repeated_early_timestamp_preserved(
    early,
    clock,
    repeat_at,
):

    clock(120)

    first = early()

    clock(repeat_at)

    repeated = early()

    assert repeated == first


def test_repeated_early_request_after_expiry(
    early,
    clock,
):

    clock(120)

    early()

    clock(600)

    with pytest.raises(
        LifecycleConflictError
    ):

        early()


def test_early_request_before_issuance(
    early,
    clock,
):

    clock(-1)

    with pytest.raises(
        LifecycleConflictError
    ):

        early()


def test_early_timestamp_not_rewritten_after_clock_reset(
    early,
    clock,
):

    clock(120)

    early()

    clock(60)

    with pytest.raises(
        LifecycleConflictError
    ):

        early()


def test_early_request_exact_response_fields(
    early,
):

    assert set(early()) == {
        "requestId",
        "earlyCorroborationRequestedAt",
        "corroborationAvailable",
        "corroborationAvailableAt",
        "expiresAt",
    }


def test_early_request_preserves_immutable_values(
    connection,
    records,
    early,
    clock,
):

    request, challenge = records

    clock(120)

    early()

    stored = get_request(
        request.requestId,
        connection=connection,
    )

    for field, value in request.model_dump().items():

        assert stored[field] == value

    assert get_challenge(
        challenge.challengeId,
        connection=connection,
    ) == challenge.model_dump()


@pytest.mark.parametrize(
    "timestamp",
    [
        "2026-11-23T11:59:59Z",
        "2026-11-23T12:05:00Z",
        "2026-11-23T12:09:00Z",
        "2026-11-23T12:10:00Z",
    ],
)
def test_invalid_persisted_early_timestamp(
    connection,
    records,
    timestamp,
):

    request, challenge = records

    stored = get_request(
        request.requestId,
        connection=connection,
    )

    stored[
        "earlyCorroborationRequestedAt"
    ] = timestamp

    with pytest.raises(
        LifecycleIntegrityError
    ):

        calculate_effective_unlock_at(
            stored,
            challenge.model_dump(),
        )


# --------------------------------------------------
# 8. Expiry processing
# --------------------------------------------------

@pytest.mark.parametrize(
    "seconds",
    [0, 120, 299, 300, 599],
)
def test_premature_expiry_processing(
    expire,
    clock,
    seconds,
):

    clock(seconds)

    assert expire() is False


@pytest.mark.parametrize(
    "seconds",
    [600, 601, 900],
)
def test_successful_expiry_processing(
    expire,
    waiting,
    clock,
    seconds,
):

    clock(seconds)

    assert expire() is True

    status = waiting()

    assert status["requestStatus"] == "expired"

    assert status["challengeState"] == "expired"

    assert status[
        "corroborationAvailable"
    ] is False


def test_repeated_expiry_is_noop(
    expire,
    clock,
):

    clock(600)

    assert expire() is True

    assert expire() is False


def test_early_corroboration_does_not_extend_expiry(
    early,
    expire,
    waiting,
    clock,
):

    clock(120)

    early()

    clock(600)

    assert expire() is True

    assert waiting()["expiresAt"] == (
        "2026-11-23T12:10:00Z"
    )


def test_expiry_preserves_immutable_values(
    connection,
    records,
    expire,
    clock,
):

    request, challenge = records

    clock(600)

    expire()

    stored_request = get_request(
        request.requestId,
        connection=connection,
    )

    stored_challenge = get_challenge(
        challenge.challengeId,
        connection=connection,
    )

    for field, value in request.model_dump().items():

        assert stored_request[field] == value

    for field, value in challenge.model_dump().items():

        if field != "state":

            assert stored_challenge[field] == value


# --------------------------------------------------
# 9. Accepted direct decisions
# --------------------------------------------------

@pytest.mark.parametrize(
    "status",
    ["confirmed", "rejected"],
)
def test_direct_decision_blocks_corroboration(
    connection,
    records,
    accepted_decisions,
    waiting,
    early,
    expire,
    clock,
    status,
):

    request, challenge = records

    clock(120)

    assert consume_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    )

    assert update_request_status(
        request_id=request.requestId,
        status=status,
        connection=connection,
    )

    accepted_decisions.add(
        request.requestId
    )

    clock(300)

    assert waiting()[
        "corroborationAvailable"
    ] is False

    with pytest.raises(
        LifecycleConflictError
    ):

        early()

    clock(600)

    assert expire() is False

    assert waiting()["requestStatus"] == status

    assert waiting()["challengeState"] == "used"


@pytest.mark.parametrize(
    "status",
    ["confirmed", "rejected"],
)
@pytest.mark.parametrize(
    "target",
    [
        "created",
        "delivered",
        "confirmed",
        "rejected",
        "expired",
        "cancelled",
    ],
)
def test_terminal_request_cannot_transition(
    connection,
    records,
    status,
    target,
):

    request, challenge = records

    assert consume_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    )

    assert update_request_status(
        request_id=request.requestId,
        status=status,
        connection=connection,
    )

    assert update_request_status(
        request_id=request.requestId,
        status=target,
        connection=connection,
    ) is False


# --------------------------------------------------
# 10. Dependency failure handling
# --------------------------------------------------

def test_unconfigured_decision_dependency(
    connection,
    monkeypatch,
):

    monkeypatch.setattr(
        request_lifecycle_service,
        "_accepted_decision_lookup",
        None,
    )

    with pytest.raises(
        LifecycleDependencyError
    ):

        has_accepted_direct_decision(
            "req_missing",
            connection=connection,
        )


@pytest.mark.parametrize(
    "invalid_result",
    [None, 0, 1, "false", [], {}],
)
def test_invalid_decision_dependency_result(
    connection,
    monkeypatch,
    invalid_result,
):

    monkeypatch.setattr(
        request_lifecycle_service,
        "_accepted_decision_lookup",
        lambda request_id, connection=None:
            invalid_result,
    )

    with pytest.raises(
        LifecycleDependencyError
    ):

        has_accepted_direct_decision(
            "req_missing",
            connection=connection,
        )


def test_decision_database_failure_propagates(
    connection,
    monkeypatch,
):

    def unavailable(
        request_id,
        connection=None,
    ):

        raise sqlite3.OperationalError(
            "Dependency unavailable."
        )

    monkeypatch.setattr(
        request_lifecycle_service,
        "_accepted_decision_lookup",
        unavailable,
    )

    with pytest.raises(
        sqlite3.OperationalError
    ):

        has_accepted_direct_decision(
            "req_missing",
            connection=connection,
        )


@pytest.mark.parametrize(
    "invalid_lookup",
    [None, 123, "lookup", {}],
)
def test_invalid_dependency_configuration(
    invalid_lookup,
):

    with pytest.raises(TypeError):

        configure_accepted_decision_lookup(
            invalid_lookup
        )


# --------------------------------------------------
# 11. Missing records
# --------------------------------------------------

def test_missing_waiting_request(
    connection,
    clock,
    accepted_decisions,
):

    with pytest.raises(
        LifecycleNotFoundError
    ):

        get_waiting_timing_status(
            request_id="req_missing",
            connection=connection,
        )


def test_missing_expiry_request(
    connection,
    clock,
    accepted_decisions,
):

    with pytest.raises(
        LifecycleNotFoundError
    ):

        process_request_expiry(
            request_id="req_missing",
            connection=connection,
        )


def test_missing_associated_challenge(
    connection,
    records,
    monkeypatch,
):

    request, _ = records

    monkeypatch.setattr(
        request_lifecycle_service,
        "get_challenge_for_request",
        lambda request_id, connection=None:
            None,
    )

    with pytest.raises(
        LifecycleIntegrityError
    ):

        get_waiting_timing_status(
            request_id=request.requestId,
            connection=connection,
        )


# --------------------------------------------------
# 12. Transaction ownership and atomic rollback
# --------------------------------------------------

def test_early_corroboration_does_not_commit(
    connection,
    records,
    early,
    clock,
):

    request, _ = records

    connection.commit()

    connection.execute("BEGIN IMMEDIATE")

    clock(120)

    early()

    assert connection.in_transaction

    connection.rollback()

    assert get_request(
        request.requestId,
        connection=connection,
    )[
        "earlyCorroborationRequestedAt"
    ] is None


def test_expiry_does_not_commit(
    connection,
    records,
    expire,
    clock,
):

    request, challenge = records

    connection.commit()

    connection.execute("BEGIN IMMEDIATE")

    clock(600)

    assert expire() is True

    assert connection.in_transaction

    connection.rollback()

    assert get_request(
        request.requestId,
        connection=connection,
    )["status"] == "delivered"

    assert get_challenge(
        challenge.challengeId,
        connection=connection,
    )["state"] == "issued"


def test_failed_second_expiry_mutation_rollback(
    connection,
    records,
    expire,
    clock,
    monkeypatch,
):

    request, challenge = records

    connection.commit()

    connection.execute("BEGIN IMMEDIATE")

    clock(600)

    monkeypatch.setattr(
        request_lifecycle_service,
        "update_request_status",
        lambda **kwargs: False,
    )

    with pytest.raises(
        LifecycleConflictError
    ):

        expire()

    connection.rollback()

    assert get_request(
        request.requestId,
        connection=connection,
    )["status"] == "delivered"

    assert get_challenge(
        challenge.challengeId,
        connection=connection,
    )["state"] == "issued"


def test_expiry_refuses_failed_challenge_mutation(
    connection,
    records,
    expire,
    clock,
    monkeypatch,
):

    request, challenge = records

    clock(600)

    monkeypatch.setattr(
        request_lifecycle_service,
        "expire_challenge",
        lambda **kwargs: False,
    )

    with pytest.raises(
        LifecycleConflictError
    ):

        expire()

    assert get_request(
        request.requestId,
        connection=connection,
    )["status"] == "delivered"

    assert get_challenge(
        challenge.challengeId,
        connection=connection,
    )["state"] == "issued"


@pytest.mark.parametrize(
    "operation",
    ["waiting", "early", "expiry"],
)
def test_service_requires_transaction(
    connection,
    records,
    operation,
):

    request, _ = records

    connection.commit()

    assert not connection.in_transaction

    with pytest.raises(RuntimeError):

        if operation == "waiting":

            get_waiting_timing_status(
                request_id=request.requestId,
                connection=connection,
            )

        elif operation == "early":

            request_early_corroboration(
                request_id=request.requestId,
                authenticated_requester_id="alex",
                early_corroboration_allowed=True,
                connection=connection,
            )

        else:

            process_request_expiry(
                request_id=request.requestId,
                connection=connection,
            )


def test_supplied_connection_remains_open(
    connection,
    waiting,
):

    waiting()

    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1

# --------------------------------------------------
# 13. Cross-operation expiry boundary
# --------------------------------------------------

@pytest.mark.parametrize(
    "status",
    ["confirmed", "rejected"],
)
def test_direct_transition_crossing_expiry_boundary(
    connection,
    records,
    clock,
    status,
):

    request, challenge = records

    # Preserve the original delivered request
    # and issued challenge.
    connection.commit()

    connection.execute("BEGIN IMMEDIATE")

    # First mutation occurs before expiry.
    clock(599)

    assert consume_challenge(
        challenge_id=challenge.challengeId,
        connection=connection,
    ) is True

    assert get_challenge(
        challenge.challengeId,
        connection=connection,
    )["state"] == "used"

    # Deadline is reached before the second mutation.
    clock(600)

    assert update_request_status(
        request_id=request.requestId,
        status=status,
        connection=connection,
    ) is False

    # The repository must not commit or roll back
    # the caller-owned transaction.
    assert connection.in_transaction

    # The calling service must roll back
    # the incomplete paired transition.
    connection.rollback()

    assert get_request(
        request.requestId,
        connection=connection,
    )["status"] == "delivered"

    assert get_challenge(
        challenge.challengeId,
        connection=connection,
    )["state"] == "issued"

# --------------------------------------------------
# 14. Authoritative lifecycle binding and snapshot
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    ["requestId", "requestHash", "requesterId", "expectedSenderId", "issuedAt"],
)
@pytest.mark.parametrize("operation", ["waiting", "early", "expiry"])
def test_lifecycle_challenge_binding_mismatch(
    connection, records, waiting, early, expire, clock, monkeypatch,
    field, operation,
):
    request, challenge = records
    before_request = get_request(request.requestId, connection=connection)
    before_challenge = get_challenge(challenge.challengeId, connection=connection)
    invalid = dict(before_challenge)
    invalid[field] = "mismatched-value"
    monkeypatch.setattr(
        request_lifecycle_service, "get_challenge_for_request",
        lambda request_id, connection=None: invalid,
    )
    clock(600 if operation == "expiry" else 120)
    with pytest.raises(LifecycleIntegrityError, match="binding mismatch"):
        {"waiting": waiting, "early": early, "expiry": expire}[operation]()
    assert connection.in_transaction
    assert get_request(request.requestId, connection=connection) == before_request
    assert get_challenge(challenge.challengeId, connection=connection) == before_challenge


def test_accepted_decision_lookup_requires_transaction(
    connection, records, monkeypatch,
):
    request, _ = records
    connection.commit()
    def unexpected_lookup(*args, **kwargs):
        pytest.fail("Lookup must not run without an active transaction.")
    monkeypatch.setattr(
        request_lifecycle_service, "_accepted_decision_lookup", unexpected_lookup,
    )
    with pytest.raises(RuntimeError, match="active caller-managed transaction"):
        has_accepted_direct_decision(request.requestId, connection=connection)
    assert not connection.in_transaction
    assert connection.execute("SELECT 1").fetchone()[0] == 1

# --------------------------------------------------
# 15. Extended lifecycle consistency matrix
# --------------------------------------------------

@pytest.mark.parametrize(
    "request_status",
    [
        "created",
        "delivered",
        "confirmed",
        "rejected",
        "expired",
        "cancelled",
    ],
)
@pytest.mark.parametrize(
    "challenge_state",
    [
        "issued",
        "used",
        "expired",
        "cancelled",
    ],
)
@pytest.mark.parametrize(
    "accepted",
    [True, False],
)
def test_extended_lifecycle_consistency_matrix(
    request_status,
    challenge_state,
    accepted,
):

    valid_combinations = {
        ("created", "issued", False),
        ("delivered", "issued", False),
        ("confirmed", "used", True),
        ("rejected", "used", True),
        ("expired", "expired", False),
        ("cancelled", "cancelled", False),
    }

    request = {
        "status": request_status,
    }

    challenge = {
        "state": challenge_state,
    }

    combination = (
        request_status,
        challenge_state,
        accepted,
    )

    if combination in valid_combinations:

        assert validate_lifecycle_consistency(
            request,
            challenge,
            accepted,
        ) is None

    else:

        with pytest.raises(LifecycleIntegrityError):

            validate_lifecycle_consistency(
                request,
                challenge,
                accepted,
            )

# --------------------------------------------------
# 16. Strict accepted decision state validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "invalid_accepted",
    [
        None,
        0,
        1,
        "",
        "False",
        "True",
        [],
        {},
    ],
)
def test_lifecycle_consistency_invalid_decision_type(
    invalid_accepted,
):

    request = {
        "status": "delivered",
    }

    challenge = {
        "state": "issued",
    }

    with pytest.raises(
        LifecycleDependencyError,
        match="Accepted decision state must be boolean",
    ):

        validate_lifecycle_consistency(
            request,
            challenge,
            invalid_accepted,
        )