"""Strict retrieval authorization regression tests."""

import sqlite3

from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from policy.services import eligibility_service as policy


NOW = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def environment(monkeypatch):
    conn = sqlite3.connect(":memory:")

    conn.execute("PRAGMA query_only = ON")
    conn.execute("BEGIN")

    deps = SimpleNamespace(now=lambda: NOW)

    monkeypatch.setattr(
        policy,
        "get_dependencies",
        lambda: deps,
    )

    request = {
        "requestId": "request-1",
        "circleId": "circle-1",
        "requesterId": "requester",
        "expectedSenderId": "sender",
        "requestHash": "a" * 64,
        "policyVersion": 1,
    }

    outcome = SimpleNamespace(
        eligible=True,
        reason="GENERATION_AUTHORISED",
        request_hash=request["requestHash"],
        policy_version=1,
    )

    evaluate = Mock(return_value=outcome)

    monkeypatch.setattr(
        policy,
        "_evaluate",
        evaluate,
    )

    kwargs = {
        "connection": conn,
        "request": request,
        "member": {"memberId": "member-1"},
        "device_id": "device-1",
        "response": "SUPPORTS_REQUEST",
        "checked_at": NOW,
    }

    try:
        yield SimpleNamespace(
            conn=conn,
            kwargs=kwargs,
            outcome=outcome,
            evaluate=evaluate,
        )
    finally:
        conn.rollback()
        conn.close()


def strict(env):
    return policy.authorize_corroboration_retrieval(
        **env.kwargs
    )


def legacy(env):
    return policy.authorize_proof_generation(
        **env.kwargs
    )


@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_authorized_response(environment, response):
    env = environment
    env.kwargs["response"] = response

    assert strict(env) is True
    assert legacy(env) is True

    assert env.conn.in_transaction
    assert env.conn.execute(
        "PRAGMA query_only"
    ).fetchone()[0] == 1


@pytest.mark.parametrize(
    "reason",
    [
        "DUPLICATE_MEMBER",
        "CORROBORATION_LOCKED",
        "IS_REQUESTER",
        "IS_EXPECTED_SENDER",
        "DEVICE_NOT_TRUSTED",
        "DECISION_ALREADY_ACCEPTED",
    ],
)
def test_ordinary_policy_refusal(environment, reason):
    env = environment
    env.outcome.eligible = False
    env.outcome.reason = reason

    assert strict(env) is False
    assert legacy(env) is False


@pytest.mark.parametrize(
    "error",
    [
        policy.DependencyUnavailable("private dependency error"),
        ValueError("private invalid value"),
        KeyError("private missing field"),
        TypeError("private type error"),
    ],
)
def test_dependency_failure_is_not_empty_result(
    environment,
    error,
):
    env = environment
    env.evaluate.side_effect = error

    with pytest.raises(policy.DependencyUnavailable) as exc:
        strict(env)

    assert "private" not in str(exc.value)
    assert legacy(env) is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("request_hash", "different"),
        ("policy_version", 2),
        ("reason", "UNEXPECTED_RESULT"),
        ("eligible", None),
    ],
)
def test_inconsistent_authorization(environment, field, value):
    env = environment
    setattr(env.outcome, field, value)

    with pytest.raises(policy.DependencyUnavailable):
        strict(env)

    assert legacy(env) is False


def test_dependency_failure_outcome(environment):
    env = environment
    env.outcome.eligible = False
    env.outcome.reason = policy.Reason.DEPENDENCY_UNAVAILABLE

    with pytest.raises(policy.DependencyUnavailable):
        strict(env)

    assert legacy(env) is False


def test_future_authorization_time(environment):
    env = environment
    env.kwargs["checked_at"] = NOW + timedelta(seconds=1)

    with pytest.raises(policy.DependencyUnavailable):
        strict(env)

    assert legacy(env) is False
    env.evaluate.assert_not_called()


def test_read_only_transaction_required(environment):
    env = environment
    env.conn.execute("PRAGMA query_only = OFF")

    with pytest.raises(policy.DependencyUnavailable):
        strict(env)

    env.evaluate.assert_not_called()


def test_active_transaction_required(environment):
    env = environment
    env.conn.rollback()

    with pytest.raises(policy.DependencyUnavailable):
        strict(env)

    env.evaluate.assert_not_called()


def test_transaction_loss_rejected(environment):
    env = environment

    def evaluate(*args, **kwargs):
        env.conn.rollback()
        return env.outcome

    env.evaluate.side_effect = evaluate

    with pytest.raises(policy.DependencyUnavailable):
        strict(env)


def test_query_only_loss_rejected(environment):
    env = environment

    def evaluate(*args, **kwargs):
        env.conn.execute("PRAGMA query_only = OFF")
        return env.outcome

    env.evaluate.side_effect = evaluate

    with pytest.raises(policy.DependencyUnavailable):
        strict(env)


def test_invalid_response_refused(environment):
    env = environment
    env.kwargs["response"] = "INVALID"

    assert strict(env) is False
    assert legacy(env) is False
    env.evaluate.assert_not_called()