"""Integration tests for authoritative P2 repositories."""

import pytest

from app import database, clock

from app.integrated_database import (
    initialize_integrated_database,
)

from request_management.app.models.request import CanonicalRequest

from request_management.app.services.request_locking_service import (
    lock_request,
)

from request_management.app.services.challenge_service import (
    build_challenge,
)

from request_management.app.repositories.request_repository import (
    insert_request,
)

from request_management.app.repositories.challenge_repository import (
    insert_challenge,
)

from request_management.app.services.request_creation_dependencies import (
    CreationDependencyError,
)

from decisions.request_repository_adapter import (
    AuthoritativeRequestService,
)

from decisions.authoritative_outcome_adapter import (
    get_authoritative_outcome,
)


@pytest.fixture
def integrated_request(monkeypatch, tmp_path):

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "integrated.db",
    )

    clock.reset_time()

    initialize_integrated_database()

    service = AuthoritativeRequestService()

    canonical = CanonicalRequest.model_validate({
        "schemaVersion": "1.1",
        "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
        "circleId": "circle_perera",
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "channel": "email",
        "requestType": "money",
        "amountMinor": 485000,
        "currency": "USD",
        "recipientName": "Northbridge Supplies",
        "destinationAccount": "example-account",
        "description": "Please confirm invoice NB-208.",
        "policyVersion": 1,
        "createdAt": clock.now().strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
    })

    locked = lock_request(canonical)
    challenge = build_challenge(locked)

    request_id = canonical.requestId
    challenge_id = challenge.challengeId

    with database.transaction() as conn:

        insert_request(
            locked,
            connection=conn,
        )

        insert_challenge(
            challenge,
            connection=conn,
        )

        assert service.update_request_status(
            request_id=request_id,
            status="delivered",
            connection=conn,
        ) is True

    try:
        yield service, request_id, challenge_id

    finally:
        clock.reset_time()


def test_authoritative_request_retrieval(
    integrated_request,
):

    service, request_id, challenge_id = integrated_request

    with database.transaction() as conn:

        request = service.get_request(
            request_id,
            connection=conn,
        )

        assert request["requestId"] == request_id
        assert request["status"] == "delivered"
        assert request["expectedSenderId"] == "mum"

        assert conn.in_transaction


def test_authoritative_challenge_retrieval(
    integrated_request,
):

    service, request_id, challenge_id = integrated_request

    with database.transaction() as conn:

        challenge = service.get_challenge(
            challenge_id,
            connection=conn,
        )

        assert challenge["challengeId"] == challenge_id
        assert challenge["requestId"] == request_id
        assert challenge["state"] == "issued"

        assert conn.in_transaction


def test_authoritative_request_context(
    integrated_request,
):

    service, request_id, challenge_id = integrated_request

    with database.transaction() as conn:

        context = service.get_request_context(
            request_id,
            connection=conn,
        )

        request = service.get_request(
            request_id,
            connection=conn,
        )

        challenge = service.get_challenge(
            challenge_id,
            connection=conn,
        )

        assert context["requestId"] == request_id
        assert context["challengeId"] == challenge_id
        assert context["requestHash"] == request["requestHash"]

        assert (
            context["challengeCommitment"]
            == challenge["challengeCommitment"]
        )

        assert context["circleId"] == "circle_perera"
        assert context["policyVersion"] == 1

        assert conn.in_transaction


def test_challenge_consumption_rollback(
    integrated_request,
):

    service, request_id, challenge_id = integrated_request

    with pytest.raises(RuntimeError, match="Forced rollback"):

        with database.transaction() as conn:

            assert service.consume_challenge(
                challenge_id=challenge_id,
                connection=conn,
            ) is True

            challenge = service.get_challenge(
                challenge_id,
                connection=conn,
            )

            assert challenge["state"] == "used"

            raise RuntimeError("Forced rollback")

    challenge = service.get_challenge(challenge_id)

    assert challenge["state"] == "issued"


def test_provisional_outcome_is_read_only(
    integrated_request,
):

    service, request_id, challenge_id = integrated_request

    conn = database.get_connection()

    try:

        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        changes_before = conn.total_changes

        outcome = get_authoritative_outcome(
            request_id,
            connection=conn,
        )

        assert outcome.request_id == request_id
        assert outcome.outcome == "UNVERIFIED"
        assert outcome.reason_code == "AWAITING_RESPONSES"
        assert outcome.is_final is False

        assert conn.total_changes == changes_before
        assert conn.in_transaction

    finally:
        conn.rollback()
        conn.close()


def test_expired_unfinalised_request_fails_closed(
    integrated_request,
):

    service, request_id, challenge_id = integrated_request

    clock.advance_time(601)

    conn = database.get_connection()

    try:

        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        with pytest.raises(CreationDependencyError):

            get_authoritative_outcome(
                request_id,
                connection=conn,
            )

        assert conn.total_changes == 0
        assert conn.in_transaction

    finally:
        conn.rollback()
        conn.close()


def test_request_context_owned_read_snapshot(
    integrated_request,
    monkeypatch,
):

    service, request_id, challenge_id = integrated_request

    original_request = service.get_request
    original_challenge = service.get_challenge_for_request

    connections = []

    def checked_request(request_id, connection=None):

        assert connection is not None
        assert connection.in_transaction

        assert connection.execute(
            "PRAGMA query_only"
        ).fetchone()[0] == 1

        connections.append(connection)

        return original_request(
            request_id,
            connection=connection,
        )

    def checked_challenge(request_id, connection=None):

        assert connection.in_transaction
        assert connection is connections[0]

        connections.append(connection)

        return original_challenge(
            request_id,
            connection=connection,
        )

    monkeypatch.setattr(
        service,
        "get_request",
        checked_request,
    )

    monkeypatch.setattr(
        service,
        "get_challenge_for_request",
        checked_challenge,
    )

    context = service.get_request_context(request_id)

    assert context["requestId"] == request_id
    assert context["challengeId"] == challenge_id
    assert len(connections) == 2

    import sqlite3

    with pytest.raises(sqlite3.ProgrammingError):

        connections[0].execute("SELECT 1")


def test_request_context_inactive_connection_refused(
    integrated_request,
):

    service, request_id, challenge_id = integrated_request

    conn = database.get_connection()

    try:

        assert not conn.in_transaction

        with pytest.raises(
            ValueError,
            match="active caller transaction",
        ):

            service.get_request_context(
                request_id,
                connection=conn,
            )

        assert not conn.in_transaction

        assert conn.execute(
            "SELECT 1"
        ).fetchone()[0] == 1

    finally:

        conn.close()


def test_request_context_preserves_caller_snapshot(
    integrated_request,
):

    service, request_id, challenge_id = integrated_request

    conn = database.get_connection()

    try:

        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        changes_before = conn.total_changes

        context = service.get_request_context(
            request_id,
            connection=conn,
        )

        assert context["requestId"] == request_id
        assert context["challengeId"] == challenge_id

        assert conn.in_transaction
        assert conn.total_changes == changes_before

        assert conn.execute(
            "SELECT 1"
        ).fetchone()[0] == 1

    finally:

        conn.rollback()
        conn.close()


def test_request_context_missing_request(
    integrated_request,
):

    service, request_id, challenge_id = integrated_request

    missing_id = (
        "req_00000000-0000-4000-8000-000000000001"
    )

    assert service.get_request_context(
        missing_id
    ) is None
