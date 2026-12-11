
from types import SimpleNamespace

import pytest

from fastapi import HTTPException

from app import account_service as accounts
from app import browser_authentication as browser
from app import account_api
from app import account_authentication as protected

from app.browser_session_security import SESSION_COOKIE


TOKEN = "A" * 43
OTHER_TOKEN = "B" * 43

ORIGIN = "https://deepproof.example"


def request(
    token=TOKEN,
    context=None,
    browser_mode=True,
    authorization=None,
    method="POST",
    origin=ORIGIN,
):
    headers = {
        "origin": origin,
        "sec-fetch-site": "same-origin",
    }

    if browser_mode:
        headers["x-deepproof-browser"] = "1"

    if context is not None:
        headers[
            browser.SESSION_CONTEXT_HEADER
        ] = context

    if authorization is not None:
        headers["authorization"] = authorization

    return SimpleNamespace(
        method=method,
        headers=headers,
        cookies={SESSION_COOKIE: token},
    )


@pytest.fixture(autouse=True)
def configure(monkeypatch):
    monkeypatch.setenv(
        "DEEPPROOF_BROWSER_AUTH", "1"
    )

    monkeypatch.setenv(
        "DEEPPROOF_BROWSER_ORIGIN", ORIGIN
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    monkeypatch.setattr(
        accounts,
        "_require_account_mode",
        lambda: None,
    )


def test_context_is_not_bearer_token():
    context = browser.session_context(TOKEN)

    assert context != TOKEN
    assert len(context) == 64


def test_context_not_database_token_hash():
    assert browser.session_context(TOKEN) != (
        accounts._token_hash(TOKEN)
    )


def test_context_changes_after_rotation():
    assert browser.session_context(TOKEN) != (
        browser.session_context(OTHER_TOKEN)
    )


def test_correct_context_accepted():
    req = request(
        context=browser.session_context(TOKEN)
    )

    assert browser.read_browser_session(req) == TOKEN


def test_missing_context_rejected():
    with pytest.raises(accounts.AccountError) as error:
        browser.read_browser_session(request())

    assert error.value.code == "SESSION_CONTEXT_CHANGED"


def test_stale_tab_context_rejected():
    req = request(
        token=OTHER_TOKEN,
        context=browser.session_context(TOKEN),
    )

    with pytest.raises(accounts.AccountError) as error:
        browser.read_browser_session(req)

    assert error.value.code == "SESSION_CONTEXT_CHANGED"
    assert error.value.status_code == 409


def test_mixed_authentication_rejected():
    req = request(
        context=browser.session_context(TOKEN),
        authorization="Bearer " + TOKEN,
    )

    with pytest.raises(accounts.AccountError) as error:
        browser.read_browser_session(req)

    assert error.value.code == "AMBIGUOUS_AUTHENTICATION"


def test_explicit_browser_transport_required():
    with pytest.raises(accounts.AccountError):
        browser.read_browser_session(
            request(browser_mode=False)
        )


def test_account_api_cookie_transport():
    req = request(
        context=browser.session_context(TOKEN)
    )

    assert account_api._bearer(req) == TOKEN


def test_account_api_legacy_transport():
    req = request(
        browser_mode=False,
        authorization="Bearer " + OTHER_TOKEN,
    )

    assert account_api._bearer(req) == OTHER_TOKEN


def test_protected_api_cookie_transport():
    req = request(
        context=browser.session_context(TOKEN)
    )

    assert protected._bearer(req) == TOKEN


def test_protected_api_legacy_transport():
    req = request(
        browser_mode=False,
        authorization="Bearer " + OTHER_TOKEN,
    )

    assert protected._bearer(req) == OTHER_TOKEN


def test_protected_service_reuses_authoritative_authentication(
    monkeypatch
):
    calls = []
    identity = object()

    def authenticate(*, token):
        calls.append(token)
        return identity

    monkeypatch.setattr(
        protected,
        "authenticate_account_token",
        authenticate,
    )

    req = request(
        context=browser.session_context(TOKEN)
    )

    result = protected.AccountAuthenticationService().authenticate(
        req
    )

    assert result is identity
    assert calls == [TOKEN]


def test_protected_service_preserves_trust_rejection(
    monkeypatch
):
    def reject(*, token):
        raise accounts.AccountError(
            "TRUSTED_DEVICE_REQUIRED",
            "Trusted device required.",
            403,
        )

    monkeypatch.setattr(
        protected,
        "authenticate_account_token",
        reject,
    )

    req = request(
        context=browser.session_context(TOKEN)
    )

    with pytest.raises(HTTPException) as error:
        protected.AccountAuthenticationService().authenticate(
            req
        )

    assert error.value.status_code == 403

    assert error.value.detail["code"] == (
        "TRUSTED_DEVICE_REQUIRED"
    )


def test_foreign_origin_rejected_even_with_valid_context():
    req = request(
        context=browser.session_context(TOKEN),
        origin="https://foreign.example",
    )

    with pytest.raises(accounts.AccountError):
        protected._bearer(req)


def test_invalid_context_does_not_reach_protected_service(
    monkeypatch
):
    def unexpected(**kwargs):
        pytest.fail(
            "Stale context reached authoritative service."
        )

    monkeypatch.setattr(
        protected,
        "authenticate_account_token",
        unexpected,
    )

    with pytest.raises(HTTPException) as error:
        protected.AccountAuthenticationService().authenticate(
            request(context="invalid")
        )

    assert error.value.status_code == 409


def test_cookie_does_not_replace_invalid_legacy_bearer():
    req = request(
        browser_mode=False,
        authorization="invalid",
    )

    with pytest.raises(accounts.AccountError):
        protected._bearer(req)


def test_context_free_bootstrap_restoration(monkeypatch):
    monkeypatch.setattr(
        accounts,
        "get_account_session",
        lambda token: {
            "userId": "test-user",
            "simulated": False,
        },
    )

    monkeypatch.setattr(
        browser,
        "session_metadata",
        lambda token: {
            "sessionContext": browser.session_context(token),
            "sessionExpiresAt": "2026-12-08T12:00:00Z",
            "expiresIn": 1200,
        },
    )

    result = browser.restore_browser_session(
        request(method="GET")
    )

    assert result["userId"] == "test-user"

    assert result["sessionContext"] == (
        browser.session_context(TOKEN)
    )

    assert "accessToken" not in result


def test_stale_context_cannot_restore_another_session():
    req = request(
        method="GET",
        token=OTHER_TOKEN,
        context=browser.session_context(TOKEN),
    )

    with pytest.raises(accounts.AccountError) as error:
        browser.restore_browser_session(req)

    assert error.value.code == "SESSION_CONTEXT_CHANGED"
