"""HTTP integration tests for authoritative creation options."""

import pytest

from tests.test_consolidated_request_creation_http import (
    creation_http_runtime,
    authoritative_http_runtime,
    authoritative_policy_runtime,
    authoritative_request_runtime,
)

PATH = "/api/request-creation/options"


@pytest.fixture
def options_http(creation_http_runtime):

    from fastapi.testclient import TestClient

    runtime, application, body, headers = creation_http_runtime

    assert isinstance(headers, dict)
    assert "Authorization" in headers

    with TestClient(application) as client:
        yield client, headers


def test_options_requires_authentication(options_http):
    client, _ = options_http

    response = client.get(PATH)

    assert response.status_code == 401


@pytest.mark.parametrize(
    "token",
    ["invalid-token", "expired-or-unknown-token"],
)
def test_options_rejects_invalid_authentication(
    options_http,
    token,
):
    client, _ = options_http

    response = client.get(
        PATH,
        headers={"Authorization": "Bearer " + token},
    )

    assert response.status_code == 401


def test_options_route_registered(options_http):
    client, _ = options_http

    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert "get" in response.json()["paths"][PATH]


def test_authoritative_options_available(options_http):
    client, headers = options_http

    response = client.get(PATH, headers=headers)

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"

    data = response.json()

    assert set(data) == {
        "circles",
        "sendersByCircle",
        "config",
    }

    assert len(data["circles"]) == 1

    circle = data["circles"][0]

    assert circle["value"]
    assert circle["label"]

    assert set(data["sendersByCircle"]) == {
        circle["value"]
    }

    assert data["config"]["requesterId"]
    assert data["config"]["requestTypes"]


def test_options_excludes_requester(options_http):
    client, headers = options_http

    response = client.get(PATH, headers=headers)

    assert response.status_code == 200, response.text

    data = response.json()

    requester = data["config"]["requesterId"]

    for senders in data["sendersByCircle"].values():

        ids = [sender["value"] for sender in senders]

        assert requester not in ids
        assert len(ids) == len(set(ids))

        for sender in senders:
            assert set(sender) == {"value", "label"}
            assert sender["value"]
            assert sender["label"]


def test_options_has_eligible_sender(options_http):
    client, headers = options_http

    response = client.get(PATH, headers=headers)

    assert response.status_code == 200, response.text

    data = response.json()

    circle_id = data["circles"][0]["value"]

    assert data["sendersByCircle"][circle_id], (
        "Expected an eligible sender in the existing test fixture."
    )


def test_options_configuration_types(options_http):
    client, headers = options_http

    response = client.get(PATH, headers=headers)

    assert response.status_code == 200, response.text

    config = response.json()["config"]

    assert isinstance(config["supportedCurrencies"], list)

    for request_type, rule in config["requestTypes"].items():

        assert set(rule) == {
            "requiresAmount",
            "requiresRecipient",
            "requiresDestination",
        }

        assert all(type(value) is bool for value in rule.values())

        assert rule["requiresAmount"] == (
            request_type == "money"
        )


def test_options_cannot_select_foreign_circle(options_http):
    client, headers = options_http

    original = client.get(PATH, headers=headers)

    attempted = client.get(
        PATH,
        headers=headers,
        params={"circleId": "unrelated-circle"},
    )

    assert original.status_code == 200, original.text
    assert attempted.status_code == 200, attempted.text

    assert attempted.json() == original.json()


def test_options_repeated_retrieval_consistent(options_http):
    client, headers = options_http

    first = client.get(PATH, headers=headers)
    second = client.get(PATH, headers=headers)

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text

    assert first.json() == second.json()



def test_options_rejects_revoked_session(options_http):
    client, headers = options_http

    before = client.get(PATH, headers=headers)
    assert before.status_code == 200

    from app import account_service

    scheme, token = headers["Authorization"].split(" ", 1)

    assert scheme == "Bearer"
    assert token

    account_service.logout_account(token)

    with pytest.raises(account_service.AccountError) as error:
        account_service.get_account_session(token)

    assert error.value.status_code == 401

    after = client.get(PATH, headers=headers)

    assert after.status_code == 401


def test_options_does_not_create_requests_or_challenges(
    options_http,
):
    from contextlib import closing
    from app import database

    client, headers = options_http

    def snapshot():
        with closing(database.get_connection()) as connection:
            return {
                table: [
                    tuple(row)
                    for row in connection.execute(
                        f"SELECT * FROM {table} ORDER BY rowid"
                    ).fetchall()
                ]
                for table in ("requests", "challenges")
            }

    before = snapshot()

    for _ in range(3):
        response = client.get(PATH, headers=headers)
        assert response.status_code == 200, response.text

    assert snapshot() == before


def test_options_sender_matches_creation_input(
    creation_http_runtime,
):
    from fastapi.testclient import TestClient

    runtime, application, body, headers = (
        creation_http_runtime
    )

    with TestClient(application) as client:
        response = client.get(PATH, headers=headers)

        assert response.status_code == 200, response.text

        data = response.json()

        circle_id = body["circleId"]
        sender_id = body["expectedSenderId"]

        assert data["circles"][0]["value"] == circle_id

        assert sender_id in {
            sender["value"]
            for sender in data["sendersByCircle"][circle_id]
        }


def test_options_matches_backend_configuration(
    creation_http_runtime,
):
    from fastapi.testclient import TestClient

    runtime, application, body, headers = (
        creation_http_runtime
    )

    dependencies = runtime.creation_dependencies

    with TestClient(application) as client:
        response = client.get(PATH, headers=headers)

        assert response.status_code == 200, response.text

        config = response.json()["config"]

        assert set(config["requestTypes"]) == set(
            dependencies.allowed_request_types
        )

        assert set(config["supportedCurrencies"]) == set(
            dependencies.supported_currencies
        )

        for request_type, rule in config["requestTypes"].items():
            assert rule["requiresRecipient"] == (
                request_type in dependencies.recipient_required_types
            )
