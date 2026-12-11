"""Browser-cookie authorization for request evidence."""

import pytest

from tests.test_browser_authentication_database import (
    ORIGIN,
    headers,
    register_account,
    login,
    register_device,
    logout,
)

from app.browser_session_security import SESSION_COOKIE



from fastapi.testclient import TestClient

from app import database
from app import request_evidence_api
from app.account_api import create_account_router
from app.device_api import create_device_router
from app.browser_authentication import session_context

from tests.test_consolidated_request_creation_http import (
    creation_http_runtime,
    authoritative_http_runtime,
    authoritative_policy_runtime,
    authoritative_request_runtime,
)

from tests.test_request_evidence_http import (
    EXPECTED_FIELDS,
    snapshot,
)


@pytest.fixture
def client(
    creation_http_runtime,
    monkeypatch,
    tmp_path,
):
    runtime, application, body, bearer_headers = (
        creation_http_runtime
    )

    assert database.DATABASE_PATH.resolve().is_relative_to(
        tmp_path.resolve()
    )

    monkeypatch.setenv("DEEPPROOF_BROWSER_AUTH", "1")
    monkeypatch.setenv("DEEPPROOF_BROWSER_ORIGIN", ORIGIN)

    monkeypatch.delenv(
        "DEEPPROOF_BROWSER_LOCAL_HTTP",
        raising=False,
    )

    def forbidden_external_lookup():
        pytest.fail(
            "Pending evidence must not contact Cardano."
        )

    monkeypatch.setattr(
        request_evidence_api,
        "get_evidence_receipt_lookup",
        forbidden_external_lookup,
    )

    # Install genuine account routers in the isolated test application.
    existing_paths = application.openapi()["paths"]

    account_paths = {
        "/api/auth/register",
        "/api/auth/login",
        "/api/auth/session",
    }

    device_paths = {
        "/api/account/devices/register",
        "/api/account/devices/bind",
    }

    for paths, factory in (
        (account_paths, create_account_router),
        (device_paths, create_device_router),
    ):
        present = paths.intersection(existing_paths)

        if not present:
            application.include_router(factory())

        elif present != paths:
            raise AssertionError(
                "Partial router registration: "
                + repr(sorted(present))
            )

    application.openapi_schema = None

    with TestClient(
        application,
        base_url=ORIGIN,
    ) as instance:

        schema = instance.get("/openapi.json")

        assert schema.status_code == 200

        paths = schema.json()["paths"]

        required_routes = (
            ("/api/auth/register", "post"),
            ("/api/auth/login", "post"),
            ("/api/auth/session", "get"),
            ("/api/auth/session", "delete"),
            ("/api/account/devices/register", "post"),
            ("/api/account/devices/bind", "post"),
            ("/api/requests/{requestId}/evidence", "get"),
        )

        for path, method in required_routes:
            assert method in paths.get(path, {}), (
                f"Missing route: {method.upper()} {path}"
            )

        yield instance



ENDPOINT = (
    "/api/requests/"
    "req_12345678-1234-4234-8234-123456789abc"
    "/evidence"
)


@pytest.fixture
def bound_account(client):
    register_account(client)
    account = login(client)

    return register_device(
        client,
        account["sessionContext"],
    )


def assert_denied(response, expected):
    assert response.status_code == expected, response.text

    assert response.headers.get(
        "cache-control"
    ) == "no-store"

    body = response.json()

    assert "requestIntegrity" not in body
    assert "digitalSignature" not in body
    assert "receiptId" not in body
    assert "cardanoTransactionHash" not in body


def test_missing_cookie(client):
    response = client.get(
        ENDPOINT,
        headers=headers("a" * 64),
    )

    assert_denied(response, 401)


def test_unbound_session(client):
    register_account(client)
    account = login(client)

    response = client.get(
        ENDPOINT,
        headers=headers(account["sessionContext"]),
    )

    assert_denied(response, 403)


def test_bound_nonmember(client, bound_account):
    response = client.get(
        ENDPOINT,
        headers=headers(
            bound_account["sessionContext"]
        ),
    )

    assert_denied(response, 403)


def test_foreign_origin(client, bound_account):
    request_headers = headers(
        bound_account["sessionContext"]
    )

    request_headers["Origin"] = (
        "https://foreign.example"
    )

    response = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert_denied(response, 403)


