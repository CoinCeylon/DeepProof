import pytest

from contextlib import closing
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import database
from app.account_api import create_account_router


PASSWORD = "Example-Account-Password"
NEW_PASSWORD = "Example-Replacement-Password"
EMAIL = "api-account@example.test"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "account-api.db",
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    database.initialize_database()

    application = FastAPI()

    application.include_router(
        create_account_router()
    )

    with TestClient(application) as test_client:
        yield test_client


def register(client, email=EMAIL, **overrides):
    payload = {
        "fullName": "Example User",
        "email": email,
        "password": PASSWORD,
        "confirmPassword": PASSWORD,
    }

    payload.update(overrides)

    return client.post(
        "/api/auth/register",
        json=payload,
    )


def login(client, email=EMAIL, password=PASSWORD):
    return client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )


def headers(token):
    return {
        "Authorization": "Bearer " + token
    }


def signed_in(client):
    assert register(client).status_code == 201

    result = login(client)

    assert result.status_code == 200

    return result.json()["accessToken"]


def change_password(client, token, **overrides):
    payload = {
        "currentPassword": PASSWORD,
        "newPassword": NEW_PASSWORD,
        "confirmPassword": NEW_PASSWORD,
    }

    payload.update(overrides)

    return client.post(
        "/api/auth/change-password",
        headers=headers(token),
        json=payload,
    )


def test_registration(client):
    response = register(client)

    assert response.status_code == 201

    body = response.json()

    assert body["email"] == EMAIL
    assert body["emailVerified"] is False
    assert body["deviceId"] is None
    assert body["circleId"] is None

    assert "password" not in body
    assert "password_hash" not in body

    assert response.headers["Cache-Control"] == "no-store"


def test_duplicate_registration(client):
    assert register(client).status_code == 201

    response = register(client)

    assert response.status_code == 409

    assert response.json()["detail"]["code"] == (
        "EMAIL_ALREADY_REGISTERED"
    )


def test_registration_rejects_role_injection(client):
    response = register(
        client,
        role="CIRCLE_ADMIN",
    )

    assert response.status_code == 422


def test_invalid_registration_does_not_echo_password(client):
    response = register(
        client,
        confirmPassword={"invalid": PASSWORD},
    )

    assert response.status_code == 422
    assert PASSWORD not in response.text


def test_login_and_session(client):
    token = signed_in(client)

    response = client.get(
        "/api/auth/session",
        headers=headers(token),
    )

    assert response.status_code == 200
    assert response.json()["email"] == EMAIL
    assert response.json()["deviceId"] is None


