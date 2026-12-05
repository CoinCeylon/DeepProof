"""HTTP regression tests for account-device onboarding."""

from datetime import timedelta

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import database, clock
from app.account_api import create_account_router
from app.device_api import create_device_router


PASSWORD = "Device-API-Synthetic-Password"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "device-api-test.db",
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

    application.include_router(
        create_device_router()
    )

    with TestClient(application) as test_client:
        yield test_client


def headers(token):
    return {
        "Authorization": "Bearer " + token,
    }


def create_session(
    client,
    email="device-api@example.test",
):
    registered = client.post(
        "/api/auth/register",
        json={
            "fullName": "Synthetic Test User",
            "email": email,
            "password": PASSWORD,
            "confirmPassword": PASSWORD,
        },
    )

    assert registered.status_code == 201

    return login(client, email)


def login(
    client,
    email="device-api@example.test",
):
    response = client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200

    return response.json()


def register_device(client, token):
    response = client.post(
        "/api/account/devices/register",
        headers=headers(token),
        json={
            "deviceName": "Synthetic Test Phone",
            "deviceType": "mobile",
        },
    )

    assert response.status_code == 201

    assert response.headers["cache-control"] == "no-store"

    return response.json()


def bind_device(client, token, device):
    return client.post(
        "/api/account/devices/bind",
        headers=headers(token),
        json={
            "deviceId": device["deviceId"],
            "deviceRecognitionCredential":
                device["deviceRecognitionCredential"],
        },
    )


def error_code(response):
    return response.json()["detail"]["code"]


def test_register_device_http(client):
    session = create_session(client)

    device = register_device(
        client,
        session["accessToken"],
    )

    assert device["ownerId"] == session["userId"]
    assert device["status"] == "SUSPENDED"
    assert device["verificationAccessGranted"] is False

    assert len(
        device["deviceRecognitionCredential"]
    ) == 43

    assert device["accessToken"] != session["accessToken"]


def test_registration_revokes_original_http_session(client):
    session = create_session(client)

    register_device(
        client,
        session["accessToken"],
    )

    response = client.get(
        "/api/account/identity",
        headers=headers(session["accessToken"]),
    )

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHENTICATED"


def test_identity_requires_authentication(client):
    response = client.get(
        "/api/account/identity"
    )

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHENTICATED"


def test_account_only_identity_http(client):
    session = create_session(client)

    response = client.get(
        "/api/account/identity",
        headers=headers(session["accessToken"]),
    )

    assert response.status_code == 200

    identity = response.json()

    assert identity["userId"] == session["userId"]
    assert identity["deviceId"] is None
    assert identity["verificationAccessGranted"] is False


def test_registered_identity_http(client):
    session = create_session(client)

    device = register_device(
        client,
        session["accessToken"],
    )

    response = client.get(
        "/api/account/identity",
        headers=headers(device["accessToken"]),
    )

    assert response.status_code == 200

    identity = response.json()

    assert identity["deviceId"] == device["deviceId"]
    assert identity["deviceStatus"] == "SUSPENDED"
    assert identity["verificationAccessGranted"] is False