def test_cross_site(client, bound_account):
    request_headers = headers(
        bound_account["sessionContext"]
    )

    request_headers["Sec-Fetch-Site"] = "cross-site"

    response = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert_denied(response, 403)


def test_missing_origin_and_fetch_site(
    client,
    bound_account,
):
    request_headers = headers(
        bound_account["sessionContext"]
    )

    request_headers.pop("Origin", None)
    request_headers.pop("Sec-Fetch-Site", None)

    response = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert_denied(response, 403)


def test_stale_context(client, bound_account):
    current = bound_account["sessionContext"]

    stale = (
        "a" * 64
        if current != "a" * 64
        else "b" * 64
    )

    response = client.get(
        ENDPOINT,
        headers=headers(stale),
    )

    assert_denied(response, 409)


def test_missing_context(client, bound_account):
    response = client.get(
        ENDPOINT,
        headers=headers(),
    )

    assert_denied(response, 409)


def test_mixed_authentication(client, bound_account):
    request_headers = headers(
        bound_account["sessionContext"]
    )

    request_headers["Authorization"] = (
        "Bearer " + "A" * 43
    )

    response = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert_denied(response, 400)


def test_missing_browser_marker(client, bound_account):
    request_headers = headers(
        bound_account["sessionContext"]
    )

    request_headers = {
        key: value
        for key, value in request_headers.items()
        if key.lower() != "x-deepproof-browser"
    }

    response = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert_denied(response, 401)


def test_invalid_cookie(client, bound_account):
    client.cookies.clear()

    invalid_token = "A" * 43

    client.cookies.set(
        SESSION_COOKIE,
        invalid_token,
        path="/api",
    )

    response = client.get(
        ENDPOINT,
        headers=headers(
            session_context(invalid_token)
        ),
    )

    assert_denied(response, 401)


def test_invalid_cookie_with_stale_context(
    client,
    bound_account,
):
    client.cookies.clear()

    invalid_token = "A" * 43

    client.cookies.set(
        SESSION_COOKIE,
        invalid_token,
        path="/api",
    )

    response = client.get(
        ENDPOINT,
        headers=headers(
            bound_account["sessionContext"]
        ),
    )

    assert_denied(response, 409)


def test_logged_out_session(client, bound_account):
    context = bound_account["sessionContext"]
    token = client.cookies.get(SESSION_COOKIE)

    assert token is not None

    logout(client, context)

    client.cookies.clear()

    client.cookies.set(
        SESSION_COOKIE,
        token,
        path="/api",
    )

    response = client.get(
        ENDPOINT,
        headers=headers(context),
    )

    assert_denied(response, 401)


