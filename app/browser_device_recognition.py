
"""Persistent account-scoped browser device recognition.

Recognition credentials remain in HttpOnly cookies.
Existing device onboarding services remain authoritative.
"""

import hashlib
import re

from app import account_service as accounts
from app import browser_authentication as browser
from app import device_onboarding_service as onboarding

from app.browser_session_security import (
    validate_token,
)


DEVICE_MAX_AGE = 60 * 60 * 24 * 30

_DEVICE_PATTERN = re.compile(
    r"dev_[0-9a-f]{8}-[0-9a-f]{4}-"
    r"[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)


def cookie_name(user_id):
    if (
        not isinstance(user_id, str)
        or not user_id
        or len(user_id) > 128
    ):
        raise ValueError("Invalid account identifier.")

    digest = hashlib.sha256(
        user_id.encode("utf-8")
    ).hexdigest()

    return "deepproof_device_" + digest


def _validate_device(device_id, credential):
    if (
        not isinstance(device_id, str)
        or not _DEVICE_PATTERN.fullmatch(device_id)
        or not isinstance(credential, str)
        or not re.fullmatch(
            r"[A-Za-z0-9_-]{43}", credential
        )
    ):
        raise accounts.AccountError(
            "INVALID_DEVICE_CREDENTIAL",
            "Device recognition failed.",
            403,
        )


def read_recognition(request, user_id):
    value = request.cookies.get(
        cookie_name(user_id)
    )

    if value is None:
        return None

    device_id, separator, credential = value.partition(".")

    if not separator:
        raise accounts.AccountError(
            "INVALID_DEVICE_CREDENTIAL",
            "Device recognition failed.",
            403,
        )

    _validate_device(device_id, credential)

    return device_id, credential


def recognition_available(request, user_id):
    """Cookie presence is not proof of device trust."""

    return cookie_name(user_id) in request.cookies


def set_recognition(
    request,
    response,
    user_id,
    device_id,
    credential,
):
    browser.require_browser_request(request)

    _validate_device(device_id, credential)

    response.set_cookie(
        key=cookie_name(user_id),
        value=device_id + "." + credential,
        max_age=DEVICE_MAX_AGE,
        path="/api",
        secure=browser.browser_secure(),
        httponly=True,
        samesite="strict",
    )

    response.headers["Cache-Control"] = "no-store"


def _public_rotation(result, identity):
    public = {
        key: value
        for key, value in result.items()
        if key not in (
            "accessToken",
            "tokenType",
            "deviceRecognitionCredential",
        )
    }

    return {
        **public,
        "sessionContext": identity["sessionContext"],
        "sessionExpiresAt": identity["sessionExpiresAt"],
        "expiresIn": identity["expiresIn"],
    }


def register_browser_device(
    request,
    response,
    *,
    device_name,
    device_type,
):
    token = browser.read_browser_session(request)

    identity = accounts.get_account_session(token)

    if recognition_available(
        request, identity["userId"]
    ):
        raise accounts.AccountError(
            "DEVICE_RECOGNITION_EXISTS",
            "Resolve the recognised device before registering another.",
            409,
        )

    result = onboarding.register_account_device(
        token=token,
        device_name=device_name,
        device_type=device_type,
    )

    replacement = validate_token(
        result["accessToken"]
    )

    refreshed = browser.issue_authoritative_session(
        request,
        response,
        replacement,
    )

    if (
        refreshed["userId"] != identity["userId"]
        or refreshed["deviceId"] != result["deviceId"]
    ):
        accounts.logout_account(replacement)

        raise accounts.AccountError(
            "DEVICE_BINDING_INVALID",
            "Invalid device association.",
            403,
        )

    set_recognition(
        request,
        response,
        identity["userId"],
        result["deviceId"],
        result["deviceRecognitionCredential"],
    )

    return _public_rotation(result, refreshed)


def bind_browser_device(request, response):
    token = browser.read_browser_session(request)

    identity = accounts.get_account_session(token)

    recognised = read_recognition(
        request,
        identity["userId"],
    )

    if recognised is None:
        raise accounts.AccountError(
            "DEVICE_RECOGNITION_REQUIRED",
            "No recognised device is available.",
            409,
        )

    device_id, credential = recognised

    result = onboarding.bind_existing_account_device(
        token=token,
        device_id=device_id,
        device_credential=credential,
    )

    replacement = validate_token(
        result["accessToken"]
    )

    refreshed = browser.issue_authoritative_session(
        request,
        response,
        replacement,
    )

    if (
        refreshed["userId"] != identity["userId"]
        or refreshed["deviceId"] != device_id
    ):
        accounts.logout_account(replacement)

        raise accounts.AccountError(
            "DEVICE_BINDING_INVALID",
            "Invalid device association.",
            403,
        )

    return _public_rotation(result, refreshed)