def test_incorrect_login(client):
    register(client)

    response = login(
        client,
        password="incorrect-password",
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == (
        "INVALID_CREDENTIALS"
    )


def test_missing_session(client):
    response = client.get(
        "/api/auth/session"
    )

    assert response.status_code == 401


def test_invalid_session(client):
    response = client.get(
        "/api/auth/session",
        headers=headers("invalid-token"),
    )

    assert response.status_code == 401


def test_logout(client):
    token = signed_in(client)

    response = client.delete(
        "/api/auth/session",
        headers=headers(token),
    )

    assert response.status_code == 200
    assert response.json() == {"signedOut": True}

    response = client.get(
        "/api/auth/session",
        headers=headers(token),
    )

    assert response.status_code == 401


def test_profile_update(client):
    token = signed_in(client)

    response = client.patch(
        "/api/auth/profile",
        headers=headers(token),
        json={"fullName": "Updated Example User"},
    )

    assert response.status_code == 200

    assert response.json()["fullName"] == (
        "Updated Example User"
    )

    session = client.get(
        "/api/auth/session",
        headers=headers(token),
    )

    assert session.json()["fullName"] == (
        "Updated Example User"
    )


def test_profile_update_requires_authentication(client):
    response = client.patch(
        "/api/auth/profile",
        json={"fullName": "Unauthorised Update"},
    )

    assert response.status_code == 401


def test_profile_rejects_email_change(client):
    token = signed_in(client)

    response = client.patch(
        "/api/auth/profile",
        headers=headers(token),
        json={
            "fullName": "Example User",
            "email": "other@example.test",
        },
    )

    assert response.status_code == 422


def test_profile_rejects_user_id_injection(client):
    token = signed_in(client)

    response = client.patch(
        "/api/auth/profile",
        headers=headers(token),
        json={
            "fullName": "Example User",
            "userId": "alex",
        },
    )

    assert response.status_code == 422


def test_profile_changes_only_authenticated_account(client):
    first_token = signed_in(client)

    assert register(
        client,
        email="second@example.test",
    ).status_code == 201

    second_token = login(
        client,
        email="second@example.test",
    ).json()["accessToken"]

    response = client.patch(
        "/api/auth/profile",
        headers=headers(first_token),
        json={"fullName": "First Account Updated"},
    )

    assert response.status_code == 200

    second = client.get(
        "/api/auth/session",
        headers=headers(second_token),
    )

    assert second.json()["fullName"] == "Example User"


def test_password_change_revokes_all_sessions(client):
    first = signed_in(client)
    second = login(client).json()["accessToken"]

    response = change_password(client, first)

    assert response.status_code == 200

    assert response.json() == {
        "passwordChanged": True,
        "signInRequired": True,
    }

    for token in (first, second):
        response = client.get(
            "/api/auth/session",
            headers=headers(token),
        )

        assert response.status_code == 401

    assert login(client).status_code == 401

    assert login(
        client,
        password=NEW_PASSWORD,
    ).status_code == 200


def test_password_change_requires_current_password(client):
    token = signed_in(client)

    response = change_password(
        client,
        token,
        currentPassword="wrong-password",
    )

    assert response.status_code == 403

    assert client.get(
        "/api/auth/session",
        headers=headers(token),
    ).status_code == 200


def test_password_change_mismatch(client):
    token = signed_in(client)

    response = change_password(
        client,
        token,
        confirmPassword="different-password",
    )

    assert response.status_code == 422


def test_password_change_rejects_short_password(client):
    token = signed_in(client)

    response = change_password(
        client,
        token,
        newPassword="short",
        confirmPassword="short",
    )

    assert response.status_code == 422


def test_password_change_rejects_unchanged_password(client):
    token = signed_in(client)

    response = change_password(
        client,
        token,
        newPassword=PASSWORD,
        confirmPassword=PASSWORD,
    )

    assert response.status_code == 422


def test_password_change_requires_session(client):
    response = client.post(
        "/api/auth/change-password",
        json={
            "currentPassword": PASSWORD,
            "newPassword": NEW_PASSWORD,
            "confirmPassword": NEW_PASSWORD,
        },
    )

    assert response.status_code == 401


def test_login_rate_limit(client):
    register(client)

    for _ in range(5):
        response = login(
            client,
            password="wrong-password",
        )

        assert response.status_code == 401

    response = login(
        client,
        password="wrong-password",
    )

    assert response.status_code == 429

    assert response.json()["detail"]["code"] == (
        "RATE_LIMITED"
    )


def test_demo_environment_refuses_accounts(
    client,
    monkeypatch,
):
    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    response = register(client)

    assert response.status_code == 503


def test_account_creation_does_not_grant_trust(client):
    signed_in(client)

    with closing(database.get_connection()) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM devices"
        ).fetchone()[0] == 0

        assert conn.execute(
            "SELECT COUNT(*) FROM circle_members"
        ).fetchone()[0] == 0


def test_non_object_body_is_sanitized(client):
    response = client.post(
        "/api/auth/register",
        json=[PASSWORD],
    )

    assert response.status_code == 422
    assert PASSWORD not in response.text
    assert response.headers["Cache-Control"] == "no-store"


def test_malformed_json_is_sanitized(client):
    response = client.post(
        "/api/auth/register",
        content='{"password":"' + PASSWORD,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert PASSWORD not in response.text
    assert response.headers["Cache-Control"] == "no-store"


def test_missing_body_is_sanitized(client):
    response = client.post(
        "/api/auth/register"
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVALID_INPUT"


def test_oversized_account_request_refused(client):
    response = client.post(
        "/api/auth/register",
        json={"password": "x" * 20000},
    )

    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "REQUEST_TOO_LARGE"
    assert response.headers["Cache-Control"] == "no-store"


def test_password_change_does_not_revoke_other_account(client):
    first_token = signed_in(client)

    assert register(
        client,
        email="other-account@example.test",
    ).status_code == 201

    second_token = login(
        client,
        email="other-account@example.test",
    ).json()["accessToken"]

    assert change_password(
        client,
        first_token,
    ).status_code == 200

    assert client.get(
        "/api/auth/session",
        headers=headers(second_token),
    ).status_code == 200


def test_logged_out_session_cannot_edit_profile(client):
    token = signed_in(client)

    client.delete(
        "/api/auth/session",
        headers=headers(token),
    )

    response = client.patch(
        "/api/auth/profile",
        headers=headers(token),
        json={"fullName": "Unauthorized Update"},
    )

    assert response.status_code == 401


def test_password_change_revoked_token_cannot_be_reused(client):
    token = signed_in(client)

    assert change_password(
        client,
        token,
    ).status_code == 200

    assert change_password(
        client,
        token,
    ).status_code == 401
