from policy.adapters.foundation_adapter import FoundationPolicyAdapter
import pytest

from fastapi import FastAPI
from policy.api.body_limit import MidnightBodyLimitMiddleware
from fastapi.testclient import TestClient

from app import (
    database,
    membership_service,
    device_registry,
    credential_registry,
    demo_auth,
)

from policy.api.midnight_router import (
    create_midnight_router,
)

from policy.models.proof import MidnightProofSubmission

from .test_midnight_runtime import runtime_env
from .test_genuine_policy_acceptance import aligned_clock
from .test_proof_persistance import _count


STATUS = "/api/midnight/credentials/circle_perera/status"
GENERATE = "/api/midnight/requests/req_1/proof"

BODY = {"response": "SUPPORTS_REQUEST"}


@pytest.fixture
def api_env(runtime_env, monkeypatch):
    runtime, env, credential, _ = runtime_env

    monkeypatch.setenv("DEEPPROOF_DEMO_AUTH", "1")

    authentication = demo_auth.DemoAuthenticationService()

    app = FastAPI()

    app.add_middleware(
        MidnightBodyLimitMiddleware,
        max_bytes=4096,
    )

    app.include_router(
        demo_auth.create_demo_router(authentication)
    )

    app.include_router(
        create_midnight_router(
            runtime=runtime,
            authenticate=authentication.authenticate,
            memberships=membership_service,
            devices=FoundationPolicyAdapter(),
            get_connection=database.get_connection,
            now=env.clock,
        )
    )

    with TestClient(app) as client:
        token = authentication.create_session(
            "dilini",
            "device_dilini_01",
        )

        headers = {
            "Authorization": f"Bearer {token}"
        }

        yield client, headers, runtime, env, credential


def test_status_requires_authentication(api_env):
    client, _, _, _, _ = api_env

    assert client.get(STATUS).status_code == 401


def test_generation_requires_authentication(api_env):
    client, _, _, _, _ = api_env

    result = client.post(GENERATE, json=BODY)

    assert result.status_code == 401


def test_invalid_token(api_env):
    client, _, _, _, _ = api_env

    result = client.get(
        STATUS,
        headers={"Authorization": "Bearer invalid"},
    )

    assert result.status_code == 401


def test_authenticated_status(api_env):
    client, headers, _, _, credential = api_env

    result = client.get(STATUS, headers=headers)

    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"

    data = result.json()

    assert data["status"] == "READY"
    assert data["ready"] is True

    assert data["credentialId"] == (
        credential["credentialId"]
    )

    assert set(data) == {
        "memberId",
        "status",
        "ready",
        "credentialId",
        "credentialVersion",
        "commitmentVersion",
        "expiresAt",
    }


def test_cross_circle_status_denied(api_env):
    client, headers, _, _, _ = api_env

    result = client.get(
        "/api/midnight/credentials/other_circle/status",
        headers=headers,
    )

    assert result.status_code == 403


@pytest.mark.parametrize(
    "field,value",
    [
        ("userId", "alex"),
        ("deviceId", "device_mum_01"),
        ("memberId", "member_perera_mum"),
        ("credentialId", "fake"),
        ("secret", "fake"),
        ("proof", "fake"),
        ("policyVersion", 999),
    ],
)
def test_client_cannot_override_context(
    api_env, field, value
):
    client, headers, _, env, _ = api_env

    result = client.post(
        GENERATE,
        headers=headers,
        json={**BODY, field: value},
    )

    assert result.status_code == 422
    assert _count(env, "stored_proofs") == 0
    assert _count(env, "policy_decisions") == 0


def test_invalid_response(api_env):
    client, headers, _, _, _ = api_env

    result = client.post(
        GENERATE,
        headers=headers,
        json={"response": "CONFIRMED"},
    )

    assert result.status_code == 422


def test_genuine_proof_endpoint(api_env):
    client, headers, _, env, _ = api_env

    result = client.post(
        GENERATE,
        headers=headers,
        json=BODY,
    )

    assert result.status_code == 200, result.text

    assert result.headers["cache-control"] == "no-store"

    data = result.json()

    assert set(data) == {
        "proof",
        "circle_id",
        "action",
        "request_id",
        "request_hash",
        "challenge_id",
        "challenge_commitment",
        "policy_version",
        "response",
    }

    submission = MidnightProofSubmission(**data)

    assert submission.request_id == "req_1"
    assert submission.action == "CORROBORATE"

    assert _count(env, "stored_proofs") == 0
    assert _count(env, "policy_decisions") == 0


def test_locked_request_denied(api_env):
    from datetime import timedelta
    from .fakes import T0

    client, headers, _, env, _ = api_env

    env.clock.t = T0 + timedelta(minutes=1)

    result = client.post(
        GENERATE,
        headers=headers,
        json=BODY,
    )

    assert result.status_code == 403
    assert result.json()["detail"]["code"] == (
        "CORROBORATION_INELIGIBLE"
    )


def test_revoked_session_denied(api_env):
    client, headers, _, _, _ = api_env

    result = client.delete(
        "/api/demo/session",
        headers=headers,
    )

    assert result.status_code == 200

    assert client.get(
        STATUS,
        headers=headers,
    ).status_code == 401

    assert client.post(
        GENERATE,
        headers=headers,
        json=BODY,
    ).status_code == 401


def test_disabled_demo_authentication(
    api_env, monkeypatch
):
    client, headers, _, _, _ = api_env

    monkeypatch.setenv("DEEPPROOF_DEMO_AUTH", "0")

    assert client.get(
        STATUS,
        headers=headers,
    ).status_code == 503


def test_internal_error_is_sanitized(
    api_env, monkeypatch
):
    client, headers, runtime, _, _ = api_env

    def fail(**kwargs):
        raise RuntimeError("PRIVATE_INTERNAL_ERROR")

    monkeypatch.setattr(
        runtime.proof_generation,
        "generate",
        fail,
    )

    result = client.post(
        GENERATE,
        headers=headers,
        json=BODY,
    )

    assert result.status_code == 503
    assert "PRIVATE_INTERNAL_ERROR" not in result.text

    assert result.json()["detail"]["code"] == (
        "PROOF_GENERATION_UNAVAILABLE"
    )


def test_authenticated_oversized_body(api_env):
    client, headers, _, env, _ = api_env

    result = client.post(
        GENERATE,
        headers=headers,
        json={
            "response": "SUPPORTS_REQUEST",
            "extra": "x" * 5000,
        },
    )

    assert result.status_code == 413
    assert result.json()["detail"]["code"] == (
        "REQUEST_TOO_LARGE"
    )

    assert _count(env, "stored_proofs") == 0
    assert _count(env, "policy_decisions") == 0
