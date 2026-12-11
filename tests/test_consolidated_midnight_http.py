"""Actual account-authenticated Midnight HTTP integration."""

import pytest

from fastapi.testclient import TestClient

from app import database
from app.midnight_http_integration import install_midnight_routes

from tests.test_consolidated_midnight_runtime import (
    consolidated_midnight,
    register_and_login,
    register_device,
)


@pytest.fixture
def midnight_http(consolidated_midnight):
    runtime, application, _, _ = consolidated_midnight

    install_midnight_routes(application, runtime=runtime)

    with TestClient(application) as client:
        headers = register_and_login(client)
        device = register_device(client, headers)

        headers = {
            "Authorization": "Bearer " + device["accessToken"]
        }

        result = client.post(
            "/api/circles",
            headers=headers,
            json={
                "circleName": "Midnight HTTP Circle",
                "description": "Isolated HTTP test",
            },
        )

        assert result.status_code == 201, result.text

        circle_id = result.json()["circle"]["circleId"]

        assert isinstance(circle_id, str)
        assert circle_id.strip()

        with database.transaction() as conn:
            assert conn.execute(
                "SELECT COUNT(*) FROM circles"
            ).fetchone()[0] == 1

            assert conn.execute(
                "PRAGMA foreign_key_check"
            ).fetchall() == []

        yield runtime, application, client, headers, circle_id


def test_actual_credential_status(midnight_http):
    _, _, client, headers, circle_id = midnight_http

    response = client.get(
        f"/api/midnight/credentials/{circle_id}/status",
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "READY"
    assert response.json()["ready"] is True
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("token", [None, "invalid-token"])
def test_actual_authentication_required(midnight_http, token):
    _, _, client, _, circle_id = midnight_http

    headers = (
        {} if token is None
        else {"Authorization": "Bearer " + token}
    )

    for response in (
        client.get(
            f"/api/midnight/credentials/{circle_id}/status",
            headers=headers,
        ),
        client.post(
            "/api/midnight/requests/unknown/proof",
            headers=headers,
            json={"response": "SUPPORTS_REQUEST"},
        ),
    ):
        assert response.status_code == 401, response.text
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["WWW-Authenticate"] == "Bearer"


def test_actual_cross_circle_denied(midnight_http):
    _, _, client, headers, _ = midnight_http

    response = client.get(
        "/api/midnight/credentials/another-circle/status",
        headers=headers,
    )

    assert response.status_code == 403, response.text
    assert response.json()["detail"]["code"] == "ACCESS_DENIED"
    assert response.headers["Cache-Control"] == "no-store"


def test_actual_revoked_session_denied(midnight_http):
    _, _, client, headers, circle_id = midnight_http

    logout = client.delete(
        "/api/auth/session",
        headers=headers,
    )

    assert logout.status_code == 200, logout.text

    response = client.get(
        f"/api/midnight/credentials/{circle_id}/status",
        headers=headers,
    )

    assert response.status_code == 401, response.text
    assert response.headers["Cache-Control"] == "no-store"


def test_actual_oversized_body_denied(midnight_http):
    _, _, client, headers, _ = midnight_http

    response = client.post(
        "/api/midnight/requests/unknown/proof",
        headers=headers,
        json={"response": "X" * 5000},
    )

    assert response.status_code == 413, response.text
    assert response.json()["detail"]["code"] == "REQUEST_TOO_LARGE"
    assert response.headers["Cache-Control"] == "no-store"


def test_validation_does_not_echo_private_input(midnight_http):
    _, _, client, headers, _ = midnight_http

    marker = "private-input-must-not-be-echoed"

    response = client.post(
        "/api/midnight/requests/unknown/proof",
        headers=headers,
        json={
            "response": "SUPPORTS_REQUEST",
            "secret": marker,
        },
    )

    assert response.status_code == 422, response.text
    assert marker not in response.text
    assert response.json()["detail"]["code"] == "INVALID_REQUEST"
    assert response.headers["Cache-Control"] == "no-store"


def test_duplicate_installation_rejected(midnight_http):
    runtime, application, _, _, _ = midnight_http

    with pytest.raises(RuntimeError):
        install_midnight_routes(
            application,
            runtime=runtime,
        )


@pytest.mark.parametrize(
    "operation",
    ["eligibility", "readiness"],
)
@pytest.mark.parametrize(
    "token",
    [None, "invalid-token"],
)
def test_actual_corroboration_checks_require_authentication(
    midnight_http, operation, token
):
    _, _, client, _, _ = midnight_http

    headers = (
        {} if token is None
        else {"Authorization": "Bearer " + token}
    )

    response = client.post(
        f"/api/midnight/requests/unknown/{operation}",
        headers=headers,
        json={"response": "SUPPORTS_REQUEST"},
    )

    assert response.status_code == 401, response.text
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "operation",
    ["eligibility", "readiness"],
)
def test_actual_corroboration_checks_reject_revoked_session(
    midnight_http, operation
):
    _, _, client, headers, _ = midnight_http

    logout = client.delete(
        "/api/auth/session",
        headers=headers,
    )

    assert logout.status_code == 200, logout.text

    response = client.post(
        f"/api/midnight/requests/unknown/{operation}",
        headers=headers,
        json={"response": "SUPPORTS_REQUEST"},
    )

    assert response.status_code == 401, response.text
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    "operation",
    ["eligibility", "readiness"],
)
def test_actual_corroboration_checks_reject_oversized_body(
    midnight_http, operation
):
    _, _, client, headers, _ = midnight_http

    response = client.post(
        f"/api/midnight/requests/unknown/{operation}",
        headers=headers,
        json={"response": "X" * 5000},
    )

    assert response.status_code == 413, response.text
    assert response.json()["detail"]["code"] == "REQUEST_TOO_LARGE"
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    "operation",
    ["eligibility", "readiness"],
)
@pytest.mark.parametrize(
    "field",
    ["userId", "deviceId", "circleId", "witness", "proof"],
)
def test_actual_corroboration_checks_reject_private_fields(
    midnight_http, operation, field
):
    _, _, client, headers, _ = midnight_http

    marker = "private-input-must-not-be-echoed"

    response = client.post(
        f"/api/midnight/requests/unknown/{operation}",
        headers=headers,
        json={
            "response": "SUPPORTS_REQUEST",
            field: marker,
        },
    )

    assert response.status_code == 422, response.text
    assert marker not in response.text
    assert response.json()["detail"]["code"] == "INVALID_REQUEST"
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    "operation",
    ["eligibility", "readiness"],
)
def test_actual_corroboration_checks_refuse_unknown_request(
    midnight_http, operation
):
    _, _, client, headers, _ = midnight_http

    def snapshot():
        with database.transaction() as conn:
            tables = [
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' ORDER BY name"
                )
                if not row[0].startswith("sqlite_")
            ]

            result = {}

            for table in tables:
                quoted = '"' + table.replace('"', '""') + '"'
                result[table] = sorted(
                    repr(tuple(row))
                    for row in conn.execute(
                        f"SELECT * FROM {quoted}"
                    )
                )

            return result

    before = snapshot()

    response = client.post(
        f"/api/midnight/requests/unknown/{operation}",
        headers=headers,
        json={"response": "SUPPORTS_REQUEST"},
    )

    assert response.status_code == 403, response.text
    assert response.json() == {
        "detail": {"code": "CORROBORATION_INELIGIBLE"}
    }
    assert response.headers["Cache-Control"] == "no-store"

    after = snapshot()

    assert before.keys() == after.keys()

    changed_tables = [
        table
        for table in before
        if before[table] != after[table]
    ]

    assert not changed_tables, changed_tables
