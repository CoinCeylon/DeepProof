
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import account_service as accounts
from app import browser_authentication as browser
from app.account_api import create_account_router
from app.browser_session_security import SESSION_COOKIE


ORIGIN = "https://deepproof.example"
TOKEN = "A" * 43

HEADERS = {
    "Origin": ORIGIN,
    "Sec-Fetch-Site": "same-origin",
    "X-DeepProof-Browser": "1",
    "X-DeepProof-Session-Context": (
        browser.session_context(TOKEN)
    ),
}

IDENTITY = {
    "userId": "test-user",
    "deviceId": None,
    "circleId": None,
    "simulated": False,
}

LOGIN = {
    "email": "test@example.com",
    "password": "test-password",
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        browser,
        "session_metadata",
        lambda token: {},
    )

    monkeypatch.setenv("DEEPPROOF_BROWSER_AUTH", "1")
    monkeypatch.setenv("DEEPPROOF_BROWSER_ORIGIN", ORIGIN)
    monkeypatch.delenv("DEEPPROOF_DEMO_AUTH", raising=False)

    monkeypatch.setattr(
        accounts,
        "_require_account_mode",
        lambda: None,
    )

    monkeypatch.setattr(
        accounts,
        "login_account",
        lambda **kwargs: {
            **IDENTITY,
            "accessToken": TOKEN,
            "tokenType": "Bearer",
            "expiresIn": 3600,
        },
    )

    def session(token):
        if token != TOKEN:
            raise accounts.AccountError(
                "UNAUTHENTICATED",
                "Invalid session.",
                401,
            )
        return IDENTITY

    monkeypatch.setattr(
        accounts,
        "get_account_session",
        session,
    )

    monkeypatch.setattr(
        accounts,
        "logout_account",
        lambda token: {"signedOut": True},
    )

    def issue(request, response, token):
        return browser.issue_browser_session(
            request,
            response,
            token,
            remaining_seconds=1200,
        )

    monkeypatch.setattr(
        browser,
        "issue_authoritative_session",
        issue,
    )

    app = FastAPI()
    app.include_router(create_account_router())

    with TestClient(app, base_url=ORIGIN) as test_client:
        yield test_client


def test_legacy_login_contract(client):
    response = client.post(
        "/api/auth/login",
        json=LOGIN,
    )

    assert response.status_code == 200
    assert response.json()["accessToken"] == TOKEN
    assert "set-cookie" not in response.headers


def test_browser_login_hides_token(client):
    response = client.post(
        "/api/auth/login",
        json=LOGIN,
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert "accessToken" not in response.json()
    assert response.json()["userId"] == "test-user"

    cookie = response.headers["set-cookie"].lower()

    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=strict" in cookie
    assert "max-age=1200" in cookie


def test_browser_session_restoration(client):
    login = client.post(
        "/api/auth/login",
        json=LOGIN,
        headers=HEADERS,
    )

    assert login.status_code == 200

    response = client.get(
        "/api/auth/session",
        headers={
            "X-DeepProof-Browser": "1",
            "Sec-Fetch-Site": "same-origin",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        **IDENTITY,
        "deviceRecognitionAvailable": False,
    }


def test_browser_session_without_cookie(client):
    response = client.get(
        "/api/auth/session",
        headers=HEADERS,
    )

    assert response.status_code == 401


def test_legacy_session_contract(client):
    response = client.get(
        "/api/auth/session",
        headers={"Authorization": "Bearer " + TOKEN},
    )

    assert response.status_code == 200
    assert response.json() == IDENTITY


def test_cookie_not_implicitly_used_by_legacy_client(client):
    client.cookies.set(SESSION_COOKIE, TOKEN)

    response = client.get("/api/auth/session")

    assert response.status_code == 401


def test_browser_login_foreign_origin(client):
    response = client.post(
        "/api/auth/login",
        json=LOGIN,
        headers={
            **HEADERS,
            "Origin": "https://foreign.example",
        },
    )

    assert response.status_code == 403
    assert "set-cookie" not in response.headers


def test_browser_login_missing_origin(client):
    response = client.post(
        "/api/auth/login",
        json=LOGIN,
        headers={"X-DeepProof-Browser": "1"},
    )

    assert response.status_code == 403


def test_browser_login_disabled(client, monkeypatch):
    monkeypatch.delenv(
        "DEEPPROOF_BROWSER_AUTH",
        raising=False,
    )

    response = client.post(
        "/api/auth/login",
        json=LOGIN,
        headers=HEADERS,
    )

    assert response.status_code == 403


def test_browser_logout(client, monkeypatch):
    revoked = []

    def logout(token):
        revoked.append(token)
        return {"signedOut": True}

    monkeypatch.setattr(
        accounts,
        "logout_account",
        logout,
    )

    client.cookies.set(SESSION_COOKIE, TOKEN)

    response = client.delete(
        "/api/auth/session",
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert revoked == [TOKEN]
    assert response.json() == {"signedOut": True}
    assert "max-age=0" in response.headers["set-cookie"].lower()


def test_browser_logout_missing_origin(client):
    client.cookies.set(SESSION_COOKIE, TOKEN)

    response = client.delete(
        "/api/auth/session",
        headers={"X-DeepProof-Browser": "1"},
    )

    assert response.status_code == 403


def test_browser_session_revocation_preserved(
    client, monkeypatch
):
    client.cookies.set(SESSION_COOKIE, TOKEN)

    def reject(token):
        raise accounts.AccountError(
            "UNAUTHENTICATED",
            "Session revoked.",
            401,
        )

    monkeypatch.setattr(
        accounts,
        "get_account_session",
        reject,
    )

    response = client.get(
        "/api/auth/session",
        headers=HEADERS,
    )

    assert response.status_code == 401


def test_browser_session_compromise_preserved(
    client, monkeypatch
):
    client.cookies.set(SESSION_COOKIE, TOKEN)

    def reject(token):
        raise accounts.AccountError(
            "DEVICE_UNAVAILABLE",
            "Device unavailable.",
            403,
        )

    monkeypatch.setattr(
        accounts,
        "get_account_session",
        reject,
    )

    response = client.get(
        "/api/auth/session",
        headers=HEADERS,
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == (
        "DEVICE_UNAVAILABLE"
    )
