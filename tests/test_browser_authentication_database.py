
"""Real SQLite and HTTP regression for browser authentication."""

from contextlib import closing
from datetime import datetime, timedelta, timezone
import inspect
import sqlite3

import pytest

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app import database
from app import account_service as accounts
from app import browser_authentication as browser
from app import browser_device_recognition as recognition

from app.account_api import create_account_router
from app.device_api import create_device_router
from app.account_authentication import (
    AccountAuthenticationService,
)
from app.browser_session_security import SESSION_COOKIE


ORIGIN = "https://deepproof.test"

EMAIL = "browser-regression@example.com"
PASSWORD = "DeepProof-Test-Password!2026"
NEW_PASSWORD = "DeepProof-New-Password!2026"

AUTH = "/api/auth"
DEVICES = "/api/account/devices"

BASE_HEADERS = {
    "Origin": ORIGIN,
    "Sec-Fetch-Site": "same-origin",
    "X-DeepProof-Browser": "1",
}


def headers(context=None):
    result = dict(BASE_HEADERS)

    if context is not None:
        result[
            "X-DeepProof-Session-Context"
        ] = context

    return result


def require_status(response, expected):
    if response.status_code != expected:
        try:
            detail = response.json().get(
                "detail", {}
            )

            code = (
                detail.get("code", "UNKNOWN")
                if isinstance(detail, dict)
                else "UNKNOWN"
            )

        except Exception:
            code = "UNKNOWN"

        pytest.fail(
            f"Expected HTTP {expected}; "
            f"received {response.status_code}; "
            f"error code: {code}"
        )

    return response.json()


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    target = (
        tmp_path / "browser-authentication.sqlite3"
    ).resolve()

    original = database.DATABASE_PATH.resolve()

    assert target != original
    assert target.parent == tmp_path.resolve()
    assert not target.exists()

    monkeypatch.setenv(
        "DEEPPROOF_DB_PATH",
        str(target),
    )

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        target,
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    monkeypatch.setenv(
        "DEEPPROOF_BROWSER_AUTH",
        "1",
    )

    monkeypatch.setenv(
        "DEEPPROOF_BROWSER_ORIGIN",
        ORIGIN,
    )

    monkeypatch.delenv(
        "DEEPPROOF_BROWSER_LOCAL_HTTP",
        raising=False,
    )

    # Resolve the project's existing database
    # initialization function without modifying it.
    initializer = None

    for name in (
        "initialize_database",
        "init_database",
        "init_db",
    ):
        candidate = getattr(
            database, name, None
        )

        if callable(candidate):
            try:
                inspect.signature(
                    candidate
                ).bind()
            except TypeError:
                continue

            initializer = candidate
            break

    if initializer is None:
        pytest.fail(
            "No supported database initializer found."
        )

    # Confirm the actual connection is isolated
    # before executing any schema initialization.
    with closing(
        database.get_connection()
    ) as conn:
        rows = conn.execute(
            "PRAGMA database_list"
        ).fetchall()

        main_path = next(
            row[2]
            for row in rows
            if row[1] == "main"
        )

        from pathlib import Path

        assert Path(
            main_path
        ).resolve() == target

    initializer()

    assert target.exists()

    with sqlite3.connect(target) as conn:
        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        tables = {
            row[0]
            for row in conn.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                """
            )
        }

        assert {
            "account_credentials",
            "account_sessions",
            "account_devices",
            "account_device_credentials",
            "account_session_devices",
        }.issubset(tables)

    yield target

    with sqlite3.connect(target) as conn:
        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


@pytest.fixture
def client(isolated_database):
    app = FastAPI()

    app.include_router(
        create_account_router()
    )

    app.include_router(
        create_device_router()
    )

    @app.get("/api/test/protected")
    def protected_probe(request: Request):
        identity = (
            AccountAuthenticationService()
            .authenticate(request)
        )

        return {
            "userId": identity.user_id,
            "deviceId": identity.device_id,
        }

    with TestClient(
        app,
        base_url=ORIGIN,
    ) as instance:
        yield instance


def register_account(
    client,
    email=EMAIL,
    password=PASSWORD,
):
    response = client.post(
        AUTH + "/register",
        json={
            "fullName": "Browser Regression",
            "email": email,
            "password": password,
            "confirmPassword": password,
        },
    )

    assert response.status_code in (200, 201)

    return response.json()


def login(
    client,
    email=EMAIL,
    password=PASSWORD,
):
    response = client.post(
        AUTH + "/login",
        json={
            "email": email,
            "password": password,
        },
        headers=headers(),
    )

    result = require_status(response, 200)

    assert "accessToken" not in result
    assert "deviceRecognitionCredential" not in result
    assert result["simulated"] is False
    assert len(result["sessionContext"]) == 64

    return result


def restore(client, context=None):
    return require_status(
        client.get(
            AUTH + "/session",
            headers=headers(context),
        ),
        200,
    )


def register_device(client, context):
    response = client.post(
        DEVICES + "/register",
        json={
            "deviceName": "Regression laptop",
            "deviceType": "laptop",
        },
        headers=headers(context),
    )

    result = require_status(response, 201)

    assert "accessToken" not in result
    assert "deviceRecognitionCredential" not in result

    return result


def bind_device(client, context):
    response = client.post(
        DEVICES + "/bind",
        json={},
        headers=headers(context),
    )

    result = require_status(response, 200)

    assert "accessToken" not in result
    assert "deviceRecognitionCredential" not in result

    return result


def logout(client, context):
    return require_status(
        client.delete(
            AUTH + "/session",
            headers=headers(context),
        ),
        200,
    )


def device_count(path):
    with sqlite3.connect(path) as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM account_devices"
        ).fetchone()[0]


def test_real_account_login_and_restore(client):
    register_account(client)

    result = login(client)

    assert result["deviceId"] is None
    assert result["deviceRecognitionAvailable"] is False

    restored = restore(client)

    assert restored["userId"] == result["userId"]
    assert restored["sessionContext"] == (
        result["sessionContext"]
    )


def test_authoritative_expiry_matches_database(
    client,
    isolated_database,
):
    register_account(client)

    result = login(client)

    with sqlite3.connect(
        isolated_database
    ) as conn:
        expiry = conn.execute(
            """
            SELECT expires_at
            FROM account_sessions
            WHERE revoked_at IS NULL
            """
        ).fetchone()[0]

    assert result["sessionExpiresAt"] == expiry

    assert 0 < result["expiresIn"] <= 3600

    restored = restore(client)

    assert restored["sessionExpiresAt"] == expiry


def test_real_device_registration(
    client,
    isolated_database,
):
    register_account(client)

    account = login(client)

    device = register_device(
        client,
        account["sessionContext"],
    )

    assert device_count(
        isolated_database
    ) == 1

    assert device["sessionContext"] != (
        account["sessionContext"]
    )

    assert device["verificationAccessGranted"] is False

    restored = restore(
        client,
        device["sessionContext"],
    )

    assert restored["deviceId"] == device["deviceId"]

    assert restored["deviceRecognitionAvailable"] is True

    assert recognition.cookie_name(
        account["userId"]
    ) in client.cookies


def test_returning_device_does_not_register_again(
    client,
    isolated_database,
):
    register_account(client)

    account = login(client)

    device = register_device(
        client,
        account["sessionContext"],
    )

    logout(
        client,
        device["sessionContext"],
    )

    assert SESSION_COOKIE not in client.cookies

    assert recognition.cookie_name(
        account["userId"]
    ) in client.cookies

    returning = login(client)

    assert returning[
        "deviceRecognitionAvailable"
    ] is True

    bound = bind_device(
        client,
        returning["sessionContext"],
    )

    assert bound["device"]["deviceId"] == (
        device["deviceId"]
    )

    assert device_count(
        isolated_database
    ) == 1

    restored = restore(
        client,
        bound["sessionContext"],
    )

    assert restored["deviceId"] == device["deviceId"]


def test_duplicate_registration_blocked(
    client,
    isolated_database,
):
    register_account(client)

    account = login(client)

    device = register_device(
        client,
        account["sessionContext"],
    )

    logout(
        client,
        device["sessionContext"],
    )

    returning = login(client)

    response = client.post(
        DEVICES + "/register",
        json={
            "deviceName": "Duplicate laptop",
            "deviceType": "laptop",
        },
        headers=headers(
            returning["sessionContext"]
        ),
    )

    error = require_status(response, 409)

    assert error["detail"]["code"] == (
        "DEVICE_RECOGNITION_EXISTS"
    )

    assert device_count(
        isolated_database
    ) == 1


def test_stale_context_after_device_rotation(client):
    register_account(client)

    account = login(client)

    device = register_device(
        client,
        account["sessionContext"],
    )

    response = client.get(
        DEVICES,
        headers=headers(
            account["sessionContext"]
        ),
    )

    error = require_status(response, 409)

    assert error["detail"]["code"] == (
        "SESSION_CONTEXT_CHANGED"
    )

    require_status(
        client.get(
            DEVICES,
            headers=headers(
                device["sessionContext"]
            ),
        ),
        200,
    )


def test_cross_account_stale_tab_rejected(client):
    register_account(client)

    register_account(
        client,
        email="second-regression@example.com",
    )

    first = login(client)

    second = login(
        client,
        email="second-regression@example.com",
    )

    assert first["userId"] != second["userId"]

    response = client.get(
        DEVICES,
        headers=headers(
            first["sessionContext"]
        ),
    )

    require_status(response, 409)

    restored = restore(
        client,
        second["sessionContext"],
    )

    assert restored["userId"] == second["userId"]


def test_account_specific_recognition(
    client,
    isolated_database,
):
    register_account(client)

    register_account(
        client,
        email="second-regression@example.com",
    )

    first = login(client)

    device = register_device(
        client,
        first["sessionContext"],
    )

    logout(
        client,
        device["sessionContext"],
    )

    second = login(
        client,
        email="second-regression@example.com",
    )

    assert second[
        "deviceRecognitionAvailable"
    ] is False

    response = client.post(
        DEVICES + "/bind",
        json={},
        headers=headers(
            second["sessionContext"]
        ),
    )

    require_status(response, 409)

    assert device_count(
        isolated_database
    ) == 1


def test_untrusted_device_cannot_access_protected_api(
    client,
):
    register_account(client)

    account = login(client)

    device = register_device(
        client,
        account["sessionContext"],
    )

    response = client.get(
        "/api/test/protected",
        headers=headers(
            device["sessionContext"]
        ),
    )

    require_status(response, 403)


def test_expired_session_rejected(
    client,
    isolated_database,
):
    register_account(client)

    account = login(client)

    now = datetime.now(timezone.utc)

    created = (
        now - timedelta(hours=1, seconds=10)
    ).isoformat(
        timespec="microseconds"
    ).replace("+00:00", "Z")

    expired = (
        now - timedelta(seconds=10)
    ).isoformat(
        timespec="microseconds"
    ).replace("+00:00", "Z")

    assert created < expired

    with sqlite3.connect(
        isolated_database
    ) as conn:
        updated = conn.execute(
            """
            UPDATE account_sessions
            SET created_at = ?,
                expires_at = ?
            WHERE revoked_at IS NULL
            """,
            (created, expired),
        )

        assert updated.rowcount == 1

        stored = conn.execute(
            """
            SELECT created_at, expires_at
            FROM account_sessions
            WHERE revoked_at IS NULL
            """
        ).fetchone()

        assert stored[0] == created
        assert stored[1] == expired
        assert stored[0] < stored[1]

        expiry_time = datetime.fromisoformat(
            stored[1].replace("Z", "+00:00")
        )

        assert expiry_time < datetime.now(
            timezone.utc
        )

    response = client.get(
        AUTH + "/session",
        headers=headers(
            account["sessionContext"]
        ),
    )

    require_status(response, 401)


def test_logout_revokes_database_session(
    client,
    isolated_database,
):
    register_account(client)

    account = login(client)

    token = client.cookies.get(
        SESSION_COOKIE
    )

    logout(
        client,
        account["sessionContext"],
    )

    with sqlite3.connect(
        isolated_database
    ) as conn:
        revoked = conn.execute(
            """
            SELECT revoked_at
            FROM account_sessions
            """
        ).fetchone()[0]

    assert revoked is not None

    # Reintroduce the revoked credential to
    # prove server-side revocation is effective.
    client.cookies.set(
        SESSION_COOKIE,
        token,
    )

    response = client.get(
        AUTH + "/session",
        headers=headers(
            account["sessionContext"]
        ),
    )

    require_status(response, 401)


def test_password_change_revokes_session(
    client,
    isolated_database,
):
    register_account(client)

    account = login(client)

    response = client.post(
        AUTH + "/change-password",
        json={
            "currentPassword": PASSWORD,
            "newPassword": NEW_PASSWORD,
            "confirmPassword": NEW_PASSWORD,
        },
        headers=headers(
            account["sessionContext"]
        ),
    )

    result = require_status(response, 200)

    assert result["passwordChanged"] is True
    assert SESSION_COOKIE not in client.cookies

    with sqlite3.connect(
        isolated_database
    ) as conn:
        active = conn.execute(
            """
            SELECT COUNT(*)
            FROM account_sessions
            WHERE revoked_at IS NULL
            """
        ).fetchone()[0]

    assert active == 0

    old_password = client.post(
        AUTH + "/login",
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
        headers=headers(),
    )

    require_status(old_password, 401)

    result = login(
        client,
        password=NEW_PASSWORD,
    )

    assert result["userId"] == account["userId"]


def test_compromised_device_cannot_bind_again(
    client,
    isolated_database,
):
    register_account(client)

    account = login(client)

    device = register_device(
        client,
        account["sessionContext"],
    )

    response = client.post(
        DEVICES
        + "/"
        + device["deviceId"]
        + "/compromise",
        headers=headers(
            device["sessionContext"]
        ),
    )

    result = require_status(response, 200)

    assert result["sessionInvalidated"] is True

    with sqlite3.connect(
        isolated_database
    ) as conn:
        revoked = conn.execute(
            """
            SELECT revoked_at
            FROM account_device_credentials
            WHERE device_id = ?
            """,
            (device["deviceId"],),
        ).fetchone()[0]

    assert revoked is not None

    returning = login(client)

    response = client.post(
        DEVICES + "/bind",
        json={},
        headers=headers(
            returning["sessionContext"]
        ),
    )

    require_status(response, 403)

    assert device_count(
        isolated_database
    ) == 1


def test_legacy_bearer_authentication_preserved(
    client,
):
    register_account(client)

    response = client.post(
        AUTH + "/login",
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
    )

    result = require_status(response, 200)

    assert result["tokenType"] == "Bearer"
    assert "accessToken" in result
    assert "set-cookie" not in response.headers

    restored = require_status(
        client.get(
            AUTH + "/session",
            headers={
                "Authorization": (
                    "Bearer "
                    + result["accessToken"]
                ),
            },
        ),
        200,
    )

    assert restored["userId"] == result["userId"]


def test_foreign_origin_cannot_use_cookie(client):
    register_account(client)

    account = login(client)

    foreign_headers = headers(
        account["sessionContext"]
    )

    foreign_headers["Origin"] = (
        "https://foreign.example"
    )

    response = client.get(
        DEVICES,
        headers=foreign_headers,
    )

    require_status(response, 403)


def test_mixed_authentication_rejected(client):
    register_account(client)

    account = login(client)

    mixed_headers = headers(
        account["sessionContext"]
    )

    mixed_headers["Authorization"] = (
        "Bearer " + "A" * 43
    )

    response = client.get(
        DEVICES,
        headers=mixed_headers,
    )

    require_status(response, 400)


def test_recognition_credential_not_stored_in_plaintext(
    client,
    isolated_database,
):
    register_account(client)

    account = login(client)

    device = register_device(
        client,
        account["sessionContext"],
    )

    cookie = client.cookies.get(
        recognition.cookie_name(
            account["userId"]
        )
    )

    credential = cookie.split(".", 1)[1]

    import hashlib

    expected_hash = hashlib.sha256(
        credential.encode("ascii")
    ).hexdigest()

    with sqlite3.connect(
        isolated_database
    ) as conn:
        stored = conn.execute(
            """
            SELECT credential_hash
            FROM account_device_credentials
            WHERE device_id = ?
            """,
            (device["deviceId"],),
        ).fetchone()[0]

    assert stored != credential
    assert stored == expected_hash
