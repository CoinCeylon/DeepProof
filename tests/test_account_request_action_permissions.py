"""Account dependency adapter tests for request action permissions."""

import sqlite3

from datetime import datetime, timezone

from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from fastapi import FastAPI, HTTPException

from app import request_account_dependencies as adapter

from request_management.app.services.request_creation_dependencies import (
    CreationMembership,
)


@pytest.fixture
def connection():

    conn = sqlite3.connect(":memory:")

    conn.execute("PRAGMA query_only = ON")
    conn.execute("BEGIN")

    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


@pytest.fixture
def authoritative_submission_clock(monkeypatch):
    """Provide a deterministic clock for isolated adapter tests."""

    from request_management.app.services import submission_service

    fixed_now = datetime(
        2026, 12, 9, 8, 0, 0,
        tzinfo=timezone.utc,
    )

    monkeypatch.setattr(
        submission_service,
        "lifecycle_now_datetime",
        lambda: fixed_now,
    )

    return fixed_now


@pytest.fixture
def account_context(authoritative_submission_clock):

    identity = Mock(
        spec=adapter.AccountAuthenticatedIdentity
    )

    identity.user_id = "requester-test"
    identity.device_id = "device-test"
    identity.circle_id = "circle-test"
    identity.simulated = False

    application = FastAPI()

    adapter.install_account_dependencies(
        application,
        Mock(),
        Mock(),
        SimpleNamespace(),
    )

    query_factory = application.dependency_overrides[
        adapter.get_request_query_dependencies
    ]

    status_factory = application.dependency_overrides[
        adapter.get_request_status_dependencies
    ]

    query = query_factory(identity)

    status = status_factory(
        query,
        identity,
    )

    assert callable(
        status.cancellation_permission_lookup
    )

    return SimpleNamespace(
        identity=identity,
        query_factory=query_factory,
        status_factory=status_factory,
        query=query,
        status=status,
    )


@pytest.fixture
def request_data():

    return {
        "requestId": "request-test",
        "requestHash": "a" * 64,
        "circleId": "circle-test",
        "requesterId": "requester-test",
        "expectedSenderId": "sender-test",
        "policyVersion": 1,
        "status": "delivered",
    }


@pytest.fixture
def trusted_identity():

    return SimpleNamespace(
        membership_status="ACTIVE",
        device_status="ACTIVE",
        circle_trust_status="TRUSTED",
        verification_access_granted=True,
    )


@pytest.fixture
def membership():

    return CreationMembership(
        member_id="member-test",
        user_id="requester-test",
        circle_id="circle-test",
        active=True,
    )


def policy_result(arguments, **overrides):

    values = {
        "eligible": True,
        "reason_code": "ELIGIBLE_CANCELLATION",
        "policy_version": arguments["policy_version"],
        "evaluation_id": "evaluation-test",
        "submission_id": arguments["submission_id"],
        "received_at": arguments["received_at"],
        "action": "CANCEL_REQUEST",
        "request_id": arguments["request_id"],
        "circle_id": arguments["circle_id"],
        "member_id": arguments["member_id"],
        "requester_id": arguments["requester_id"],
        "expected_sender_id": arguments["expected_sender_id"],
        "device_id": arguments["authenticated_device_id"],
        "stage": "ELIGIBILITY",
    }

    values.update(overrides)

    return SimpleNamespace(**values)


