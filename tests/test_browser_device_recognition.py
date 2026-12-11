
from types import SimpleNamespace

import pytest

from fastapi import Response

from app import account_service as accounts
from app import browser_authentication as browser
from app import browser_device_recognition as recognition
from app import device_onboarding_service as onboarding


USER = "usr_test_account"
OTHER_USER = "usr_other_account"

DEVICE = "dev_12345678-1234-1234-1234-123456789abc"

TOKEN = "A" * 43
REPLACEMENT = "B" * 43
CREDENTIAL = "C" * 43

IDENTITY = {
    "userId": USER,
    "deviceId": None,
    "simulated": False,
}

BOUND_IDENTITY = {
    **IDENTITY,
    "deviceId": DEVICE,
    "sessionContext": browser.session_context(
        REPLACEMENT
    ),
    "sessionExpiresAt": "2026-12-08T12:00:00Z",
    "expiresIn": 1200,
}


def request(recognised=True, user=USER):
    cookies = {}

    if recognised:
        cookies[recognition.cookie_name(user)] = (
            DEVICE + "." + CREDENTIAL
        )

    return SimpleNamespace(cookies=cookies)


@pytest.fixture(autouse=True)
def configure(monkeypatch):
    monkeypatch.setattr(
        browser,
        "require_browser_request",
        lambda request: None,
    )

    monkeypatch.setattr(
        browser,
        "browser_secure",
        lambda: True,
    )

    monkeypatch.setattr(
        browser,
        "read_browser_session",
        lambda request: TOKEN,
    )

    monkeypatch.setattr(
        accounts,
        "get_account_session",
        lambda token: IDENTITY,
    )

    monkeypatch.setattr(
        browser,
        "issue_authoritative_session",
        lambda request, response, token: BOUND_IDENTITY,
    )


def test_account_cookie_names_are_distinct():
    assert recognition.cookie_name(USER) != (
        recognition.cookie_name(OTHER_USER)
    )


def test_other_account_cookie_not_selected():
    req = request(user=OTHER_USER)

    assert recognition.read_recognition(
        req, USER
    ) is None

    assert not recognition.recognition_available(
        req, USER
    )


def test_valid_recognition():
    assert recognition.read_recognition(
        request(), USER
    ) == (DEVICE, CREDENTIAL)


def test_missing_recognition():
    assert recognition.read_recognition(
        request(False), USER
    ) is None


def test_malformed_recognition_rejected():
    req = request()

    req.cookies[
        recognition.cookie_name(USER)
    ] = "invalid"

    with pytest.raises(accounts.AccountError):
        recognition.read_recognition(req, USER)


def test_recognition_cookie_protection():
    response = Response()

    recognition.set_recognition(
        request(),
        response,
        USER,
        DEVICE,
        CREDENTIAL,
    )

    cookie = response.headers["set-cookie"].lower()

    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=strict" in cookie
    assert "max-age=2592000" in cookie
    assert "path=/api" in cookie
    assert "domain=" not in cookie


def test_registration_persists_recognition(monkeypatch):
    calls = []

    def register(**kwargs):
        calls.append(kwargs)

        return {
            "deviceId": DEVICE,
            "accessToken": REPLACEMENT,
            "tokenType": "Bearer",
            "deviceRecognitionCredential": CREDENTIAL,
            "verificationAccessGranted": False,
        }

    monkeypatch.setattr(
        onboarding,
        "register_account_device",
        register,
    )

    response = Response()

    result = recognition.register_browser_device(
        request(False),
        response,
        device_name="Test laptop",
        device_type="laptop",
    )

    assert calls == [{
        "token": TOKEN,
        "device_name": "Test laptop",
        "device_type": "laptop",
    }]

    assert result["deviceId"] == DEVICE
    assert "accessToken" not in result
    assert "deviceRecognitionCredential" not in result
    assert "tokenType" not in result
    assert "set-cookie" in response.headers


def test_existing_recognition_blocks_duplicate_registration(
    monkeypatch
):
    def unexpected(**kwargs):
        pytest.fail("Duplicate registration attempted.")

    monkeypatch.setattr(
        onboarding,
        "register_account_device",
        unexpected,
    )

    with pytest.raises(accounts.AccountError) as error:
        recognition.register_browser_device(
            request(),
            Response(),
            device_name="Test laptop",
            device_type="laptop",
        )

    assert error.value.code == "DEVICE_RECOGNITION_EXISTS"


def test_returning_device_uses_existing_binding(monkeypatch):
    calls = []

    def bind(**kwargs):
        calls.append(kwargs)

        return {
            "accessToken": REPLACEMENT,
            "tokenType": "Bearer",
            "device": {"deviceId": DEVICE},
            "verificationAccessGranted": False,
        }

    monkeypatch.setattr(
        onboarding,
        "bind_existing_account_device",
        bind,
    )

    result = recognition.bind_browser_device(
        request(),
        Response(),
    )

    assert calls == [{
        "token": TOKEN,
        "device_id": DEVICE,
        "device_credential": CREDENTIAL,
    }]

    assert "accessToken" not in result
    assert "tokenType" not in result
    assert result["verificationAccessGranted"] is False


def test_missing_recognition_blocks_binding(monkeypatch):
    def unexpected(**kwargs):
        pytest.fail("Unexpected binding attempt.")

    monkeypatch.setattr(
        onboarding,
        "bind_existing_account_device",
        unexpected,
    )

    with pytest.raises(accounts.AccountError) as error:
        recognition.bind_browser_device(
            request(False),
            Response(),
        )

    assert error.value.code == "DEVICE_RECOGNITION_REQUIRED"


@pytest.mark.parametrize(
    "code",
    [
        "DEVICE_UNAVAILABLE",
        "DEVICE_BINDING_INVALID",
        "INVALID_DEVICE_CREDENTIAL",
    ],
)
def test_authoritative_binding_rejection_preserved(
    monkeypatch, code
):
    def reject(**kwargs):
        raise accounts.AccountError(
            code,
            "Device binding refused.",
            403,
        )

    monkeypatch.setattr(
        onboarding,
        "bind_existing_account_device",
        reject,
    )

    response = Response()

    with pytest.raises(accounts.AccountError) as error:
        recognition.bind_browser_device(
            request(),
            response,
        )

    assert error.value.code == code
    assert "set-cookie" not in response.headers


def test_rotated_identity_mismatch_revoked(monkeypatch):
    revoked = []

    monkeypatch.setattr(
        onboarding,
        "bind_existing_account_device",
        lambda **kwargs: {
            "accessToken": REPLACEMENT,
            "device": {"deviceId": DEVICE},
        },
    )

    monkeypatch.setattr(
        browser,
        "issue_authoritative_session",
        lambda *args: {
            **BOUND_IDENTITY,
            "userId": OTHER_USER,
        },
    )

    monkeypatch.setattr(
        accounts,
        "logout_account",
        lambda token: revoked.append(token),
    )

    with pytest.raises(accounts.AccountError):
        recognition.bind_browser_device(
            request(),
            Response(),
        )

    assert revoked == [REPLACEMENT]
