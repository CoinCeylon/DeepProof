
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

    from app.circle_api import create_circle_router

    app.include_router(create_circle_router())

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




COMPLETION_URL = "/api/account/onboarding-completion"


def test_completion_requires_authentication(client):
    for operation in (client.get, client.post):
        response = operation(COMPLETION_URL)
        assert response.status_code == 401, response.text


def test_account_without_device_cannot_complete(client):
    register_account(client)
    account = login(client)

    request_headers = headers(account["sessionContext"])

    response = client.get(
        COMPLETION_URL,
        headers=request_headers,
    )

    result = require_status(response, 200)

    assert result == {
        "completed": False,
        "completedAt": None,
        "eligible": False,
    }

    response = client.post(
        COMPLETION_URL,
        headers=request_headers,
    )

    assert response.status_code == 403, response.text


def test_registered_device_without_circle_cannot_complete(client):
    register_account(client)
    account = login(client)

    device = register_device(
        client,
        account["sessionContext"],
    )

    request_headers = headers(device["sessionContext"])

    result = require_status(
        client.get(
            COMPLETION_URL,
            headers=request_headers,
        ),
        200,
    )

    assert result["eligible"] is False
    assert result["completed"] is False
    assert result["completedAt"] is None

    response = client.post(
        COMPLETION_URL,
        headers=request_headers,
    )

    assert response.status_code == 403, response.text


def test_completion_rejects_logged_out_session(client):
    register_account(client)
    account = login(client)

    context = account["sessionContext"]

    logout(client, context)

    for operation in (client.get, client.post):
        response = operation(
            COMPLETION_URL,
            headers=headers(context),
        )

        assert response.status_code == 401, response.text


def test_completion_rejects_foreign_origin(client):
    register_account(client)
    account = login(client)

    request_headers = headers(account["sessionContext"])
    request_headers["Origin"] = "https://foreign.invalid"

    response = client.post(
        COMPLETION_URL,
        headers=request_headers,
    )

    assert response.status_code in (400, 401, 403), response.text


def test_completion_rejects_invalid_session_context(client):
    register_account(client)
    account = login(client)

    request_headers = headers(
        account["sessionContext"] + "-invalid"
    )

    response = client.post(
        COMPLETION_URL,
        headers=request_headers,
    )

    assert response.status_code in (400, 401, 403, 409), response.text


def test_ineligible_requests_do_not_persist_completion(
    client,
    isolated_database,
):
    register_account(client)
    account = login(client)

    response = client.post(
        COMPLETION_URL,
        headers=headers(account["sessionContext"]),
    )

    assert response.status_code == 403, response.text

    with sqlite3.connect(isolated_database) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM account_onboarding_completion"
        ).fetchone()[0]

    assert count == 0

