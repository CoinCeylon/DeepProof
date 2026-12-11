"""Recovery orchestration tests with isolated SQLite transactions."""

import sqlite3
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from app import corroboration_acceptance_recovery as recovery

from app.corroboration_idempotency import (
    IdempotencyConflict,
    SubmissionIdentity,
)


@pytest.fixture
def context(monkeypatch):
    connection = sqlite3.connect(":memory:")

    connection.execute(
        "CREATE TABLE protected_data (value TEXT)"
    )
    connection.execute(
        "INSERT INTO protected_data VALUES ('original')"
    )
    connection.commit()

    connection.execute("PRAGMA query_only = ON")
    connection.execute("BEGIN")

    identity = SubmissionIdentity(
        submission_id="sub_550e8400-e29b-41d4-a716-446655440001",
        received_at=datetime(
            2026, 12, 9, 10, 0, 0,
            tzinfo=timezone.utc,
        ),
    )

    proof = {
        "proof": "AAAA",
        "circle_id": "circle-test",
        "action": "CORROBORATE",
        "request_id": "request-test",
        "request_hash": "a" * 64,
        "challenge_id": "challenge-test",
        "challenge_commitment": "b" * 64,
        "policy_version": 1,
        "response": "SUPPORTS_REQUEST",
    }

    arguments = {
        "connection": connection,
        "validate_session": Mock(return_value=True),
        "authenticated_user_id": "user-test",
        "authenticated_device_id": "device-test",
        "request_id": "request-test",
        "idempotency_key": "recovery-test-key-0001",
        "response": "SUPPORTS_REQUEST",
        "proof": proof,
    }

    dependencies = object()

    session = Mock()
    lookup = Mock(return_value=identity)
    loader = Mock(return_value=dependencies)

    # Sentinel only: the actual historical evidence contract
    # is validated by the existing authoritative resolver.
    accepted = object()
    resolver = Mock(return_value=accepted)

    monkeypatch.setattr(
        recovery,
        "require_transactional_session",
        session,
    )
    monkeypatch.setattr(
        recovery,
        "lookup_submission_identity",
        lookup,
    )
    monkeypatch.setattr(
        recovery,
        "_load_corroboration_policy_dependencies",
        loader,
    )
    monkeypatch.setattr(
        recovery,
        "_resolve_authoritative_accepted_corroboration_retry",
        resolver,
    )

    try:
        yield {
            "connection": connection,
            "arguments": arguments,
            "identity": identity,
            "session": session,
            "lookup": lookup,
            "loader": loader,
            "resolver": resolver,
            "dependencies": dependencies,
            "accepted": accepted,
        }
    finally:
        connection.rollback()
        connection.close()


def run(context):
    return recovery.recover_persisted_corroboration(
        **context["arguments"]
    )


def test_original_acceptance_recovered(context):
    assert run(context) is context["accepted"]

    identity = context["identity"]
    arguments = context["arguments"]

    context["resolver"].assert_called_once_with(
        dependencies=context["dependencies"],
        submission_id=identity.submission_id,
        received_at=identity.received_at,
        authenticated_user_id=arguments[
            "authenticated_user_id"
        ],
        authenticated_device_id=arguments[
            "authenticated_device_id"
        ],
        request_id=arguments["request_id"],
        response=arguments["response"],
        proof=context["resolver"].call_args.kwargs["proof"],
        connection=arguments["connection"],
    )

    from dataclasses import asdict, is_dataclass

    typed_proof = context["resolver"].call_args.kwargs["proof"]

    assert is_dataclass(typed_proof)
    assert asdict(typed_proof) == arguments["proof"]

    assert context["session"].call_count == 2


def test_session_validated_before_lookup(context):
    events = []

    context["session"].side_effect = (
        lambda **kwargs: events.append("session")
    )

    def lookup(**kwargs):
        events.append("lookup")
        return context["identity"]

    def resolve(**kwargs):
        events.append("resolve")
        return context["accepted"]

    context["lookup"].side_effect = lookup
    context["resolver"].side_effect = resolve

    assert run(context) is context["accepted"]

    assert events == [
        "session",
        "lookup",
        "resolve",
        "session",
    ]


