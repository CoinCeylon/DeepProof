from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.responses import JSONResponse

from app.account_authentication import (
    AccountAuthenticatedIdentity,
)

from app import corroboration_route_integration as integration

from request_management.app.routers import corroborations

from request_management.app.services.authentication_compatibility import (
    install_authentication,
)

from request_management.app.services import (
    corroboration_submission_boundary as boundary,
)


REQUEST_ID = "req_550e8400-e29b-41d4-a716-446655440000"

SUBMISSION_ID = "sub_550e8400-e29b-41d4-a716-446655440002"

RECEIVED = datetime(
    2026, 11, 26, 10, 6, tzinfo=timezone.utc
)

KEY = "controlled-key-0001"


@pytest.fixture
def route_case(monkeypatch):
    identity = AccountAuthenticatedIdentity(
        user_id="dilini",
        device_id="device_dilini_01",
        circle_id="circle_test",
        member_id="member_dilini",
        membership_status="ACTIVE",
        device_status="ACTIVE",
        circle_trust_status="TRUSTED",
        verification_access_granted=True,
        simulated=False,
        _session_reference="controlled-session-reference",
    )

    calls = {
        "authentication": 0,
        "submission": 0,
        "acceptance": [],
    }

    class Auth:
        def authenticate(self, request):
            calls["authentication"] += 1
            return identity

    def capture():
        calls["submission"] += 1

        return SimpleNamespace(
            submission_id=SUBMISSION_ID,
            received_at=RECEIVED,
        )

    def accept(**kwargs):
        calls["acceptance"].append(kwargs)

        return JSONResponse(
            status_code=200,
            content={"controlled": True},
        )

    monkeypatch.setattr(
        boundary,
        "create_submission_context",
        capture,
    )

    monkeypatch.setattr(
        integration,
        "accept_authoritative_corroboration_http",
        accept,
    )

    app = FastAPI()

    install_authentication(app, Auth())

    app.dependency_overrides[
        corroborations.get_corroboration_acceptance
    ] = integration.get_account_corroboration_acceptance

    app.include_router(corroborations.router)

    body = {
        "response": "SUPPORTS_REQUEST",
        "proof": {
            "proof": "controlled-proof",
            "circle_id": "circle_test",
            "action": "CORROBORATE",
            "request_id": REQUEST_ID,
            "request_hash": "a" * 64,
            "challenge_id": (
                "ch_550e8400-e29b-41d4-a716-446655440001"
            ),
            "challenge_commitment": "b" * 64,
            "policy_version": 1,
            "response": "SUPPORTS_REQUEST",
        },
    }

    return app, TestClient(app), identity, body, calls


def endpoint():
    return f"/api/requests/{REQUEST_ID}/corroborations"


def headers():
    return {
        "Authorization": "Bearer controlled",
        "Idempotency-Key": KEY,
    }


def test_route_preserves_original_identity(route_case):
    _, client, identity, body, calls = route_case

    result = client.post(
        endpoint(),
        json=body,
        headers=headers(),
    )

    assert result.status_code == 200

    assert calls["authentication"] == 1
    assert calls["submission"] == 1
    assert len(calls["acceptance"]) == 1

    accepted = calls["acceptance"][0]

    assert accepted["identity"] is identity
    assert accepted["idempotency_key"] == KEY
    assert accepted["submission_id"] == SUBMISSION_ID
    assert accepted["received_at"] == RECEIVED
    assert accepted["request_id"] == REQUEST_ID
    assert accepted["response"] == body["response"]
    assert accepted["proof"] == body["proof"]


def test_route_missing_authentication(route_case):
    _, client, _, body, calls = route_case

    result = client.post(
        endpoint(),
        json=body,
        headers={"Idempotency-Key": KEY},
    )

    assert result.status_code == 401
    assert calls["authentication"] == 0
    assert calls["submission"] == 0
    assert calls["acceptance"] == []


