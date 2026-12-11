"""Policy-only corroboration eligibility security tests."""

import sqlite3
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from policy.services.proof_generation import (
    ProofGenerationError,
    ProofGenerationService,
)


NOW = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def environment(tmp_path):
    path = tmp_path / "policy-readiness.sqlite3"

    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE protected_record (value TEXT)"
        )
        conn.execute(
            "INSERT INTO protected_record VALUES ('original')"
        )

    service = object.__new__(ProofGenerationService)

    service._get_connection = lambda: sqlite3.connect(path)
    service._now = lambda: NOW

    service._requests = Mock()
    service._memberships = Mock()
    service._devices = Mock()
    service._credentials = Mock()
    service._store = Mock()
    service._engine = Mock()

    service._requests.get_request_context.return_value = {
        "requestId": "request-1",
        "circleId": "circle-1",
        "expiresAt": NOW + timedelta(minutes=5),
    }

    service._memberships.get_circle_member.return_value = {
        "memberId": "member-1",
        "userId": "user-1",
        "circleId": "circle-1",
        "status": "ACTIVE",
    }

    service._devices.device_belongs_to_user.return_value = True

    service._devices.is_circle_device_trusted_now.return_value = True

    service._authorize = Mock(return_value=True)

    args = {
        "authenticated_user_id": "user-1",
        "authenticated_device_id": "device-1",
        "request_id": "request-1",
        "response": "SUPPORTS_REQUEST",
        "session_validator": Mock(),
    }

    return service, args, path


def assert_unchanged(service, path):
    with sqlite3.connect(path) as conn:
        rows = conn.execute(
            "SELECT value FROM protected_record"
        ).fetchall()

    assert rows == [("original",)]
    assert service._credentials.mock_calls == []
    assert service._store.mock_calls == []
    assert service._engine.mock_calls == []


@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_policy_eligibility_without_credentials(
    environment,
    response,
):
    service, args, path = environment

    args["response"] = response

    def authorize(**kwargs):
        conn = kwargs["connection"]

        assert conn.in_transaction

        assert conn.execute(
            "PRAGMA query_only"
        ).fetchone()[0] == 1

        assert kwargs["response"] == response

        return True

    service._authorize.side_effect = authorize

    service._credentials.load_credential.side_effect = (
        AssertionError("Credential access is forbidden")
    )

    assert service.check_policy_eligibility(**args) is True

    service._authorize.assert_called_once()

    args["session_validator"].assert_called_once()

    assert_unchanged(service, path)


@pytest.mark.parametrize(
    "result",
    [False, None, 1, "allowed"],
)
def test_policy_requires_literal_true(
    environment,
    result,
):
    service, args, path = environment

    service._authorize.return_value = result

    with pytest.raises(
        ProofGenerationError,
        match="CORROBORATION_INELIGIBLE",
    ):
        service.check_policy_eligibility(**args)

    assert_unchanged(service, path)


@pytest.mark.parametrize(
    "stage",
    ["session", "policy"],
)
def test_database_write_is_blocked(
    environment,
    stage,
):
    service, args, path = environment

    def attempt_write(**kwargs):
        kwargs["connection"].execute(
            "UPDATE protected_record SET value = 'modified'"
        )
        return True

    if stage == "session":
        args["session_validator"] = attempt_write
    else:
        service._authorize.side_effect = attempt_write

    with pytest.raises(
        sqlite3.OperationalError,
        match="readonly",
    ):
        service.check_policy_eligibility(**args)

    assert_unchanged(service, path)


def test_missing_request_refused(environment):
    service, args, path = environment

    service._requests.get_request_context.return_value = None

    with pytest.raises(
        ProofGenerationError,
        match="REQUEST_UNAVAILABLE",
    ):
        service.check_policy_eligibility(**args)

    service._authorize.assert_not_called()

    assert_unchanged(service, path)


@pytest.mark.parametrize(
    "status",
    ["REMOVED", "REVOKED", "PENDING", None],
)
def test_inactive_membership_refused(
    environment,
    status,
):
    service, args, path = environment

    service._memberships.get_circle_member.return_value[
        "status"
    ] = status

    with pytest.raises(
        ProofGenerationError,
        match="MEMBERSHIP_INELIGIBLE",
    ):
        service.check_policy_eligibility(**args)

    service._authorize.assert_not_called()

    assert_unchanged(service, path)


@pytest.mark.parametrize(
    "dependency",
    [
        "device_belongs_to_user",
        "is_circle_device_trusted_now",
    ],
)
def test_untrusted_device_refused(
    environment,
    dependency,
):
    service, args, path = environment

    getattr(
        service._devices,
        dependency,
    ).return_value = False

    with pytest.raises(
        ProofGenerationError,
        match="DEVICE_INELIGIBLE",
    ):
        service.check_policy_eligibility(**args)

    service._authorize.assert_not_called()

    assert_unchanged(service, path)


