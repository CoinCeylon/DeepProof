"""Real HTTP and browser authorization contracts for sender history."""

import pytest

from app.browser_session_security import SESSION_COOKIE
from app.browser_authentication import session_context

from tests.test_request_evidence_browser import (
    client,
    bound_account,
    assert_isolated_runtime,
    change_isolated_status,
    revoke_isolated_circle_trust,
)

from tests.test_browser_authentication_database import (
    headers,
)

from tests.test_consolidated_request_creation_http import (
    creation_http_runtime,
    authoritative_http_runtime,
    authoritative_policy_runtime,
    authoritative_request_runtime,
)

from tests.test_request_evidence_http import snapshot


ENDPOINT = "/api/challenges/history"


def authenticate(client, token):
    client.cookies.clear()

    client.cookies.set(
        SESSION_COOKIE,
        token,
        path="/api",
    )

    return headers(session_context(token))


def sender_headers(client, runtime):
    return authenticate(
        client,
        runtime.sender["accessToken"],
    )


def requester_headers(client, runtime):
    return authenticate(
        client,
        runtime.requester["accessToken"],
    )


def assert_no_store(response):
    assert response.headers.get("cache-control") == "no-store"


def assert_empty(response):
    assert response.status_code == 200, response.text
    assert_no_store(response)
    assert response.json() == {"challenges": []}


def test_history_route_registered(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200

    assert "get" in response.json()["paths"][ENDPOINT]


def test_history_requires_authentication(client):
    client.cookies.clear()

    response = client.get(
        ENDPOINT,
        headers=headers(),
    )

    assert response.status_code == 401
    assert_no_store(response)


def test_pending_sender_history_is_empty(
    client,
    creation_http_runtime,
    tmp_path,
):
    runtime, _, _, _ = creation_http_runtime

    assert_isolated_runtime(runtime, tmp_path)

    request_headers = sender_headers(client, runtime)

    before = snapshot()

    response = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert_empty(response)

    assert snapshot() == before


def test_requester_does_not_receive_sender_history(
    client,
    creation_http_runtime,
):
    runtime, _, _, _ = creation_http_runtime

    request_headers = requester_headers(
        client,
        runtime,
    )

    before = snapshot()

    assert_empty(
        client.get(
            ENDPOINT,
            headers=request_headers,
        )
    )

    assert snapshot() == before


def test_repeated_history_reads_are_read_only(
    client,
    creation_http_runtime,
):
    runtime, _, _, _ = creation_http_runtime

    request_headers = sender_headers(
        client,
        runtime,
    )

    before = snapshot()

    first = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    second = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert_empty(first)
    assert_empty(second)

    assert first.json() == second.json()
    assert snapshot() == before


def test_history_rejects_invalid_cookie(client):
    request_headers = authenticate(
        client,
        "A" * 43,
    )

    response = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert response.status_code == 401
    assert_no_store(response)


def test_history_rejects_stale_session_context(
    client,
    creation_http_runtime,
):
    runtime, _, _, _ = creation_http_runtime

    sender_headers(client, runtime)

    response = client.get(
        ENDPOINT,
        headers=headers("0" * 64),
    )

    assert response.status_code == 409
    assert_no_store(response)


def test_history_rejects_mixed_authentication(
    client,
    creation_http_runtime,
):
    runtime, _, _, _ = creation_http_runtime

    request_headers = sender_headers(
        client,
        runtime,
    )

    request_headers["Authorization"] = (
        "Bearer " + runtime.sender["accessToken"]
    )

    response = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert response.status_code == 400
    assert_no_store(response)


def test_history_rejects_nonmember(
    client,
    bound_account,
):
    response = client.get(
        ENDPOINT,
        headers=headers(
            bound_account["sessionContext"]
        ),
    )

    assert response.status_code == 403
    assert_no_store(response)


def test_history_rejects_suspended_sender(
    client,
    creation_http_runtime,
    tmp_path,
):
    runtime, _, _, _ = creation_http_runtime

    actor = runtime.identities["sender"]

    request_headers = sender_headers(
        client,
        runtime,
    )

    assert_empty(
        client.get(
            ENDPOINT,
            headers=request_headers,
        )
    )

    change_isolated_status(
        runtime,
        tmp_path,
        table="circle_members",
        selector={
            "member_id": actor.member_id,
        },
        status="SUSPENDED",
    )

    before = snapshot()

    response = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert response.status_code == 403, response.text
    assert_no_store(response)
    assert snapshot() == before


def test_history_rejects_revoked_sender_device(
    client,
    creation_http_runtime,
    tmp_path,
):
    runtime, _, _, _ = creation_http_runtime

    actor = runtime.identities["sender"]

    request_headers = sender_headers(
        client,
        runtime,
    )

    assert_empty(
        client.get(
            ENDPOINT,
            headers=request_headers,
        )
    )

    revoke_isolated_circle_trust(
        runtime,
        tmp_path,
        actor,
    )

    before = snapshot()

    response = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert response.status_code == 403, response.text
    assert_no_store(response)
    assert snapshot() == before