def test_returning_device_binding_http(client):
    session = create_session(client)

    device = register_device(
        client,
        session["accessToken"],
    )

    fresh = login(client)

    response = bind_device(
        client,
        fresh["accessToken"],
        device,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["accessToken"] != fresh["accessToken"]
    assert result["device"]["deviceId"] == device["deviceId"]
    assert result["verificationAccessGranted"] is False

    assert response.headers["cache-control"] == "no-store"


def test_wrong_recognition_credential_http(client):
    session = create_session(client)

    device = register_device(
        client,
        session["accessToken"],
    )

    fresh = login(client)

    response = bind_device(
        client,
        fresh["accessToken"],
        {
            **device,
            "deviceRecognitionCredential": "A" * 43,
        },
    )

    assert response.status_code == 403

    assert error_code(response) == (
        "INVALID_DEVICE_CREDENTIAL"
    )


def test_device_list_does_not_expose_secrets(client):
    session = create_session(client)

    device = register_device(
        client,
        session["accessToken"],
    )

    response = client.get(
        "/api/account/devices",
        headers=headers(device["accessToken"]),
    )

    assert response.status_code == 200

    assert len(response.json()["devices"]) == 1

    assert device["deviceRecognitionCredential"] not in (
        response.text
    )

    assert device["accessToken"] not in response.text

    assert "private_key" not in response.text
    assert "credential_hash" not in response.text


def test_device_list_account_isolation(client):
    first = create_session(
        client,
        "first@example.test",
    )

    second = create_session(
        client,
        "second@example.test",
    )

    register_device(
        client,
        first["accessToken"],
    )

    response = client.get(
        "/api/account/devices",
        headers=headers(second["accessToken"]),
    )

    assert response.status_code == 200
    assert response.json()["devices"] == []


def test_registration_rejects_identity_injection(client):
    session = create_session(client)

    response = client.post(
        "/api/account/devices/register",
        headers=headers(session["accessToken"]),
        json={
            "deviceName": "Synthetic Phone",
            "deviceType": "mobile",
            "ownerId": "another-user",
            "status": "ACTIVE",
        },
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_INPUT"


def test_invalid_device_type_http(client):
    session = create_session(client)

    response = client.post(
        "/api/account/devices/register",
        headers=headers(session["accessToken"]),
        json={
            "deviceName": "Synthetic Phone",
            "deviceType": "invalid",
        },
    )

    assert response.status_code == 422


def test_credential_validation_does_not_echo_secret(client):
    session = create_session(client)

    synthetic_secret = "synthetic-secret-that-must-not-be-echoed"

    response = client.post(
        "/api/account/devices/bind",
        headers=headers(session["accessToken"]),
        json={
            "deviceId": "dev_invalid",
            "deviceRecognitionCredential": {
                "secret": synthetic_secret,
            },
        },
    )

    assert response.status_code == 422

    assert synthetic_secret not in response.text

    assert response.headers["cache-control"] == "no-store"


def test_oversized_device_request_refused(client):
    session = create_session(client)

    response = client.post(
        "/api/account/devices/register",
        headers=headers(session["accessToken"]),
        json={
            "deviceName": "A" * 20000,
            "deviceType": "mobile",
        },
    )

    assert response.status_code == 413
    assert error_code(response) == "REQUEST_TOO_LARGE"


def test_compromise_revokes_bound_http_session(
    client,
    monkeypatch,
):
    session = create_session(client)

    device = register_device(
        client,
        session["accessToken"],
    )

    future = clock.now() + timedelta(seconds=10)

    monkeypatch.setattr(
        clock,
        "now",
        lambda: future,
    )

    response = client.post(
        "/api/account/devices/"
        + device["deviceId"]
        + "/compromise",
        headers=headers(device["accessToken"]),
    )

    assert response.status_code == 200

    assert response.json()["sessionInvalidated"] is True

    assert response.json()["device"]["status"] == (
        "COMPROMISED"
    )

    identity = client.get(
        "/api/account/identity",
        headers=headers(device["accessToken"]),
    )

    assert identity.status_code == 401


def test_other_account_compromise_refused_http(client):
    first = create_session(
        client,
        "first@example.test",
    )

    second = create_session(
        client,
        "second@example.test",
    )

    device = register_device(
        client,
        first["accessToken"],
    )

    response = client.post(
        "/api/account/devices/"
        + device["deviceId"]
        + "/compromise",
        headers=headers(second["accessToken"]),
    )

    assert response.status_code == 404
    assert error_code(response) == "DEVICE_NOT_FOUND"


def test_nonmember_approval_request_refused_http(client):
    session = create_session(client)

    device = register_device(
        client,
        session["accessToken"],
    )

    response = client.post(
        "/api/circles/circle_unknown/devices/approval-request",
        headers=headers(device["accessToken"]),
    )

    assert response.status_code == 403

    assert error_code(response) == (
        "ACTIVE_MEMBERSHIP_REQUIRED"
    )


def test_unauthenticated_approval_decision_refused(client):
    response = client.post(
        "/api/circles/circle_test/devices/dev_test/approval-decision",
        json={
            "decision": "APPROVE",
            "expectedUpdatedAt": "2026-12-03T10:00:00Z",
        },
    )

    assert response.status_code == 401


def test_device_registration_rate_limit(client):
    session = create_session(client)

    for _ in range(10):
        response = client.post(
            "/api/account/devices/register",
            headers=headers(session["accessToken"]),
            json={
                "deviceName": "Test Phone",
                "deviceType": "invalid",
            },
        )

        assert response.status_code == 422

    response = client.post(
        "/api/account/devices/register",
        headers=headers(session["accessToken"]),
        json={
            "deviceName": "Test Phone",
            "deviceType": "mobile",
        },
    )

    assert response.status_code == 429
    assert error_code(response) == "RATE_LIMITED"


def test_device_api_refuses_demo_mode(
    client,
    monkeypatch,
):
    session = create_session(client)

    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    response = client.get(
        "/api/account/identity",
        headers=headers(session["accessToken"]),
    )

    assert response.status_code == 503

    assert error_code(response) == (
        "ACCOUNT_MODE_UNAVAILABLE"
    )


CIRCLE_ID = "circle_http_approval"


@pytest.fixture
def approval_http(client, monkeypatch):
    from app import membership_service

    current_time = [clock.now()]

    monkeypatch.setattr(
        clock,
        "now",
        lambda: current_time[0],
    )

    def advance():
        current_time[0] += timedelta(seconds=10)

    admin_account = create_session(
        client,
        "admin-http@example.test",
    )

    member_account = create_session(
        client,
        "member-http@example.test",
    )

    admin = register_device(
        client,
        admin_account["accessToken"],
    )

    member = register_device(
        client,
        member_account["accessToken"],
    )

    advance()

    stamp = clock.format_timestamp(
        clock.now()
    )

    with database.transaction() as conn:
        conn.execute(
            """
            INSERT INTO circles (
                id, name, created_by_user_id, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                CIRCLE_ID,
                "Synthetic HTTP Approval Circle",
                admin["ownerId"],
                stamp,
            ),
        )

        for name, device in (
            ("admin", admin),
            ("member", member),
        ):
            member_id = "member_http_" + name

            conn.execute(
                """
                INSERT INTO circle_members (
                    member_id,
                    circle_id,
                    user_id,
                    status,
                    joined_at,
                    updated_at
                )
                VALUES (?, ?, ?, 'ACTIVE', ?, ?)
                """,
                (
                    member_id,
                    CIRCLE_ID,
                    device["ownerId"],
                    stamp,
                    stamp,
                ),
            )

            conn.execute(
                """
                INSERT INTO member_roles
                VALUES (?, 'MEMBER')
                """,
                (member_id,),
            )

            if name == "admin":
                conn.execute(
                    """
                    INSERT INTO member_roles
                    VALUES (?, 'CIRCLE_ADMIN')
                    """,
                    (member_id,),
                )

                conn.execute(
                    """
                    INSERT INTO member_permissions
                    VALUES (?, 'APPROVE_MEMBERSHIP')
                    """,
                    (member_id,),
                )

            membership_service._save_snapshot(
                conn,
                member_id,
                stamp,
                "Synthetic HTTP membership",
            )

        # Initial administrator bootstrap is test-only.
        conn.execute(
            """
            UPDATE devices
            SET trust_status = 'active'
            WHERE id = ?
            """,
            (admin["deviceId"],),
        )

        conn.execute(
            """
            INSERT INTO device_trust_history (
                device_id,
                previous_status,
                new_status,
                effective_at,
                reason
            )
            VALUES (?, 'SUSPENDED', 'ACTIVE', ?, ?)
            """,
            (
                admin["deviceId"],
                stamp,
                "Synthetic HTTP administrator activation",
            ),
        )

        conn.execute(
            """
            INSERT INTO circle_device_trust (
                circle_id,
                device_id,
                member_id,
                status,
                requested_at,
                updated_at,
                decided_by_member_id
            )
            VALUES (?, ?, ?, 'TRUSTED', ?, ?, ?)
            """,
            (
                CIRCLE_ID,
                admin["deviceId"],
                "member_http_admin",
                stamp,
                stamp,
                "member_http_admin",
            ),
        )

        conn.execute(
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
            VALUES (?, ?, NULL, 'TRUSTED', ?, ?, ?)
            """,
            (
                CIRCLE_ID,
                admin["deviceId"],
                stamp,
                "member_http_admin",
                "Synthetic HTTP administrator trust",
            ),
        )

    return client, admin, member, advance


def request_http_approval(env):
    client, _, member, advance = env

    advance()

    response = client.post(
        "/api/circles/"
        + CIRCLE_ID
        + "/devices/approval-request",
        headers=headers(member["accessToken"]),
    )

    assert response.status_code == 200

    assert response.headers["cache-control"] == "no-store"

    return response.json()


def decide_http_approval(
    env,
    pending,
    decision="APPROVE",
    actor="admin",
    expected_updated_at=None,
):
    client, admin, member, advance = env

    advance()

    acting_device = (
        admin if actor == "admin" else member
    )

    return client.post(
        "/api/circles/"
        + CIRCLE_ID
        + "/devices/"
        + pending["deviceId"]
        + "/approval-decision",
        headers=headers(
            acting_device["accessToken"]
        ),
        json={
            "decision": decision,
            "expectedUpdatedAt": (
                expected_updated_at
                if expected_updated_at is not None
                else pending["updatedAt"]
            ),
        },
    )


def test_http_administrator_approves_device(approval_http):
    client, _, member, _ = approval_http

    pending = request_http_approval(
        approval_http
    )

    assert pending["status"] == "PENDING_APPROVAL"

    response = decide_http_approval(
        approval_http,
        pending,
    )

    assert response.status_code == 200

    assert response.json()["status"] == "TRUSTED"

    session = client.get(
        "/api/auth/session",
        headers=headers(member["accessToken"]),
    )

    assert session.status_code == 200

    identity = session.json()

    assert identity["deviceId"] == member["deviceId"]
    assert identity["circleId"] == CIRCLE_ID
    assert identity["memberId"] == "member_http_member"
    assert identity["deviceStatus"] == "ACTIVE"
    assert identity["circleTrustStatus"] == "TRUSTED"
    assert identity["verificationAccessGranted"] is True


def test_http_administrator_rejects_device(approval_http):
    client, _, member, _ = approval_http

    pending = request_http_approval(
        approval_http
    )

    response = decide_http_approval(
        approval_http,
        pending,
        decision="REJECT",
    )

    assert response.status_code == 200
    assert response.json()["status"] == "REJECTED"

    session = client.get(
        "/api/auth/session",
        headers=headers(member["accessToken"]),
    )

    assert session.status_code == 200

    assert session.json()["deviceStatus"] == "SUSPENDED"
    assert session.json()["circleTrustStatus"] == "REJECTED"
    assert session.json()["verificationAccessGranted"] is False


def test_http_member_cannot_approve_device(approval_http):
    pending = request_http_approval(
        approval_http
    )

    response = decide_http_approval(
        approval_http,
        pending,
        actor="member",
    )

    assert response.status_code == 403
    assert error_code(response) == "DEVICE_APPROVAL_FORBIDDEN"


def test_http_duplicate_approval_refused(approval_http):
    pending = request_http_approval(
        approval_http
    )

    first = decide_http_approval(
        approval_http,
        pending,
    )

    assert first.status_code == 200

    second = decide_http_approval(
        approval_http,
        pending,
    )

    assert second.status_code == 409
    assert error_code(second) == "DEVICE_APPROVAL_CONFLICT"


def test_http_rejection_and_resubmission(approval_http):
    first = request_http_approval(
        approval_http
    )

    rejected = decide_http_approval(
        approval_http,
        first,
        decision="REJECT",
    )

    assert rejected.status_code == 200

    second = request_http_approval(
        approval_http
    )

    assert second["status"] == "PENDING_APPROVAL"

    assert second["updatedAt"] != first["updatedAt"]

    stale = decide_http_approval(
        approval_http,
        second,
        expected_updated_at=first["updatedAt"],
    )

    assert stale.status_code == 409

    assert error_code(stale) == "DEVICE_APPROVAL_CONFLICT"

    accepted = decide_http_approval(
        approval_http,
        second,
    )

    assert accepted.status_code == 200
    assert accepted.json()["status"] == "TRUSTED"


def test_http_compromised_admin_cannot_approve(approval_http):
    client, admin, _, advance = approval_http

    pending = request_http_approval(
        approval_http
    )

    advance()

    reported = client.post(
        "/api/account/devices/"
        + admin["deviceId"]
        + "/compromise",
        headers=headers(admin["accessToken"]),
    )

    assert reported.status_code == 200

    response = decide_http_approval(
        approval_http,
        pending,
    )

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHENTICATED"


def test_session_returns_registered_device(client):
    account = create_session(client)

    device = register_device(
        client,
        account["accessToken"],
    )

    response = client.get(
        "/api/auth/session",
        headers=headers(device["accessToken"]),
    )

    assert response.status_code == 200

    result = response.json()

    assert result["fullName"] == account["fullName"]
    assert result["email"] == account["email"]
    assert result["userId"] == account["userId"]
    assert result["emailVerified"] is False

    assert result["deviceId"] == device["deviceId"]
    assert result["deviceStatus"] == "SUSPENDED"

    assert result["verificationAccessGranted"] is False

    assert response.headers["cache-control"] == "no-store"


def test_session_returns_recognized_device(client):
    account = create_session(client)

    device = register_device(
        client,
        account["accessToken"],
    )

    fresh = login(client)

    bound = bind_device(
        client,
        fresh["accessToken"],
        device,
    )

    assert bound.status_code == 200

    response = client.get(
        "/api/auth/session",
        headers=headers(
            bound.json()["accessToken"]
        ),
    )

    assert response.status_code == 200

    assert response.json()["deviceId"] == device["deviceId"]


def test_session_response_does_not_expose_secrets(client):
    account = create_session(client)

    device = register_device(
        client,
        account["accessToken"],
    )

    response = client.get(
        "/api/auth/session",
        headers=headers(device["accessToken"]),
    )

    assert response.status_code == 200

    for secret in (
        device["accessToken"],
        device["deviceRecognitionCredential"],
        PASSWORD,
    ):
        assert secret not in response.text

    for field in (
        "privateKey",
        "private_key",
        "password_hash",
        "credential_hash",
        "accessToken",
        "deviceRecognitionCredential",
    ):
        assert field not in response.json()


def get_pending_approvals(
    env,
    actor="admin",
    circle_id=CIRCLE_ID,
):
    client, admin, member, _ = env

    device = admin if actor == "admin" else member

    return client.get(
        "/api/circles/"
        + circle_id
        + "/devices/pending-approvals",
        headers=headers(device["accessToken"]),
    )


def test_pending_approval_list_empty(approval_http):
    response = get_pending_approvals(
        approval_http
    )

    assert response.status_code == 200

    assert response.json() == {
        "circleId": CIRCLE_ID,
        "pendingApprovals": [],
    }


def test_admin_can_list_pending_device(approval_http):
    pending = request_http_approval(
        approval_http
    )

    response = get_pending_approvals(
        approval_http
    )

    assert response.status_code == 200

    assert response.headers["cache-control"] == "no-store"

    rows = response.json()["pendingApprovals"]

    assert len(rows) == 1

    record = rows[0]

    assert record["deviceId"] == pending["deviceId"]
    assert record["memberId"] == pending["memberId"]
    assert record["updatedAt"] == pending["updatedAt"]

    assert record["status"] == "PENDING_APPROVAL"
    assert record["deviceStatus"] == "SUSPENDED"
    assert record["membershipStatus"] == "ACTIVE"

    assert record["deviceName"] == "Synthetic Test Phone"
    assert record["canDecide"] is True


def test_pending_list_refuses_normal_member(approval_http):
    request_http_approval(
        approval_http
    )

    response = get_pending_approvals(
        approval_http,
        actor="member",
    )

    assert response.status_code == 403

    assert error_code(response) == (
        "DEVICE_APPROVAL_FORBIDDEN"
    )


def test_pending_list_refuses_wrong_circle(approval_http):
    response = get_pending_approvals(
        approval_http,
        circle_id="circle_other",
    )

    assert response.status_code == 403

    assert error_code(response) == (
        "ACTIVE_MEMBERSHIP_REQUIRED"
    )


def test_pending_list_requires_authentication(client):
    response = client.get(
        "/api/circles/"
        + CIRCLE_ID
        + "/devices/pending-approvals"
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "decision",
    ("APPROVE", "REJECT"),
)
def test_decided_request_leaves_pending_list(
    approval_http,
    decision,
):
    pending = request_http_approval(
        approval_http
    )

    result = decide_http_approval(
        approval_http,
        pending,
        decision=decision,
    )

    assert result.status_code == 200

    response = get_pending_approvals(
        approval_http
    )

    assert response.status_code == 200

    assert response.json()["pendingApprovals"] == []


def test_pending_list_does_not_expose_credentials(approval_http):
    _, admin, member, _ = approval_http

    request_http_approval(
        approval_http
    )

    response = get_pending_approvals(
        approval_http
    )

    assert response.status_code == 200

    for device in (admin, member):
        assert device["accessToken"] not in response.text

        assert device["deviceRecognitionCredential"] not in (
            response.text
        )

    for field in (
        "privateKey",
        "private_key",
        "credential_hash",
        "password_hash",
        "deviceRecognitionCredential",
        "accessToken",
    ):
        assert field not in response.text


def test_compromised_target_cannot_be_decided_from_list(
    approval_http,
):
    client, _, member, advance = approval_http

    request_http_approval(
        approval_http
    )

    advance()

    compromised = client.post(
        "/api/account/devices/"
        + member["deviceId"]
        + "/compromise",
        headers=headers(member["accessToken"]),
    )

    assert compromised.status_code == 200

    response = get_pending_approvals(
        approval_http
    )

    assert response.status_code == 200

    record = response.json()["pendingApprovals"][0]

    assert record["deviceStatus"] == "COMPROMISED"
    assert record["canDecide"] is False


def test_pending_list_refuses_missing_history(approval_http):
    pending = request_http_approval(
        approval_http
    )

    with database.transaction() as conn:
        _mutate_test_history(conn,
            """
            DELETE FROM circle_device_trust_history
            WHERE circle_id = ?
              AND device_id = ?
            """,
            (
                CIRCLE_ID,
                pending["deviceId"],
            ),
        )

    response = get_pending_approvals(
        approval_http
    )

    assert response.status_code == 503

    assert error_code(response) == (
        "DEPENDENCY_UNAVAILABLE"
    )

    assert response.headers["cache-control"] == "no-store"



def _mutate_test_history(connection, sql, parameters=()):
    """Construct synthetic legacy/corrupt history in isolated tests.

    Test-only fixture preparation. Restore the relevant trigger
    immediately within the same transaction. Never use this
    helper in application code or against an application database.
    """
    import re

    match = re.match(
        r"^\s*(DELETE\s+FROM|UPDATE)\s+"
        r"(device_trust_history|"
        r"circle_device_trust_history|"
        r"membership_history)\b",
        sql,
        re.IGNORECASE,
    )

    assert match is not None
    assert connection.in_transaction

    operation = (
        "delete"
        if match.group(1).upper().startswith("DELETE")
        else "update"
    )

    table = match.group(2).lower()

    trigger_name = f"{table}_immutable_{operation}"

    row = connection.execute(
        """
        SELECT sql
        FROM sqlite_master
        WHERE type = 'trigger'
          AND name = ?
          AND tbl_name = ?
        """,
        (trigger_name, table),
    ).fetchone()

    assert row is not None, (
        "Expected history protection must be installed."
    )

    trigger_sql = row[0]

    connection.execute(
        f"DROP TRIGGER {trigger_name}"
    )

    try:
        return connection.execute(
            sql,
            parameters,
        )

    finally:
        connection.execute(trigger_sql)
