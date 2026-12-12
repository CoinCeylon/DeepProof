"""Browser-cookie security checks for initial device approval."""

import pytest

from tests.test_browser_authentication_database import (
    isolated_database,
    client,
    headers,
    register_account,
    login,
    register_device,
    logout,
)

from app.browser_session_security import SESSION_COOKIE


INITIAL = (
    "/api/circles/circle_unknown"
    "/devices/initial-approval-request"
)


@pytest.fixture
def bound_account(client):
    register_account(client)

    account = login(client)

    return register_device(
        client,
        account["sessionContext"],
    )


def test_missing_cookie_rejected(client):
    response = client.post(
        INITIAL,
        headers=headers("a" * 64),
    )

    assert response.status_code == 401


def test_unbound_browser_session_rejected(client):
    register_account(client)
    account = login(client)

    response = client.post(
        INITIAL,
        headers=headers(account["sessionContext"]),
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "DEVICE_REQUIRED"


def test_bound_nonmember_rejected(client, bound_account):
    response = client.post(
        INITIAL,
        headers=headers(
            bound_account["sessionContext"]
        ),
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == (
        "ACTIVE_MEMBERSHIP_REQUIRED"
    )


def test_foreign_origin_rejected(client, bound_account):
    request_headers = headers(
        bound_account["sessionContext"]
    )

    request_headers["Origin"] = (
        "https://foreign.example"
    )

    response = client.post(
        INITIAL,
        headers=request_headers,
    )

    assert response.status_code == 403


def test_cross_site_request_rejected(client, bound_account):
    request_headers = headers(
        bound_account["sessionContext"]
    )

    request_headers["Sec-Fetch-Site"] = "cross-site"

    response = client.post(
        INITIAL,
        headers=request_headers,
    )

    assert response.status_code == 403


def test_missing_origin_rejected(client, bound_account):
    request_headers = headers(
        bound_account["sessionContext"]
    )

    request_headers.pop("Origin")

    response = client.post(
        INITIAL,
        headers=request_headers,
    )

    assert response.status_code == 403


def test_stale_context_rejected(client, bound_account):
    current = bound_account["sessionContext"]

    stale = (
        "a" * 64
        if current != "a" * 64
        else "b" * 64
    )

    response = client.post(
        INITIAL,
        headers=headers(stale),
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == (
        "SESSION_CONTEXT_CHANGED"
    )


def test_missing_context_rejected(client, bound_account):
    response = client.post(
        INITIAL,
        headers=headers(),
    )

    assert response.status_code == 409


def test_mixed_authentication_rejected(client, bound_account):
    request_headers = headers(
        bound_account["sessionContext"]
    )

    request_headers["Authorization"] = (
        "Bearer " + "A" * 43
    )

    response = client.post(
        INITIAL,
        headers=request_headers,
    )

    assert response.status_code == 400


def test_logged_out_cookie_rejected(client, bound_account):
    context = bound_account["sessionContext"]

    token = client.cookies.get(SESSION_COOKIE)

    logout(client, context)

    client.cookies.set(SESSION_COOKIE, token)

    response = client.post(
        INITIAL,
        headers=headers(context),
    )

    assert response.status_code == 401


def test_cookie_without_browser_marker_rejected(
    client,
    bound_account,
):
    request_headers = headers(
        bound_account["sessionContext"]
    )

    request_headers.pop("X-DeepProof-Browser")

    response = client.post(
        INITIAL,
        headers=request_headers,
    )

    assert response.status_code == 401


def test_rejected_requests_do_not_create_trust(
    client,
    bound_account,
    isolated_database,
):
    import sqlite3

    def snapshot():
        with sqlite3.connect(isolated_database) as conn:
            return (
                conn.execute(
                    "SELECT * FROM circle_device_trust"
                ).fetchall(),
                conn.execute(
                    "SELECT * FROM circle_device_trust_history"
                ).fetchall(),
            )

    before = snapshot()

    response = client.post(
        INITIAL,
        headers=headers(
            bound_account["sessionContext"]
        ),
    )

    assert response.status_code == 403
    assert snapshot() == before
