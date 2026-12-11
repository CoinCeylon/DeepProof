"""Browser registration security regression."""

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import account_api
from app import account_service as accounts


@pytest.fixture
def registration_client(monkeypatch):
    monkeypatch.setenv("DEEPPROOF_BROWSER_AUTH", "1")
    monkeypatch.setenv(
        "DEEPPROOF_BROWSER_ORIGIN",
        "https://deepproof.test",
    )
    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    calls = []

    def register_account(**kwargs):
        calls.append(kwargs)
        return {"registered": True}

    monkeypatch.setattr(
        accounts,
        "register_account",
        register_account,
    )

    application = FastAPI()
    application.include_router(
        account_api.create_account_router()
    )

    with TestClient(
        application,
        base_url="https://deepproof.test",
    ) as client:
        yield client, calls


def payload():
    return {
        "fullName": "Registration Test",
        "email": "registration@example.com",
        "password": "TestPassword123!",
        "confirmPassword": "TestPassword123!",
    }


def headers():
    return {
        "X-DeepProof-Browser": "1",
        "Origin": "https://deepproof.test",
        "Sec-Fetch-Site": "same-origin",
    }


def test_same_origin_registration_allowed(
    registration_client,
):
    client, calls = registration_client

    response = client.post(
        "/api/auth/register",
        json=payload(),
        headers=headers(),
    )

    assert response.status_code == 201
    assert len(calls) == 1


def test_foreign_origin_registration_rejected(
    registration_client,
):
    client, calls = registration_client

    request_headers = headers()
    request_headers["Origin"] = "https://foreign.test"

    response = client.post(
        "/api/auth/register",
        json=payload(),
        headers=request_headers,
    )

    assert response.status_code == 403
    assert calls == []


def test_missing_origin_registration_rejected(
    registration_client,
):
    client, calls = registration_client

    request_headers = headers()
    del request_headers["Origin"]

    response = client.post(
        "/api/auth/register",
        json=payload(),
        headers=request_headers,
    )

    assert response.status_code == 403
    assert calls == []


def test_cross_site_registration_rejected(
    registration_client,
):
    client, calls = registration_client

    request_headers = headers()
    request_headers["Sec-Fetch-Site"] = "cross-site"

    response = client.post(
        "/api/auth/register",
        json=payload(),
        headers=request_headers,
    )

    assert response.status_code == 403
    assert calls == []


def test_mixed_authentication_registration_rejected(
    registration_client,
):
    client, calls = registration_client

    request_headers = headers()
    request_headers["Authorization"] = "Bearer test-token"

    response = client.post(
        "/api/auth/register",
        json=payload(),
        headers=request_headers,
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == (
        "AMBIGUOUS_AUTHENTICATION"
    )
    assert calls == []


def test_disabled_browser_registration_rejected(
    registration_client,
    monkeypatch,
):
    client, calls = registration_client

    monkeypatch.setenv("DEEPPROOF_BROWSER_AUTH", "0")

    response = client.post(
        "/api/auth/register",
        json=payload(),
        headers=headers(),
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == (
        "BROWSER_AUTH_UNAVAILABLE"
    )
    assert calls == []


def test_legacy_registration_preserved(
    registration_client,
):
    client, calls = registration_client

    response = client.post(
        "/api/auth/register",
        json=payload(),
    )

    assert response.status_code == 201
    assert len(calls) == 1