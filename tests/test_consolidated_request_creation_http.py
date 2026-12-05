"""Authoritative account-backed HTTP request creation."""

from contextlib import closing
from copy import deepcopy
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

from app import database
from app import account_service as accounts

from main import create_integrated_app

from policy.services import eligibility_service

from request_management.app.repositories.request_repository import (
    get_request,
)

from request_management.app.repositories.challenge_repository import (
    get_challenge_for_request,
)

from tests.test_corroboration_integrated_http import (
    authoritative_http_runtime,
    authoritative_policy_runtime,
    authoritative_request_runtime,
)


@pytest.fixture
def creation_http_runtime(authoritative_request_runtime):

    runtime = authoritative_request_runtime

    application = create_integrated_app(
        policy_service=eligibility_service,
        enable_account_corroboration=True,
        request_creation_dependencies=runtime.creation_dependencies,
    )

    body = runtime.request_input.model_dump(
        mode="json",
        by_alias=True,
    )

    headers = {
        "Authorization": (
            "Bearer " + runtime.requester["accessToken"]
        ),
    }

    runtime.advance()

    return runtime, application, body, headers


def snapshot():

    with closing(database.get_connection()) as connection:

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        return (
            connection.execute(
                "SELECT COUNT(*) FROM requests"
            ).fetchone()[0],
            connection.execute(
                "SELECT COUNT(*) FROM challenges"
            ).fetchone()[0],
        )


def test_actual_authenticated_http_creation(
    creation_http_runtime,
):
    runtime, application, body, headers = creation_http_runtime
    before = snapshot()

    with TestClient(application) as client:
        response = client.post(
            "/api/requests",
            json=body,
            headers=headers,
        )

    assert response.status_code == 201, response.text

    result = response.json()
    public_challenge = result["challenge"]

    assert result["policyVersion"] == 1
    assert result["status"] == "delivered"
    assert public_challenge["state"] == "issued"

    assert result["requestId"] != runtime.request["requestId"]
    assert len(result["requestHash"]) == 64

    assert snapshot() == (
        before[0] + 1,
        before[1] + 1,
    )

    with database.transaction() as connection:
        request = get_request(
            result["requestId"],
            connection=connection,
        )

        challenge = get_challenge_for_request(
            result["requestId"],
            connection=connection,
        )

        assert request is not None
        assert challenge is not None

        assert request["requesterId"] == (
            runtime.identities["requester"].user_id
        )

        assert request["expectedSenderId"] == (
            runtime.identities["sender"].user_id
        )

        assert request["circleId"] == runtime.circle_id
        assert request["policyVersion"] == 1
        assert request["status"] == "delivered"

        for field in (
            "requestId",
            "requestHash",
            "policyVersion",
            "status",
            "createdAt",
        ):
            assert request[field] == result[field]

        for field in (
            "challengeId",
            "issuedAt",
            "expiresAt",
            "state",
        ):
            assert challenge[field] == public_challenge[field]

        assert challenge["requestId"] == request["requestId"]
        assert challenge["requestHash"] == request["requestHash"]
        assert len(challenge["challengeCommitment"]) == 64

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

    print("PASS: Public response and persisted records verified")



@pytest.mark.parametrize(
    "scenario,expected_status",
    [
        ("missing_token", 401),
        ("invalid_token", 401),
        ("revoked_token", 401),
        ("cross_circle", 403),
    ],
)
def test_http_creation_rejects_unauthorised_requests(
    creation_http_runtime,
    scenario,
    expected_status,
):

    runtime, application, body, headers = creation_http_runtime

    body = deepcopy(body)
    headers = dict(headers)

    before = snapshot()

    if scenario == "missing_token":
        headers.clear()

    elif scenario == "invalid_token":
        headers["Authorization"] = (
            "Bearer invalid-synthetic-session"
        )

    elif scenario == "revoked_token":
        accounts.logout_account(
            runtime.requester["accessToken"]
        )

    elif scenario == "cross_circle":
        body["circleId"] = str(uuid4())

    with TestClient(application) as client:

        response = client.post(
            "/api/requests",
            json=body,
            headers=headers,
        )

    assert response.status_code == expected_status, response.text

    assert snapshot() == before

    print("PASS: Rejected", scenario)


def test_http_creation_rejects_malformed_body(
    creation_http_runtime,
):

    runtime, application, body, headers = creation_http_runtime

    before = snapshot()

    body = deepcopy(body)
    body.pop("expectedSenderId")

    with TestClient(application) as client:

        response = client.post(
            "/api/requests",
            json=body,
            headers=headers,
        )

    assert response.status_code == 422, response.text

    assert snapshot() == before


def test_http_creation_does_not_reuse_previous_session(
    creation_http_runtime,
):

    runtime, application, body, headers = creation_http_runtime

    before = snapshot()

    with TestClient(application) as client:

        first = client.post(
            "/api/requests",
            json=body,
            headers=headers,
        )

        assert first.status_code == 201, first.text

        accounts.logout_account(
            runtime.requester["accessToken"]
        )

        runtime.advance()

        second = client.post(
            "/api/requests",
            json=body,
            headers=headers,
        )

        assert second.status_code == 401, second.text

    assert snapshot() == (
        before[0] + 1,
        before[1] + 1,
    )