def test_route_missing_idempotency_key(route_case):
    _, client, identity, body, calls = route_case

    result = client.post(
        endpoint(),
        json=body,
        headers={"Authorization": "Bearer controlled"},
    )

    assert result.status_code == 200
    assert calls["authentication"] == 1
    assert calls["submission"] == 1
    assert len(calls["acceptance"]) == 1

    accepted = calls["acceptance"][0]

    assert accepted["identity"] is identity
    assert accepted["idempotency_key"] is None
    assert accepted["submission_id"] == SUBMISSION_ID
    assert accepted["received_at"] == RECEIVED


def test_route_duplicate_idempotency_key(route_case):
    _, client, _, body, calls = route_case

    result = client.post(
        endpoint(),
        json=body,
        headers=[
            ("Authorization", "Bearer controlled"),
            ("Idempotency-Key", KEY),
            ("Idempotency-Key", "controlled-key-0002"),
        ],
    )

    assert result.status_code == 422
    assert calls["acceptance"] == []


def test_route_binding_mismatch(route_case):
    _, client, _, body, calls = route_case

    body["proof"]["request_id"] = "req_other"

    result = client.post(
        endpoint(),
        json=body,
        headers=headers(),
    )

    assert result.status_code == 400
    assert calls["submission"] == 0
    assert calls["acceptance"] == []


def test_route_invalid_body(route_case):
    _, client, _, body, calls = route_case

    body["unexpected"] = True

    result = client.post(
        endpoint(),
        json=body,
        headers=headers(),
    )

    assert result.status_code == 422
    assert calls["submission"] == 0
    assert calls["acceptance"] == []


def test_route_disabled_by_default(route_case):
    app, client, _, body, calls = route_case

    del app.dependency_overrides[
        corroborations.get_corroboration_acceptance
    ]

    result = client.post(
        endpoint(),
        json=body,
        headers=headers(),
    )

    assert result.status_code == 503
    assert calls["acceptance"] == []


@pytest.mark.parametrize(
    "simulated",
    [True, False],
)
def test_route_refuses_untyped_identity(
    route_case,
    simulated,
):
    app, client, _, body, calls = route_case

    from request_management.app.services.authentication_compatibility import (
        get_authoritative_identity,
    )

    app.dependency_overrides[
        get_authoritative_identity
    ] = lambda: SimpleNamespace(
        user_id="dilini",
        device_id="device_dilini_01",
        simulated=simulated,
    )

    result = client.post(
        endpoint(),
        json=body,
        headers=headers(),
    )

    assert result.status_code == 401
    assert calls["acceptance"] == []


def test_route_refuses_identity_projection_mismatch(
    route_case,
):
    app, client, _, body, calls = route_case

    from request_management.app.services.request_api_dependencies import (
        get_authenticated_device_id,
    )

    app.dependency_overrides[
        get_authenticated_device_id
    ] = lambda: "device_other"

    result = client.post(
        endpoint(),
        json=body,
        headers=headers(),
    )

    assert result.status_code == 403
    assert calls["acceptance"] == []


def test_authentication_is_request_scoped(route_case):
    _, client, identity, body, calls = route_case

    first = client.post(
        endpoint(),
        json=body,
        headers=headers(),
    )

    second = client.post(
        endpoint(),
        json=body,
        headers=headers(),
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert calls["authentication"] == 2
    assert calls["submission"] == 2
    assert len(calls["acceptance"]) == 2

    assert all(
        accepted["identity"] is identity
        for accepted in calls["acceptance"]
    )


def test_authentication_not_reused_without_credentials(
    route_case,
):
    _, client, _, body, calls = route_case

    first = client.post(
        endpoint(),
        json=body,
        headers=headers(),
    )

    assert first.status_code == 200

    second = client.post(
        endpoint(),
        json=body,
        headers={"Idempotency-Key": KEY},
    )

    assert second.status_code == 401
    assert calls["authentication"] == 1
    assert calls["submission"] == 1
    assert len(calls["acceptance"]) == 1
