
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import database
from app.account_authentication import AccountAuthenticationService
from app.account_integration import (
    build_onboarding_hooks,
    install_account_routes,
)
from app.integrated_database import initialize_integrated_database


@pytest.fixture
def http_runtime(tmp_path, monkeypatch):
    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "account-http.sqlite3",
    )

    initialize_integrated_database()

    calls = []

    def provision(*, connection, member_id, expires_at):
        assert connection.in_transaction

        calls.append({
            "member_id": member_id,
            "expires_at": expires_at,
        })

    hooks = build_onboarding_hooks(
        provision_credential=provision,
    )

    application = FastAPI()

    install_account_routes(
        application,
        authentication_service=AccountAuthenticationService(),
        hooks=hooks,
    )

    with TestClient(application) as client:
        yield client, calls

    with database.transaction() as connection:
        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def register_and_login(client):
    password = "Synthetic-Integration-Password!2026"

    registered = client.post(
        "/api/auth/register",
        json={
            "fullName": "Synthetic Integration User",
            "email": "integration@example.test",
            "password": password,
            "confirmPassword": password,
        },
    )

    assert registered.status_code == 201
    assert registered.headers["cache-control"] == "no-store"

    logged_in = client.post(
        "/api/auth/login",
        json={
            "email": "integration@example.test",
            "password": password,
        },
    )

    assert logged_in.status_code == 200
    assert logged_in.headers["cache-control"] == "no-store"

    token = logged_in.json()["accessToken"]

    assert isinstance(token, str)
    assert token

    return {"Authorization": "Bearer " + token}


def register_device(client, headers):
    result = client.post(
        "/api/account/devices/register",
        headers=headers,
        json={
            "deviceName": "Synthetic Test Device",
            "deviceType": "DESKTOP",
        },
    )

    assert result.status_code == 201
    assert result.headers["cache-control"] == "no-store"

    return result.json()


def test_http_registration_login_and_session(http_runtime):
    client, calls = http_runtime

    headers = register_and_login(client)

    session = client.get(
        "/api/auth/session",
        headers=headers,
    )

    assert session.status_code == 200
    assert session.headers["cache-control"] == "no-store"
    assert calls == []

    with database.transaction() as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0] == 1


def test_http_device_registration(http_runtime):
    client, calls = http_runtime

    headers = register_and_login(client)

    registered = register_device(client, headers)

    new_token = registered["accessToken"]

    assert isinstance(new_token, str)
    assert new_token
    assert new_token != headers["Authorization"].removeprefix("Bearer ")

    rejected = client.get(
        "/api/account/devices",
        headers=headers,
    )

    assert rejected.status_code == 401

    rotated_headers = {
        "Authorization": "Bearer " + new_token,
    }

    devices = client.get(
        "/api/account/devices",
        headers=rotated_headers,
    )

    assert devices.status_code == 200
    assert len(devices.json()["devices"]) == 1
    assert calls == []


def test_http_unauthenticated_access(http_runtime):
    client, calls = http_runtime

    for path in (
        "/api/auth/session",
        "/api/account/devices",
        "/api/account/identity",
    ):
        response = client.get(path)

        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store"

    assert calls == []


def test_http_logout_revokes_session(http_runtime):
    client, calls = http_runtime

    headers = register_and_login(client)

    result = client.delete(
        "/api/auth/session",
        headers=headers,
    )

    assert result.status_code == 200

    for path in (
        "/api/auth/session",
        "/api/account/devices",
        "/api/account/identity",
    ):
        response = client.get(path, headers=headers)

        assert response.status_code == 401

    assert calls == []


def test_http_invalid_registration_is_sanitized(http_runtime):
    client, calls = http_runtime

    result = client.post(
        "/api/auth/register",
        json={
            "unexpectedField": "synthetic-invalid-input",
        },
    )

    assert result.status_code == 422
    assert result.headers["cache-control"] == "no-store"

    assert "synthetic-invalid-input" not in result.text

    with database.transaction() as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0] == 0

    assert calls == []


def test_http_oversized_registration_rejected(http_runtime):
    client, calls = http_runtime

    result = client.post(
        "/api/auth/register",
        json={"fullName": "x" * 20000},
    )

    assert result.status_code == 413
    assert result.headers["cache-control"] == "no-store"

    with database.transaction() as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0] == 0

    assert calls == []
