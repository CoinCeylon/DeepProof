
"""Opt-in browser authentication transport.

The existing account service remains authoritative.
This module does not establish device or circle trust.
"""

import os
import hashlib
import hmac

from urllib.parse import urlsplit

from app import account_service as accounts

from app.browser_session_security import (
    SESSION_COOKIE,
    validate_token,
    validate_browser_origin,
    set_session_cookie,
    clear_session_cookie,
)


def browser_enabled():
    return (
        os.environ.get("DEEPPROOF_BROWSER_AUTH") == "1"
        and os.environ.get("DEEPPROOF_DEMO_AUTH") != "1"
    )


def browser_origin():
    origin = os.environ.get("DEEPPROOF_BROWSER_ORIGIN")

    if not origin:
        raise RuntimeError(
            "Browser authentication requires an explicit origin."
        )

    parsed = urlsplit(origin)

    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError("Invalid browser origin.")

    if parsed.scheme == "http":
        if (
            parsed.hostname not in (
                "localhost", "127.0.0.1", "::1"
            )
            or os.environ.get(
                "DEEPPROOF_BROWSER_LOCAL_HTTP"
            ) != "1"
        ):
            raise RuntimeError(
                "HTTPS required for browser authentication."
            )

    return origin


def browser_secure():
    return urlsplit(browser_origin()).scheme == "https"


def require_browser_request(request):
    if not browser_enabled():
        raise accounts.AccountError(
            "BROWSER_AUTH_UNAVAILABLE",
            "Browser authentication is unavailable.",
            403,
        )

    accounts._require_account_mode()

    if not is_browser_request(request):
        raise accounts.AccountError(
            "BROWSER_TRANSPORT_REQUIRED",
            "Explicit browser transport required.",
            403,
        )

    if request.headers.get("authorization") is not None:
        raise accounts.AccountError(
            "AMBIGUOUS_AUTHENTICATION",
            "Use one authentication transport.",
            400,
        )

    origin = browser_origin()

    if (
        getattr(request, "method", None) == "GET"
        and request.headers.get("origin") is None
        and request.headers.get("sec-fetch-site") == "same-origin"
        and is_browser_request(request)
    ):
        return

    validate_browser_origin(request, origin)


def read_browser_session(
    request,
    *,
    require_context=True,
):
    """Read a cookie credential and reject stale session contexts."""

    require_browser_request(request)

    if request.headers.get("authorization") is not None:
        raise accounts.AccountError(
            "AMBIGUOUS_AUTHENTICATION",
            "Use one authentication transport.",
            400,
        )

    token = validate_token(
        request.cookies.get(SESSION_COOKIE)
    )

    if require_context:
        supplied = request.headers.get(
            SESSION_CONTEXT_HEADER, ""
        )

        expected = session_context(token)

        if (
            not isinstance(supplied, str)
            or len(supplied) != len(expected)
            or not supplied.isascii()
            or not hmac.compare_digest(
                supplied, expected
            )
        ):
            raise accounts.AccountError(
                "SESSION_CONTEXT_CHANGED",
                "Browser session has changed.",
                409,
            )

    return token


def restore_browser_session(request):
    """Resolve a session using the existing authoritative service."""

    token = read_browser_session(
        request,
        require_context=False,
    )

    supplied = request.headers.get(
        SESSION_CONTEXT_HEADER
    )

    if supplied is not None:
        token = read_browser_session(request)

    identity = accounts.get_account_session(token)
    metadata = session_metadata(token)

    if identity.get("deviceId") is not None:
        accounts.record_account_device_activity(token)

    return {
        **identity,
        **metadata,
    }


def issue_browser_session(
    request,
    response,
    token,
    *,
    remaining_seconds,
):
    """Issue a cookie only for an authoritative valid session."""

    require_browser_request(request)

    validate_token(token)

    identity = accounts.get_account_session(token)

    if identity.get("simulated") is not False:
        raise accounts.AccountError(
            "INVALID_ACCOUNT_IDENTITY",
            "Authoritative account identity required.",
            403,
        )

    set_session_cookie(
        response,
        token,
        max_age=remaining_seconds,
        secure=browser_secure(),
    )

    return identity


def logout_browser_session(request, response):
    """Revoke the browser session without removing device recognition."""

    token = read_browser_session(request)

    result = accounts.logout_account(token)

    clear_session_cookie(
        response,
        secure=browser_secure(),
    )

    return result


BROWSER_HEADER = "x-deepproof-browser"
SESSION_CONTEXT_HEADER = "x-deepproof-session-context"


def session_context(token):
    """Non-bearer context derived separately from the database hash."""

    validate_token(token)

    return hashlib.sha256(
        b"DeepProof:browser-context:v1:"
        + token.encode("ascii")
    ).hexdigest()


def session_metadata(token):
    """Return expiry and context without exposing the bearer credential."""

    from contextlib import closing
    from datetime import datetime
    from app import database

    validate_token(token)

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        accounts._session_account(conn, token)

        row = conn.execute(
            """
            SELECT expires_at
            FROM account_sessions
            WHERE token_hash = ?
              AND revoked_at IS NULL
            """,
            (accounts._token_hash(token),),
        ).fetchone()

        if row is None:
            raise accounts.AccountError(
                "UNAUTHENTICATED",
                "Session unavailable.",
                401,
            )

        expiry = datetime.fromisoformat(
            row["expires_at"].replace("Z", "+00:00")
        )

        remaining = int(
            (expiry - accounts._now()).total_seconds()
        )

        if remaining <= 0:
            raise accounts.AccountError(
                "UNAUTHENTICATED",
                "Session expired.",
                401,
            )

        return {
            "sessionContext": session_context(token),
            "sessionExpiresAt": row["expires_at"],
            "expiresIn": min(
                remaining,
                accounts.SESSION_TTL_SECONDS,
            ),
        }


def is_browser_request(request):
    """Explicit browser transport selection."""

    return request.headers.get(BROWSER_HEADER) == "1"



def issue_authoritative_session(
    request,
    response,
    token,
):
    """Issue a cookie using authoritative remaining lifetime."""

    require_browser_request(request)

    metadata = session_metadata(token)

    identity = issue_browser_session(
        request,
        response,
        token,
        remaining_seconds=metadata["expiresIn"],
    )

    return {
        **identity,
        **metadata,
    }
