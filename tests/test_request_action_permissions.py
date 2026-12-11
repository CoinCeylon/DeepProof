"""Regression tests for authoritative waiting-status action permissions."""

import sqlite3
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from request_management.app.services import (
    request_status_service as service,
)

from request_management.app.services.request_api_dependencies import (
    RequestPolicySnapshot,
    AuthoritativeOutcome,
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
def request_data():
    return {
        "requestId": "request-test",
        "status": "delivered",
    }


@pytest.fixture
def timing():
    return {
        "requestStatus": "delivered",
        "challengeState": "issued",
        "serverTime": "2026-12-09T10:00:00Z",
        "expiresAt": "2026-12-09T10:10:00Z",
        "corroborationAvailableAt": "2026-12-09T10:05:00Z",
        "corroborationAvailable": False,
        "earlyCorroborationRequestedAt": None,
    }


@pytest.fixture
def snapshot():
    return RequestPolicySnapshot(
        policy_version=1,
        required_corroborations=2,
        early_corroboration_allowed=True,
    )


@pytest.fixture
def outcome():
    return AuthoritativeOutcome(
        request_id="request-test",
        request_hash="a" * 64,
        policy_version=1,
        outcome="UNVERIFIED",
        reason_code="AWAITING_RESPONSES",
        is_final=False,
    )


CASES = [
    pytest.param(
        {}, (True, True),
        id="eligible-provisional-request",
    ),
    pytest.param(
        {"permission": False}, (False, True),
        id="cancellation-policy-refusal",
    ),
    pytest.param(
        {"permission": None}, (False, True),
        id="missing-cancellation-callback",
    ),
    pytest.param(
        {"permission": "true"}, (False, True),
        id="invalid-permission-type",
    ),
    pytest.param(
        {"early_allowed": False}, (True, False),
        id="original-policy-prohibits-early",
    ),
    pytest.param(
        {
            "timing": {
                "earlyCorroborationRequestedAt":
                    "2026-12-09T09:59:30Z",
            }
        },
        (True, False),
        id="early-already-requested",
    ),
    pytest.param(
        {"timing": {"corroborationAvailable": True}},
        (True, False),
        id="normal-corroboration-available",
    ),
    pytest.param(
        {"direct": True}, (False, False),
        id="accepted-direct-decision",
    ),
    pytest.param(
        {"finalisation": object()}, (False, False),
        id="committed-finalisation",
    ),
    pytest.param(
        {"missing_finalisation": True}, (False, False),
        id="missing-finalisation-lookup",
    ),
    pytest.param(
        {
            "timing": {
                "serverTime": "2026-12-09T10:10:00Z",
            }
        },
        (False, False),
        id="expired-deadline",
    ),
    pytest.param(
        {"request": {"status": "cancelled"}},
        (False, False),
        id="cancelled-request",
    ),
    pytest.param(
        {"timing": {"challengeState": "used"}},
        (False, False),
        id="used-challenge",
    ),
    pytest.param(
        {
            "outcome": {
                "outcome": "DIRECTLY_AUTHORISED",
                "reason_code": "SENDER_CONFIRMED",
                "is_final": True,
            }
        },
        (False, False),
        id="final-authoritative-outcome",
    ),
    pytest.param(
        {"request": {"status": "created"}},
        (False, False),
        id="undelivered-request",
    ),
    pytest.param(
        {"request": {"status": "rejected"}},
        (False, False),
        id="rejected-request",
    ),
    pytest.param(
        {
            "timing": {
                "serverTime": "2026-12-09T10:05:00Z",
            }
        },
        (True, False),
        id="early-window-boundary",
    ),
    pytest.param(
        {
            "timing": {
                "serverTime": "2026-12-09T09:58:00Z",
            }
        },
        (False, False),
        id="before-challenge-issuance",
    ),
    pytest.param(
        {"challenge": {"state": "cancelled"}},
        (False, False),
        id="contradictory-challenge-state",
    ),
    pytest.param(
        {
            "challenge": {
                "expiresAt": "2026-12-09T10:11:00Z",
            }
        },
        (False, False),
        id="challenge-expiry-mismatch",
    ),
]


@pytest.mark.parametrize("options,expected", CASES)
def test_action_permissions(
    connection,
    request_data,
    timing,
    snapshot,
    outcome,
    options,
    expected,
):
    current_request = {
        **request_data,
        **options.get("request", {}),
    }

    current_timing = {
        **timing,
        **options.get("timing", {}),
    }

    challenge = {
        "state": "issued",
        "issuedAt": "2026-12-09T09:59:00Z",
        "expiresAt": timing["expiresAt"],
        **options.get("challenge", {}),
    }

    current_snapshot = replace(
        snapshot,
        early_corroboration_allowed=options.get(
            "early_allowed", True
        ),
    )

    current_outcome = replace(
        outcome,
        **options.get("outcome", {}),
    )

    permission = options.get("permission", True)

    dependencies = SimpleNamespace(
        cancellation_finalisation_lookup=(
            None
            if options.get("missing_finalisation", False)
            else lambda **kwargs: options.get("finalisation")
        ),
        cancellation_permission_lookup=(
            None
            if permission is None
            else lambda **kwargs: permission
        ),
    )

    changes_before = connection.total_changes

    with (
        patch.object(
            service,
            "load_lifecycle_context",
            return_value=(current_request, challenge),
        ),
        patch.object(
            service,
            "has_accepted_direct_decision",
            return_value=options.get("direct", False),
        ),
    ):
        actual = service.resolve_action_permissions(
            request=current_request,
            timing=current_timing,
            snapshot=current_snapshot,
            outcome=current_outcome,
            dependencies=dependencies,
            connection=connection,
        )

    assert actual == expected

    assert connection.in_transaction

    assert connection.total_changes == changes_before

    assert connection.execute(
        "PRAGMA query_only"
    ).fetchone()[0] == 1


def test_permissions_require_active_transaction(
    connection,
    request_data,
    timing,
    snapshot,
    outcome,
):
    connection.rollback()

    with pytest.raises(service.QueryIntegrityError):
        service.resolve_action_permissions(
            request=request_data,
            timing=timing,
            snapshot=snapshot,
            outcome=outcome,
            dependencies=SimpleNamespace(),
            connection=connection,
        )


def test_permission_callback_cannot_end_query_transaction(
    connection,
    request_data,
    timing,
    snapshot,
    outcome,
):
    challenge = {
        "state": "issued",
        "issuedAt": "2026-12-09T09:59:00Z",
        "expiresAt": timing["expiresAt"],
    }

    def invalid_callback(**kwargs):
        kwargs["connection"].rollback()
        return True

    dependencies = SimpleNamespace(
        cancellation_finalisation_lookup=lambda **kwargs: None,
        cancellation_permission_lookup=invalid_callback,
    )

    with (
        patch.object(
            service,
            "load_lifecycle_context",
            return_value=(request_data, challenge),
        ),
        patch.object(
            service,
            "has_accepted_direct_decision",
            return_value=False,
        ),
        pytest.raises(service.QueryIntegrityError),
    ):
        service.resolve_action_permissions(
            request=request_data,
            timing=timing,
            snapshot=snapshot,
            outcome=outcome,
            dependencies=dependencies,
            connection=connection,
        )