import sqlite3

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta

import pytest

from app import corroboration_idempotent_acceptance as integration
from app import corroboration_service as service


@dataclass(frozen=True)
class ControlledProof:
    proof: str = "controlled-proof"


@pytest.fixture
def runtime(monkeypatch):
    connection = sqlite3.connect(":memory:")
    calls = []

    @contextmanager
    def transaction():
        connection.execute("BEGIN IMMEDIATE")
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise

    def reserve(**kwargs):
        raise AssertionError(
            "Unkeyed submission must not reserve an HTTP key"
        )

    def execute(**kwargs):
        assert not connection.in_transaction
        calls.append(kwargs)
        return {"controlled": True}

    monkeypatch.setattr(
        integration.database, "transaction", transaction
    )

    monkeypatch.setattr(
        integration, "resolve_submission_identity", reserve
    )

    monkeypatch.setattr(
        service,
        "_execute_session_bound_authoritative_corroboration_acceptance",
        execute,
    )

    try:
        yield connection, calls
    finally:
        connection.close()


def arguments():
    return {
        "validate_session": lambda **kwargs: True,
        "idempotency_key": None,
        "submission_id":
            "sub_550e8400-e29b-41d4-a716-446655440002",
        "received_at": datetime(
            2026, 11, 26, 10, 6, tzinfo=timezone.utc
        ),
        "authenticated_user_id": "dilini",
        "authenticated_device_id": "device_dilini_01",
        "request_id":
            "req_550e8400-e29b-41d4-a716-446655440000",
        "response": "SUPPORTS_REQUEST",
        "proof": ControlledProof(),
        "return_submission_identity": True,
    }


def test_unkeyed_submission_preserves_backend_identity(runtime):
    _, calls = runtime
    args = arguments()

    result, identity = (
        integration.execute_idempotent_corroboration(**args)
    )

    assert result == {"controlled": True}
    assert identity.submission_id == args["submission_id"]
    assert identity.received_at == args["received_at"]
    assert calls[0]["submission_id"] == args["submission_id"]
    assert calls[0]["received_at"] == args["received_at"]


def test_independent_unkeyed_submissions_remain_distinct(runtime):
    _, calls = runtime
    args = arguments()

    _, first = integration.execute_idempotent_corroboration(
        **args
    )

    args["submission_id"] = (
        "sub_550e8400-e29b-41d4-a716-446655440003"
    )
    args["received_at"] += timedelta(seconds=1)

    _, second = integration.execute_idempotent_corroboration(
        **args
    )

    assert first.submission_id != second.submission_id
    assert first.received_at != second.received_at
    assert len(calls) == 2


def test_unkeyed_submission_requires_valid_session(runtime):
    _, calls = runtime
    args = arguments()
    args["validate_session"] = lambda **kwargs: False

    with pytest.raises(service.CorroborationError) as error:
        integration.execute_idempotent_corroboration(**args)

    assert error.value.code == "UNAUTHENTICATED"
    assert calls == []


def test_unkeyed_submission_refuses_indeterminate_session(runtime):
    _, calls = runtime
    args = arguments()
    args["validate_session"] = lambda **kwargs: None

    with pytest.raises(service.CorroborationDependencyError):
        integration.execute_idempotent_corroboration(**args)

    assert calls == []