@pytest.mark.parametrize(
    "offset",
    [0, -1, -300],
)
def test_expired_request_refused(
    environment,
    offset,
):
    service, args, path = environment

    service._requests.get_request_context.return_value[
        "expiresAt"
    ] = NOW + timedelta(seconds=offset)

    with pytest.raises(
        ProofGenerationError,
        match="REQUEST_EXPIRED",
    ):
        service.check_policy_eligibility(**args)

    service._authorize.assert_not_called()

    assert_unchanged(service, path)


def test_missing_session_validator_refused(environment):
    service, args, path = environment

    args["session_validator"] = None

    with pytest.raises(
        ProofGenerationError,
        match="ACCESS_DENIED",
    ):
        service.check_policy_eligibility(**args)

    service._authorize.assert_not_called()

    assert_unchanged(service, path)


def test_invalid_policy_witness_combination(environment):
    service, args, path = environment

    with pytest.raises(
        ProofGenerationError,
        match="INVALID_READINESS_MODE",
    ):
        service._snapshot(
            **args,
            policy_only=True,
            load_witness=True,
        )

    assert_unchanged(service, path)


def test_transaction_termination_refused(environment):
    service, args, path = environment

    def terminate_transaction(**kwargs):
        kwargs["connection"].rollback()
        return True

    service._authorize.side_effect = terminate_transaction

    with pytest.raises(
        ProofGenerationError,
        match="READINESS_TRANSACTION_UNAVAILABLE",
    ):
        service.check_policy_eligibility(**args)

    assert_unchanged(service, path)


def test_readonly_mode_removal_refused(environment):
    service, args, path = environment

    def remove_readonly(**kwargs):
        kwargs["connection"].execute(
            "PRAGMA query_only = OFF"
        )
        return True

    service._authorize.side_effect = remove_readonly

    with pytest.raises(
        ProofGenerationError,
        match="READINESS_TRANSACTION_UNAVAILABLE",
    ):
        service.check_policy_eligibility(**args)

    assert_unchanged(service, path)

def test_authorized_context_uses_same_snapshot(environment):
    service, args, path = environment

    original = (
        service._requests.get_request_context.return_value
    )

    original["nested"] = {"value": "original"}

    context = service.get_authorized_policy_context(
        **args
    )

    assert context == original
    assert context is not original

    context["nested"]["value"] = "changed"

    assert original["nested"]["value"] == "original"

    service._requests.get_request_context.assert_called_once()
    service._authorize.assert_called_once()

    assert_unchanged(service, path)


def test_refused_policy_cannot_return_context(environment):
    service, args, path = environment

    service._authorize.return_value = False

    with pytest.raises(
        ProofGenerationError,
        match="CORROBORATION_INELIGIBLE",
    ):
        service.get_authorized_policy_context(**args)

    assert_unchanged(service, path)


def test_foreign_request_context_refused(environment):
    service, args, path = environment

    service._requests.get_request_context.return_value[
        "requestId"
    ] = "different-request"

    with pytest.raises(
        ProofGenerationError,
        match="REQUEST_UNAVAILABLE",
    ):
        service.get_authorized_policy_context(**args)

    service._authorize.assert_not_called()

    assert_unchanged(service, path)


def test_session_refusal_prevents_context_access(environment):
    service, args, path = environment

    args["session_validator"].side_effect = (
        ProofGenerationError("ACCESS_DENIED")
    )

    with pytest.raises(
        ProofGenerationError,
        match="ACCESS_DENIED",
    ):
        service.get_authorized_policy_context(**args)

    service._authorize.assert_not_called()

    assert_unchanged(service, path)


def test_foreign_membership_refused(environment):
    service, args, path = environment

    service._memberships.get_circle_member.return_value[
        "circleId"
    ] = "foreign-circle"

    with pytest.raises(
        ProofGenerationError,
        match="MEMBERSHIP_INELIGIBLE",
    ):
        service.get_authorized_policy_context(**args)

    service._authorize.assert_not_called()

    assert_unchanged(service, path)


def test_context_retrieval_blocks_database_writes(environment):
    service, args, path = environment

    def attempt_write(**kwargs):
        kwargs["connection"].execute(
            "UPDATE protected_record SET value = 'modified'"
        )
        return True

    service._authorize.side_effect = attempt_write

    with pytest.raises(
        sqlite3.OperationalError,
        match="readonly",
    ):
        service.get_authorized_policy_context(**args)

    assert_unchanged(service, path)
