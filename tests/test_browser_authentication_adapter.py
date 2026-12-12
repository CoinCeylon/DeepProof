
from types import SimpleNamespace

import pytest

from fastapi import Response

from app import account_service as accounts
from app import browser_authentication as browser

from app.browser_session_security import SESSION_COOKIE


TOKEN = "A" * 43
ORIGIN = "http://localhost:5173"


def request(token=TOKEN, origin=ORIGIN):
    return SimpleNamespace(
        headers={
            "origin": origin,
            "sec-fetch-site": "same-origin",
            "x-deepproof-browser": "1",
            "x-deepproof-session-context": (
                browser.session_context(TOKEN)
            ),
        },
        cookies={SESSION_COOKIE: token},
    )


@pytest.fixture(autouse=True)
def configure(monkeypatch):
    monkeypatch.setattr(
        browser,
        "session_metadata",
        lambda token: {},
    )

    monkeypatch.setenv("DEEPPROOF_BROWSER_AUTH", "1")
    monkeypatch.setenv("DEEPPROOF_BROWSER_ORIGIN", ORIGIN)
    monkeypatch.setenv("DEEPPROOF_BROWSER_LOCAL_HTTP", "1")
    monkeypatch.delenv("DEEPPROOF_DEMO_AUTH", raising=False)

    monkeypatch.setattr(
        accounts,
        "_require_account_mode",
        lambda: None,
    )


def test_disabled_by_configuration(monkeypatch):
    monkeypatch.delenv(
        "DEEPPROOF_BROWSER_AUTH",
        raising=False,
    )

    with pytest.raises(accounts.AccountError):
        browser.read_browser_session(request())


def test_demo_mode_rejected(monkeypatch):
    monkeypatch.setenv("DEEPPROOF_DEMO_AUTH", "1")

    with pytest.raises(accounts.AccountError):
        browser.read_browser_session(request())


def test_missing_origin_configuration(monkeypatch):
    monkeypatch.delenv(
        "DEEPPROOF_BROWSER_ORIGIN",
        raising=False,
    )

    with pytest.raises(RuntimeError):
        browser.browser_origin()


def test_local_http_requires_explicit_permission(monkeypatch):
    monkeypatch.delenv(
        "DEEPPROOF_BROWSER_LOCAL_HTTP",
        raising=False,
    )

    with pytest.raises(RuntimeError):
        browser.browser_origin()


def test_remote_http_rejected(monkeypatch):
    monkeypatch.setenv(
        "DEEPPROOF_BROWSER_ORIGIN",
        "http://example.com",
    )

    with pytest.raises(RuntimeError):
        browser.browser_origin()


def test_https_secure(monkeypatch):
    monkeypatch.setenv(
        "DEEPPROOF_BROWSER_ORIGIN",
        "https://example.com",
    )

    assert browser.browser_secure() is True


def test_local_http_configuration():
    assert browser.browser_secure() is False


def test_foreign_origin_rejected():
    with pytest.raises(accounts.AccountError):
        browser.read_browser_session(
            request(origin="https://foreign.example")
        )


def test_invalid_token_rejected():
    with pytest.raises(accounts.AccountError):
        browser.read_browser_session(
            request(token="invalid")
        )


def test_restore_uses_authoritative_service(monkeypatch):
    identity = {
        "userId": "test-user",
        "simulated": False,
    }

    def resolve(token):
        assert token == TOKEN
        return identity

    monkeypatch.setattr(
        accounts,
        "get_account_session",
        resolve,
    )

    assert browser.restore_browser_session(
        request()
    ) == identity


@pytest.mark.parametrize(
    "code,status",
    [
        ("UNAUTHENTICATED", 401),
        ("DEVICE_UNAVAILABLE", 403),
        ("DEVICE_BINDING_INVALID", 403),
    ],
)
def test_authoritative_rejection_preserved(
    monkeypatch, code, status
):
    def reject(token):
        raise accounts.AccountError(
            code, "Session refused.", status
        )

    monkeypatch.setattr(
        accounts,
        "get_account_session",
        reject,
    )

    with pytest.raises(accounts.AccountError) as error:
        browser.restore_browser_session(request())

    assert error.value.code == code
    assert error.value.status_code == status


def test_issue_valid_session(monkeypatch):
    monkeypatch.setattr(
        accounts,
        "get_account_session",
        lambda token: {"simulated": False},
    )

    response = Response()

    browser.issue_browser_session(
        request(),
        response,
        TOKEN,
        remaining_seconds=1200,
    )

    cookie = response.headers["set-cookie"].lower()

    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "max-age=1200" in cookie
    assert response.headers["cache-control"] == "no-store"


def test_invalid_session_does_not_issue_cookie(monkeypatch):
    def reject(token):
        raise accounts.AccountError(
            "UNAUTHENTICATED",
            "Session refused.",
            401,
        )

    monkeypatch.setattr(
        accounts,
        "get_account_session",
        reject,
    )

    response = Response()

    with pytest.raises(accounts.AccountError):
        browser.issue_browser_session(
            request(),
            response,
            TOKEN,
            remaining_seconds=1200,
        )

    assert "set-cookie" not in response.headers


def test_simulated_identity_does_not_issue_cookie(monkeypatch):
    monkeypatch.setattr(
        accounts,
        "get_account_session",
        lambda token: {"simulated": True},
    )

    response = Response()

    with pytest.raises(accounts.AccountError):
        browser.issue_browser_session(
            request(),
            response,
            TOKEN,
            remaining_seconds=1200,
        )

    assert "set-cookie" not in response.headers


def test_logout_revokes_session(monkeypatch):
    revoked = []

    def logout(token):
        revoked.append(token)
        return {"signedOut": True}

    monkeypatch.setattr(
        accounts,
        "logout_account",
        logout,
    )

    response = Response()

    assert browser.logout_browser_session(
        request(), response
    ) == {"signedOut": True}

    assert revoked == [TOKEN]

    cookies = response.headers.getlist("set-cookie")

    assert len(cookies) == 1
    assert cookies[0].startswith(SESSION_COOKIE + "=")
    assert "max-age=0" in cookies[0].lower()


def test_logout_failure_not_reported_as_success(monkeypatch):
    def reject(token):
        raise accounts.AccountError(
            "DEPENDENCY_UNAVAILABLE",
            "Unavailable.",
            503,
        )

    monkeypatch.setattr(
        accounts,
        "logout_account",
        reject,
    )

    response = Response()

    with pytest.raises(accounts.AccountError):
        browser.logout_browser_session(
            request(), response
        )

    assert "set-cookie" not in response.headers