def test_consolidated_evidence_route_exists(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200

    assert "get" in response.json()["paths"][
        "/api/requests/{requestId}/evidence"
    ]


def test_authorised_owner_cookie_evidence(
    client,
    creation_http_runtime,
):
    runtime, _, _, _ = creation_http_runtime

    token = runtime.requester["accessToken"]

    client.cookies.set(
        SESSION_COOKIE,
        token,
        path="/api",
    )

    request_id = runtime.request["requestId"]

    before = snapshot()

    response = client.get(
        f"/api/requests/{request_id}/evidence",
        headers=headers(session_context(token)),
    )

    assert response.status_code == 200, response.text

    assert response.headers["cache-control"] == "no-store"

    data = response.json()

    assert set(data) == EXPECTED_FIELDS
    assert data["requestId"] == request_id
    assert data["requestIntegrity"] == "VERIFIED"

    assert snapshot() == before


def test_sender_cookie_cannot_read_owner_evidence(
    client,
    creation_http_runtime,
):
    runtime, _, _, _ = creation_http_runtime

    token = runtime.sender["accessToken"]

    client.cookies.set(
        SESSION_COOKIE,
        token,
        path="/api",
    )

    request_id = runtime.request["requestId"]

    before = snapshot()

    response = client.get(
        f"/api/requests/{request_id}/evidence",
        headers=headers(session_context(token)),
    )

    assert_denied(response, 404)

    assert snapshot() == before


def test_nonmember_cannot_read_existing_request(
    client,
    bound_account,
    creation_http_runtime,
):
    runtime, _, _, _ = creation_http_runtime

    request_id = runtime.request["requestId"]

    before = snapshot()

    response = client.get(
        f"/api/requests/{request_id}/evidence",
        headers=headers(
            bound_account["sessionContext"]
        ),
    )

    assert_denied(response, 403)

    assert snapshot() == before


# ===== Batch 64F4MQ2: Authoritative access restrictions =====

def owner_evidence_request(client, runtime):
    token = runtime.requester["accessToken"]

    client.cookies.clear()

    client.cookies.set(
        SESSION_COOKIE,
        token,
        path="/api",
    )

    return client.get(
        "/api/requests/"
        + runtime.request["requestId"]
        + "/evidence",
        headers=headers(session_context(token)),
    )


def assert_isolated_runtime(runtime, tmp_path):
    from pathlib import Path

    actual = Path(database.DATABASE_PATH).resolve()
    expected = Path(runtime.db_path).resolve()

    assert actual == expected

    assert actual.is_relative_to(
        tmp_path.resolve()
    )


def change_isolated_status(
    runtime,
    tmp_path,
    *,
    table,
    selector,
    status,
):
    assert_isolated_runtime(runtime, tmp_path)

    permitted = {
        "circle_members": {
            "SUSPENDED",
        },
        "circle_device_trust": {
            "REVOKED",
        },
    }

    assert table in permitted
    assert status in permitted[table]

    with database.transaction() as connection:

        columns = {
            row[1]
            for row in connection.execute(
                f"PRAGMA table_info({table})"
            )
        }

        assert "status" in columns
        assert set(selector).issubset(columns)

        where = " AND ".join(
            f"{key} = ?"
            for key in selector
        )

        values = tuple(selector.values())

        before = connection.execute(
            f"SELECT status FROM {table} WHERE {where}",
            values,
        ).fetchall()

        assert len(before) == 1

        assert before[0][0] in (
            "ACTIVE",
            "TRUSTED",
        )

        cursor = connection.execute(
            f"UPDATE {table} SET status = ? WHERE {where}",
            (status, *values),
        )

        assert cursor.rowcount == 1

        after = connection.execute(
            f"SELECT status FROM {table} WHERE {where}",
            values,
        ).fetchone()

        assert after[0] == status

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def test_owner_membership_suspended(
    client,
    creation_http_runtime,
    tmp_path,
):
    runtime, _, _, _ = creation_http_runtime

    actor = runtime.identities["requester"]

    assert_isolated_runtime(runtime, tmp_path)

    initial = owner_evidence_request(
        client,
        runtime,
    )

    assert initial.status_code == 200

    change_isolated_status(
        runtime,
        tmp_path,
        table="circle_members",
        selector={
            "circle_id": actor.circle_id,
            "user_id": actor.user_id,
        },
        status="SUSPENDED",
    )

    before = snapshot()

    response = owner_evidence_request(
        client,
        runtime,
    )

    assert_denied(response, 403)

    assert snapshot() == before


def test_owner_circle_device_trust_revoked(
    client,
    creation_http_runtime,
    tmp_path,
):
    runtime, _, _, _ = creation_http_runtime

    actor = runtime.identities["requester"]

    assert_isolated_runtime(runtime, tmp_path)

    initial = owner_evidence_request(
        client,
        runtime,
    )

    assert initial.status_code == 200

    revoke_isolated_circle_trust(
        runtime,
        tmp_path,
        actor,
    )

    before = snapshot()

    response = owner_evidence_request(
        client,
        runtime,
    )

    assert_denied(response, 403)

    assert snapshot() == before


def test_other_trusted_circle_member_denied(
    client,
    creation_http_runtime,
    tmp_path,
):
    runtime, _, _, _ = creation_http_runtime

    assert_isolated_runtime(runtime, tmp_path)

    actor = runtime.identities["corroborator"]

    assert actor.membership_status == "ACTIVE"
    assert actor.circle_trust_status == "TRUSTED"
    assert actor.verification_access_granted is True

    token = runtime.corroborator["accessToken"]

    client.cookies.clear()

    client.cookies.set(
        SESSION_COOKIE,
        token,
        path="/api",
    )

    before = snapshot()

    response = client.get(
        "/api/requests/"
        + runtime.request["requestId"]
        + "/evidence",
        headers=headers(session_context(token)),
    )

    assert_denied(response, 404)

    assert snapshot() == before


def test_cross_circle_identity_scope_denied(
    client,
    creation_http_runtime,
    tmp_path,
    monkeypatch,
):
    from dataclasses import replace

    runtime, application, _, _ = creation_http_runtime

    assert_isolated_runtime(runtime, tmp_path)

    initial = owner_evidence_request(
        client,
        runtime,
    )

    assert initial.status_code == 200

    service = application.state.services.authentication_service

    original_authenticate = service.authenticate

    def wrong_circle(request):
        identity = original_authenticate(request)

        assert identity.user_id == (
            runtime.identities["requester"].user_id
        )

        return replace(
            identity,
            circle_id="circle_00000000-0000-4000-8000-000000000001",
        )

    monkeypatch.setattr(
        service,
        "authenticate",
        wrong_circle,
    )

    before = snapshot()

    response = owner_evidence_request(
        client,
        runtime,
    )

    assert_denied(response, 404)

    assert snapshot() == before


def revoke_isolated_circle_trust(runtime, tmp_path, actor):
    from app import clock
    from app import circle_device_trust as trust

    assert_isolated_runtime(runtime, tmp_path)

    runtime.advance()

    with database.transaction() as connection:

        current = trust.get_circle_device_trust(
            actor.circle_id,
            actor.device_id,
            connection=connection,
        )

        assert current is not None
        assert current["status"] == "TRUSTED"
        assert current["memberId"] == actor.member_id

        history = trust.get_circle_device_trust_history(
            actor.circle_id,
            actor.device_id,
            connection=connection,
        )

        assert history
        assert history[-1]["newStatus"] == "TRUSTED"

        stamp = clock.format_internal_timestamp(
            clock.now()
        )

        assert clock.parse_internal_timestamp(
            stamp
        ) > clock.parse_internal_timestamp(
            history[-1]["effectiveAt"]
        )

        decided_by = current["decidedByMemberId"]

        cursor = connection.execute(
            """
            UPDATE circle_device_trust
            SET status = ?,
                updated_at = ?,
                decided_by_member_id = ?
            WHERE circle_id = ?
              AND device_id = ?
              AND status = ?
            """,
            (
                "REVOKED",
                stamp,
                decided_by,
                actor.circle_id,
                actor.device_id,
                "TRUSTED",
            ),
        )

        assert cursor.rowcount == 1

        connection.execute(
            """
            INSERT INTO circle_device_trust_history (
                circle_id,
                device_id,
                previous_status,
                new_status,
                effective_at,
                decided_by_member_id,
                reason
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                actor.circle_id,
                actor.device_id,
                "TRUSTED",
                "REVOKED",
                stamp,
                decided_by,
                "Isolated evidence authorization test",
            ),
        )

        updated = trust.get_circle_device_trust(
            actor.circle_id,
            actor.device_id,
            connection=connection,
        )

        assert updated["status"] == "REVOKED"
        assert updated["updatedAt"] == stamp

        updated_history = (
            trust.get_circle_device_trust_history(
                actor.circle_id,
                actor.device_id,
                connection=connection,
            )
        )

        assert len(updated_history) == len(history) + 1
        assert updated_history[:-1] == history
        assert updated_history[-1]["previousStatus"] == "TRUSTED"
        assert updated_history[-1]["newStatus"] == "REVOKED"
        assert updated_history[-1]["effectiveAt"] == stamp

        assert trust.is_circle_device_approved_now(
            actor.circle_id,
            actor.device_id,
            connection=connection,
        ) is False

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def test_inconsistent_circle_trust_history_fails_closed(
    client,
    creation_http_runtime,
    tmp_path,
):
    runtime, _, _, _ = creation_http_runtime

    actor = runtime.identities["requester"]

    assert_isolated_runtime(runtime, tmp_path)

    initial = owner_evidence_request(
        client,
        runtime,
    )

    assert initial.status_code == 200

    # Deliberately create inconsistent current/history
    # records to verify fail-closed authentication.
    change_isolated_status(
        runtime,
        tmp_path,
        table="circle_device_trust",
        selector={
            "circle_id": actor.circle_id,
            "device_id": actor.device_id,
        },
        status="REVOKED",
    )

    before = snapshot()

    response = owner_evidence_request(
        client,
        runtime,
    )

    assert_denied(response, 503)

    assert response.json()["detail"]["code"] == (
        "DEPENDENCY_UNAVAILABLE"
    )

    assert snapshot() == before