@pytest.mark.parametrize(
    "overrides,expected",
    [
        pytest.param({}, True, id="eligible-requester"),

        pytest.param(
            {"eligible": False},
            False,
            id="policy-refusal",
        ),

        pytest.param(
            {"eligible": "true"},
            False,
            id="invalid-eligibility-type",
        ),

        pytest.param(
            {"request_id": "other-request"},
            False,
            id="wrong-request-binding",
        ),

        pytest.param(
            {"circle_id": "other-circle"},
            False,
            id="wrong-circle-binding",
        ),

        pytest.param(
            {"member_id": "other-member"},
            False,
            id="wrong-member-binding",
        ),

        pytest.param(
            {"requester_id": "other-requester"},
            False,
            id="wrong-requester-binding",
        ),

        pytest.param(
            {"expected_sender_id": "other-sender"},
            False,
            id="wrong-sender-binding",
        ),

        pytest.param(
            {"device_id": "other-device"},
            False,
            id="wrong-device-binding",
        ),

        pytest.param(
            {"policy_version": 999},
            False,
            id="wrong-policy-version",
        ),

        pytest.param(
            {"action": "DIRECT_SENDER_RESPONSE"},
            False,
            id="wrong-policy-action",
        ),

        pytest.param(
            {"submission_id": "other-submission"},
            False,
            id="wrong-submission-binding",
        ),

        pytest.param(
            {"received_at": "invalid-timestamp"},
            False,
            id="wrong-receipt-time-binding",
        ),
    ],
)
def test_account_cancellation_permission_policy_binding(
    account_context,
    request_data,
    trusted_identity,
    membership,
    connection,
    overrides,
    expected,
):

    changes_before = connection.total_changes

    def evaluate(**kwargs):

        assert kwargs["connection"] is connection
        assert kwargs["request_id"] == request_data["requestId"]
        assert kwargs["request_hash"] == request_data["requestHash"]
        assert kwargs["circle_id"] == request_data["circleId"]
        assert kwargs["requester_id"] == request_data["requesterId"]
        assert kwargs["expected_sender_id"] == request_data["expectedSenderId"]
        assert kwargs["member_id"] == membership.member_id
        assert kwargs["authenticated_device_id"] == "device-test"
        assert kwargs["policy_version"] == 1

        return policy_result(kwargs, **overrides)

    with (
        patch.object(
            adapter,
            "revalidate_authenticated_identity",
            return_value=trusted_identity,
        ) as revalidate,

        patch.object(
            adapter,
            "membership_lookup",
            return_value=membership,
        ) as lookup,

        patch.object(
            adapter,
            "cancellation_eligibility",
            side_effect=evaluate,
        ) as eligibility,
    ):

        actual = (
            account_context.status
            .cancellation_permission_lookup(
                request=request_data,
                connection=connection,
            )
        )

    assert actual is expected

    revalidate.assert_called_once()
    lookup.assert_called_once()
    eligibility.assert_called_once()

    assert connection.in_transaction
    assert connection.total_changes == changes_before

    assert connection.execute(
        "PRAGMA query_only"
    ).fetchone()[0] == 1


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param(
            {"requesterId": "other-requester"},
            id="foreign-requester",
        ),

        pytest.param(
            {"circleId": "other-circle"},
            id="foreign-circle",
        ),

        pytest.param(
            {"status": "cancelled"},
            id="cancelled-request",
        ),

        pytest.param(
            {"status": "confirmed"},
            id="confirmed-request",
        ),

        pytest.param(
            {"status": "expired"},
            id="expired-request",
        ),

        pytest.param(
            {"status": "created"},
            id="undelivered-request",
        ),
    ],
)
def test_account_cancellation_rejects_invalid_request_scope(
    account_context,
    request_data,
    connection,
    overrides,
):

    request = {
        **request_data,
        **overrides,
    }

    with (
        patch.object(
            adapter,
            "revalidate_authenticated_identity",
        ) as revalidate,

        patch.object(
            adapter,
            "cancellation_eligibility",
        ) as eligibility,
    ):

        actual = (
            account_context.status
            .cancellation_permission_lookup(
                request=request,
                connection=connection,
            )
        )

    assert actual is False

    revalidate.assert_not_called()
    eligibility.assert_not_called()

    assert connection.in_transaction


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param(
            {"membership_status": "REVOKED"},
            id="revoked-membership",
        ),

        pytest.param(
            {"device_status": "COMPROMISED"},
            id="compromised-device",
        ),

        pytest.param(
            {"circle_trust_status": "PENDING"},
            id="untrusted-device",
        ),

        pytest.param(
            {"verification_access_granted": False},
            id="verification-access-denied",
        ),
    ],
)
def test_account_cancellation_revalidates_current_trust(
    account_context,
    request_data,
    trusted_identity,
    connection,
    overrides,
):

    for key, value in overrides.items():
        setattr(trusted_identity, key, value)

    with (
        patch.object(
            adapter,
            "revalidate_authenticated_identity",
            return_value=trusted_identity,
        ) as revalidate,

        patch.object(
            adapter,
            "membership_lookup",
        ) as lookup,

        patch.object(
            adapter,
            "cancellation_eligibility",
        ) as eligibility,
    ):

        actual = (
            account_context.status
            .cancellation_permission_lookup(
                request=request_data,
                connection=connection,
            )
        )

    assert actual is False

    revalidate.assert_called_once()
    lookup.assert_not_called()
    eligibility.assert_not_called()

    assert connection.in_transaction


def test_account_cancellation_requires_active_membership(
    account_context,
    request_data,
    trusted_identity,
    connection,
):

    with (
        patch.object(
            adapter,
            "revalidate_authenticated_identity",
            return_value=trusted_identity,
        ),

        patch.object(
            adapter,
            "membership_lookup",
            return_value=None,
        ),

        patch.object(
            adapter,
            "cancellation_eligibility",
        ) as eligibility,
    ):

        actual = (
            account_context.status
            .cancellation_permission_lookup(
                request=request_data,
                connection=connection,
            )
        )

    assert actual is False

    eligibility.assert_not_called()


def test_account_query_rejects_simulated_identity(
    account_context,
):

    account_context.identity.simulated = True

    with pytest.raises(HTTPException) as error:

        account_context.query_factory(
            account_context.identity
        )

    assert error.value.status_code == 401


def test_account_status_rejects_simulated_identity(
    account_context,
):

    account_context.identity.simulated = True

    with pytest.raises(HTTPException) as error:

        account_context.status_factory(
            account_context.query,
            account_context.identity,
        )

    assert error.value.status_code == 401