def test_missing_reservation_remains_unresolved(context):
    context["lookup"].return_value = None

    assert run(context) is None

    context["loader"].assert_not_called()
    context["resolver"].assert_not_called()

    assert context["session"].call_count == 2


def test_missing_acceptance_remains_unresolved(context):
    context["resolver"].return_value = None

    assert run(context) is None

    context["resolver"].assert_called_once()


def test_session_refusal_prevents_lookup(context):
    context["session"].side_effect = PermissionError(
        "Session refused"
    )

    with pytest.raises(PermissionError):
        run(context)

    context["lookup"].assert_not_called()
    context["resolver"].assert_not_called()


def test_session_refusal_prevents_returning_evidence(context):
    context["session"].side_effect = [
        None,
        PermissionError("Session changed"),
    ]

    with pytest.raises(PermissionError):
        run(context)

    context["resolver"].assert_called_once()


def test_invalid_validator_refused(context):
    context["arguments"]["validate_session"] = None

    with pytest.raises(
        recovery.AcceptanceRecoveryUnavailable
    ):
        run(context)

    context["lookup"].assert_not_called()


def test_digest_conflict_propagates(context):
    context["lookup"].side_effect = IdempotencyConflict(
        "Different submission"
    )

    with pytest.raises(IdempotencyConflict):
        run(context)

    context["resolver"].assert_not_called()


def test_historical_validation_failure_propagates(context):
    context["resolver"].side_effect = RuntimeError(
        "Invalid historical evidence"
    )

    with pytest.raises(RuntimeError):
        run(context)


def test_dependency_failure_propagates(context):
    context["loader"].side_effect = RuntimeError(
        "Dependencies unavailable"
    )

    with pytest.raises(RuntimeError):
        run(context)

    context["resolver"].assert_not_called()


def test_active_transaction_required(context):
    context["connection"].rollback()

    with pytest.raises(
        recovery.AcceptanceRecoveryUnavailable
    ):
        run(context)

    context["session"].assert_not_called()


def test_writable_transaction_refused(context):
    connection = context["connection"]

    connection.rollback()
    connection.execute("PRAGMA query_only = OFF")
    connection.execute("BEGIN")

    with pytest.raises(
        recovery.AcceptanceRecoveryUnavailable
    ):
        run(context)

    context["session"].assert_not_called()


@pytest.mark.parametrize(
    "stage",
    ["session", "lookup", "resolver"],
)
def test_lost_transaction_refused(context, stage):
    def interrupt(**kwargs):
        context["connection"].rollback()

        if stage == "lookup":
            return context["identity"]

        if stage == "resolver":
            return context["accepted"]

        return None

    context[stage].side_effect = interrupt

    with pytest.raises(
        recovery.AcceptanceRecoveryUnavailable
    ):
        run(context)


@pytest.mark.parametrize(
    "stage",
    ["session", "lookup", "resolver"],
)
def test_disabled_readonly_boundary_refused(context, stage):
    def interrupt(**kwargs):
        context["connection"].execute(
            "PRAGMA query_only = OFF"
        )

        if stage == "lookup":
            return context["identity"]

        if stage == "resolver":
            return context["accepted"]

        return None

    context[stage].side_effect = interrupt

    with pytest.raises(
        recovery.AcceptanceRecoveryUnavailable
    ):
        run(context)


def test_readonly_database_rejects_write(context):
    def attempt_write(**kwargs):
        context["connection"].execute(
            "UPDATE protected_data SET value = 'changed'"
        )

    context["resolver"].side_effect = attempt_write

    with pytest.raises(sqlite3.OperationalError):
        run(context)

    assert context["connection"].execute(
        "SELECT value FROM protected_data"
    ).fetchall() == [("original",)]


def test_recovery_preserves_caller_transaction(context):
    connection = context["connection"]
    changes = connection.total_changes

    for _ in range(3):
        assert run(context) is context["accepted"]

    assert connection.in_transaction
    assert connection.total_changes == changes

    assert connection.execute(
        "PRAGMA query_only"
    ).fetchone()[0] == 1

    assert connection.execute(
        "SELECT value FROM protected_data"
    ).fetchall() == [("original",)]
