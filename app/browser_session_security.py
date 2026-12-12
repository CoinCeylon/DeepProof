
"""Browser credential protection for account-mode authentication.

This module does not grant account, device or circle trust.
Existing authoritative authentication remains responsible
for validating every session and device association.
"""

import re
from urllib.parse import urlsplit

from app.account_service import AccountError


SESSION_COOKIE = "deepproof_session"
DEVICE_COOKIE = "deepproof_device"

SESSION_MAX_AGE = 3600
DEVICE_MAX_AGE = 60 * 60 * 24 * 365

_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
_DEVICE_PATTERN = re.compile(r"dev_[0-9a-f-]{36}")


def validate_token(value):
    if (
        not isinstance(value, str)
        or not _TOKEN_PATTERN.fullmatch(value)
    ):
        raise AccountError(
            "UNAUTHENTICATED",
            "Valid account session required.",
            401,
        )
    return value


def validate_browser_origin(request, allowed_origin):
    """Require an explicitly configured same-origin browser."""

    parsed = urlsplit(allowed_origin)

    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError("Invalid browser origin configuration.")

    if (
        parsed.scheme != "https"
        and parsed.hostname not in (
            "localhost", "127.0.0.1", "::1"
        )
    ):
        raise RuntimeError("HTTPS required outside local development.")

    if request.headers.get("origin") != allowed_origin:
        raise AccountError(
            "BROWSER_ORIGIN_FORBIDDEN",
            "Browser origin is not permitted.",
            403,
        )

    if request.headers.get("sec-fetch-site") not in (
        None, "same-origin"
    ):
        raise AccountError(
            "BROWSER_ORIGIN_FORBIDDEN",
            "Cross-origin browser request refused.",
            403,
        )


def set_session_cookie(response, token, *, max_age, secure=True):
    validate_token(token)

    if (
        type(max_age) is not int
        or not 1 <= max_age <= SESSION_MAX_AGE
    ):
        raise ValueError("Invalid remaining session lifetime.")

    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=max_age,
        path="/api",
        secure=secure,
        httponly=True,
        samesite="strict",
    )

    response.headers["Cache-Control"] = "no-store"


def set_device_cookie(
    response,
    device_id,
    credential,
    *,
    secure=True,
):
    if (
        not isinstance(device_id, str)
        or not _DEVICE_PATTERN.fullmatch(device_id)
        or not isinstance(credential, str)
        or not _TOKEN_PATTERN.fullmatch(credential)
    ):
        raise AccountError(
            "INVALID_DEVICE_CREDENTIAL",
            "Device recognition failed.",
            403,
        )

    response.set_cookie(
        key=DEVICE_COOKIE,
        value=device_id + "." + credential,
        max_age=DEVICE_MAX_AGE,
        path="/api",
        secure=secure,
        httponly=True,
        samesite="strict",
    )

    response.headers["Cache-Control"] = "no-store"


def read_device_cookie(request):
    value = request.cookies.get(DEVICE_COOKIE)

    if value is None:
        return None

    device_id, separator, credential = value.partition(".")

    if (
        not separator
        or not _DEVICE_PATTERN.fullmatch(device_id)
        or not _TOKEN_PATTERN.fullmatch(credential)
    ):
        raise AccountError(
            "INVALID_DEVICE_CREDENTIAL",
            "Device recognition failed.",
            403,
        )

    return device_id, credential


def clear_session_cookie(response, *, secure=True):
    response.delete_cookie(
        key=SESSION_COOKIE,
        path="/api",
        secure=secure,
        httponly=True,
        samesite="strict",
    )

    response.headers["Cache-Control"] = "no-store"


def clear_device_cookie(response, *, secure=True):
    response.delete_cookie(
        key=DEVICE_COOKIE,
        path="/api",
        secure=secure,
        httponly=True,
        samesite="strict",
    )

    response.headers["Cache-Control"] = "no-store"
