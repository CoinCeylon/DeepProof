"""Security regression tests for first-request-only device approval."""

import pytest

from app import circle_device_trust as trust
from app import account_service as accounts

from tests.test_device_api import (
    client,
    approval_http,
    headers,
    error_code,
    create_session,
    register_device,
    decide_http_approval,
    request_http_approval,
    CIRCLE_ID,
)


INITIAL = (
    "/api/circles/"
    + CIRCLE_ID
    + "/devices/initial-approval-request"
)

MANUAL = (
    "/api/circles/"
    + CIRCLE_ID
    + "/devices/approval-request"
)


def initial_request(env):
    client, _, member, advance = env
    advance()

    return client.post(
        INITIAL,
        headers=headers(member["accessToken"]),
    )


def history(device_id):
    return trust.get_circle_device_trust_history(
        CIRCLE_ID,
        device_id,
    )


def test_initial_request_creates_pending_approval(approval_http):
    response = initial_request(approval_http)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"

    result = response.json()
    member = approval_http[2]

    assert result["status"] == "PENDING_APPROVAL"
    assert result["deviceId"] == member["deviceId"]
    assert result["circleId"] == CIRCLE_ID

    assert len(history(result["deviceId"])) == 1


def test_initial_request_does_not_grant_access(approval_http):
    response = initial_request(approval_http)
    assert response.status_code == 200

    client, _, member, _ = approval_http

    identity = client.get(
        "/api/account/identity",
        headers=headers(member["accessToken"]),
    )

    assert identity.status_code == 200
    assert identity.json()["verificationAccessGranted"] is False
    assert identity.json()["circleTrustStatus"] == "PENDING_APPROVAL"


def test_initial_duplicate_is_idempotent(approval_http):
    first = initial_request(approval_http)
    second = initial_request(approval_http)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()

    assert len(history(first.json()["deviceId"])) == 1


def test_initial_returns_existing_manual_pending(approval_http):
    pending = request_http_approval(approval_http)
    response = initial_request(approval_http)

    assert response.status_code == 200
    assert response.json() == pending
    assert len(history(pending["deviceId"])) == 1


def test_initial_rejected_device_cannot_reopen(approval_http):
    pending = initial_request(approval_http).json()

    decision = decide_http_approval(
        approval_http,
        pending,
        decision="REJECT",
    )

    assert decision.status_code == 200
    assert decision.json()["status"] == "REJECTED"

    before = history(pending["deviceId"])

    response = initial_request(approval_http)

    assert response.status_code == 409
    assert history(pending["deviceId"]) == before

    current = trust.get_circle_device_trust(
        CIRCLE_ID,
        pending["deviceId"],
    )

    assert current == decision.json()


def test_manual_resubmission_remains_available(approval_http):
    pending = initial_request(approval_http).json()

    decision = decide_http_approval(
        approval_http,
        pending,
        decision="REJECT",
    )

    assert decision.status_code == 200
    assert initial_request(approval_http).status_code == 409

    reopened = request_http_approval(approval_http)

    assert reopened["status"] == "PENDING_APPROVAL"

    assert [
        item["newStatus"]
        for item in history(pending["deviceId"])
    ] == [
        "PENDING_APPROVAL",
        "REJECTED",
        "PENDING_APPROVAL",
    ]


def test_initial_trusted_device_cannot_reopen(approval_http):
    pending = initial_request(approval_http).json()

    decision = decide_http_approval(
        approval_http,
        pending,
    )

    assert decision.status_code == 200
    assert decision.json()["status"] == "TRUSTED"

    before = history(pending["deviceId"])

    assert initial_request(approval_http).status_code == 409
    assert history(pending["deviceId"]) == before


def test_initial_unauthenticated_refused(client):
    response = client.post(INITIAL)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHENTICATED"


def test_initial_invalid_session_refused(client):
    response = client.post(
        INITIAL,
        headers=headers("invalid-session-token"),
    )

    assert response.status_code == 401


def test_initial_nonmember_refused(approval_http):
    client, _, _, _ = approval_http

    session = create_session(
        client,
        "initial-outsider@example.test",
    )

    device = register_device(
        client,
        session["accessToken"],
    )

    response = client.post(
        INITIAL,
        headers=headers(device["accessToken"]),
    )

    assert response.status_code == 403
    assert error_code(response) == "ACTIVE_MEMBERSHIP_REQUIRED"


def test_initial_unbound_account_refused(client):
    session = create_session(client)

    response = client.post(
        INITIAL,
        headers=headers(session["accessToken"]),
    )

    assert response.status_code == 403
    assert error_code(response) == "DEVICE_REQUIRED"


def test_initial_wrong_circle_refused(approval_http):
    client, _, member, _ = approval_http

    response = client.post(
        "/api/circles/circle_unknown/devices/initial-approval-request",
        headers=headers(member["accessToken"]),
    )

    assert response.status_code == 403
    assert error_code(response) == "ACTIVE_MEMBERSHIP_REQUIRED"


def test_initial_logged_out_session_refused(approval_http):
    _, _, member, _ = approval_http

    accounts.logout_account(member["accessToken"])

    response = initial_request(approval_http)

    assert response.status_code == 401
    assert history(member["deviceId"]) == []


def test_initial_compromised_device_refused(approval_http):
    from app import device_registry

    _, _, member, advance = approval_http

    advance()

    device_registry.mark_device_compromised(
        member["deviceId"],
        member["ownerId"],
    )

    response = initial_request(approval_http)

    assert response.status_code in (401, 403)
    assert history(member["deviceId"]) == []


def test_initial_request_visible_to_administrator(approval_http):
    response = initial_request(approval_http)
    assert response.status_code == 200

    client, admin, member, _ = approval_http

    pending = client.get(
        "/api/circles/"
        + CIRCLE_ID
        + "/devices/pending-approvals",
        headers=headers(admin["accessToken"]),
    )

    assert pending.status_code == 200
    assert member["deviceId"] in pending.text


def test_initial_and_manual_share_rate_limit(approval_http):
    client, _, member, _ = approval_http

    for index in range(15):
        response = client.post(
            INITIAL if index % 2 == 0 else MANUAL,
            headers=headers(member["accessToken"]),
        )

        assert response.status_code == 200

    response = client.post(
        INITIAL,
        headers=headers(member["accessToken"]),
    )

    assert response.status_code == 429
    assert error_code(response) == "RATE_LIMITED"


def test_initial_concurrent_requests_are_idempotent(approval_http):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    client, _, member, advance = approval_http

    advance()

    barrier = Barrier(2)

    def submit():
        barrier.wait(timeout=10)

        return client.post(
            INITIAL,
            headers=headers(member["accessToken"]),
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(submit)
        second = executor.submit(submit)

        responses = [first.result(), second.result()]

    assert all(
        response.status_code == 200
        for response in responses
    )

    assert responses[0].json() == responses[1].json()
    assert len(history(member["deviceId"])) == 1


def test_initial_endpoint_documented(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert "post" in paths[
        "/api/circles/{circleId}/devices/initial-approval-request"
    ]

    assert "post" in paths[
        "/api/circles/{circleId}/devices/approval-request"
    ]
