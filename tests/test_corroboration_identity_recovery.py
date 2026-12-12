"""Read-only submission identity recovery tests."""

import sqlite3
from datetime import datetime, timezone

import pytest

from app.corroboration_idempotency import (
    IdempotencyConflict,
    IdempotencyUnavailable,
    SubmissionIdentity,
    initialize_idempotency_table,
    lookup_submission_identity,
    resolve_submission_identity,
)


@pytest.fixture
def context():
    connection = sqlite3.connect(":memory:")

    connection.execute("BEGIN")
    initialize_idempotency_table(connection=connection)

    request_id = "req_550e8400-e29b-41d4-a716-446655440000"

    proof = {
        "proof": "synthetic-test-proof",
        "circle_id": "circle-test",
        "action": "CORROBORATE",
        "request_id": request_id,
        "request_hash": "a" * 64,
        "challenge_id": "challenge-test",
        "challenge_commitment": "b" * 64,
        "policy_version": 1,
        "response": "SUPPORTS_REQUEST",
    }

    arguments = {
        "connection": connection,
        "authenticated_user_id": "user-test",
        "authenticated_device_id": "device-test",
        "request_id": request_id,
        "idempotency_key": "recovery-test-key-0001",
        "response": "SUPPORTS_REQUEST",
        "proof": proof,
    }

    identity = SubmissionIdentity(
        submission_id="sub_550e8400-e29b-41d4-a716-446655440001",
        received_at=datetime(
            2026, 12, 9, 10, 0, 0,
            tzinfo=timezone.utc,
        ),
    )

    resolve_submission_identity(
        **arguments,
        candidate_identity=identity,
    )

    connection.commit()

    try:
        yield connection, arguments, identity
    finally:
        connection.rollback()
        connection.close()


def begin_readonly(connection):
    connection.execute("PRAGMA query_only = ON")
    connection.execute("BEGIN")


def snapshot(connection):
    return connection.execute("""
        SELECT *
        FROM corroboration_submission_identities
        ORDER BY submission_id
    """).fetchall()


def test_original_identity_recovered(context):
    connection, arguments, identity = context
    begin_readonly(connection)

    before = snapshot(connection)

    assert lookup_submission_identity(**arguments) == identity
    assert snapshot(connection) == before
    assert connection.in_transaction
    assert connection.execute(
        "PRAGMA query_only"
    ).fetchone()[0] == 1


def test_repeated_recovery_is_readonly(context):
    connection, arguments, identity = context
    begin_readonly(connection)

    before = snapshot(connection)
    changes = connection.total_changes

    for _ in range(5):
        assert lookup_submission_identity(**arguments) == identity

    assert snapshot(connection) == before
    assert connection.total_changes == changes


@pytest.mark.parametrize(
    "field,value",
    [
        ("authenticated_user_id", "different-user"),
        ("authenticated_device_id", "different-device"),
        ("idempotency_key", "different-test-key-0001"),
    ],
)
def test_scope_isolation(context, field, value):
    connection, arguments, _ = context
    begin_readonly(connection)

    before = snapshot(connection)
    arguments[field] = value

    assert lookup_submission_identity(**arguments) is None
    assert snapshot(connection) == before


def test_different_request_isolated(context):
    connection, arguments, _ = context
    begin_readonly(connection)

    arguments["request_id"] = "different-request"
    arguments["proof"]["request_id"] = "different-request"

    assert lookup_submission_identity(**arguments) is None
    assert len(snapshot(connection)) == 1


def test_changed_proof_conflicts(context):
    connection, arguments, _ = context
    begin_readonly(connection)

    before = snapshot(connection)
    arguments["proof"]["proof"] = "different-proof"

    with pytest.raises(IdempotencyConflict):
        lookup_submission_identity(**arguments)

    assert snapshot(connection) == before


def test_changed_response_conflicts(context):
    connection, arguments, _ = context
    begin_readonly(connection)

    arguments["response"] = "RAISES_CONCERN"
    arguments["proof"]["response"] = "RAISES_CONCERN"

    with pytest.raises(IdempotencyConflict):
        lookup_submission_identity(**arguments)


def test_missing_reservation_never_created(context):
    connection, arguments, _ = context
    begin_readonly(connection)

    arguments["idempotency_key"] = "unreserved-test-key-0001"
    before = snapshot(connection)

    assert lookup_submission_identity(**arguments) is None
    assert snapshot(connection) == before


def test_active_transaction_required(context):
    connection, arguments, _ = context
    connection.execute("PRAGMA query_only = ON")

    with pytest.raises(IdempotencyUnavailable):
        lookup_submission_identity(**arguments)


def test_writable_transaction_refused(context):
    connection, arguments, _ = context
    connection.execute("BEGIN")

    with pytest.raises(IdempotencyUnavailable):
        lookup_submission_identity(**arguments)


@pytest.mark.parametrize(
    "key",
    ["", "short", "invalid key with spaces", "x" * 129],
)
def test_invalid_key_refused(context, key):
    connection, arguments, _ = context
    begin_readonly(connection)

    arguments["idempotency_key"] = key

    with pytest.raises(ValueError):
        lookup_submission_identity(**arguments)


@pytest.mark.parametrize(
    "column,value",
    [
        ("submission_id", "invalid-submission"),
        ("received_at", "invalid-timestamp"),
        ("submission_digest", "z" * 64),
    ],
)
def test_corrupt_reservation_fails_closed(
    context, column, value
):
    connection, arguments, _ = context

    connection.execute(
        f"UPDATE corroboration_submission_identities "
        f"SET {column} = ?",
        (value,),
    )

    connection.commit()
    begin_readonly(connection)

    with pytest.raises(IdempotencyUnavailable):
        lookup_submission_identity(**arguments)


def test_missing_storage_fails_closed(context):
    connection, arguments, _ = context

    connection.execute(
        "DROP TABLE corroboration_submission_identities"
    )
    connection.commit()

    begin_readonly(connection)

    with pytest.raises(IdempotencyUnavailable):
        lookup_submission_identity(**arguments)
