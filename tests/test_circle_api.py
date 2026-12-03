"""HTTP regression tests for account circle onboarding."""

from datetime import timedelta

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import database, clock
from app.account_api import create_account_router
from app.device_api import create_device_router
from app.circle_api import create_circle_router


PASSWORD = "Synthetic-Circle-API-Password"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "circle-api-test.db",
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    initial_time = clock.now()
    current = [initial_time]

    def advance():
        current[0] += timedelta(seconds=10)

    monkeypatch.setattr(
        clock,
        "now",
        lambda: current[0],
    )

    database.initialize_database()

    application = FastAPI()

    application.include_router(
        create_account_router()
    )

    application.include_router(
        create_device_router()
    )

    application.include_router(
        create_circle_router()
    )

    with TestClient(application) as test_client:
        yield test_client, advance


def headers(token):
    return {
        "Authorization": "Bearer " + token,
    }


def error_code(response):
    return response.json()["detail"]["code"]


def create_account_session(http, email):
    registered = http.post(
        "/api/auth/register",
        json={
            "fullName": "Synthetic Circle User",
            "email": email,
            "password": PASSWORD,
            "confirmPassword": PASSWORD,
        },
    )

    assert registered.status_code == 201

    login = http.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": PASSWORD,
        },
    )

    assert login.status_code == 200

    return login.json()


def register_device(http, session):
    response = http.post(
        "/api/account/devices/register",
        headers=headers(
            session["accessToken"]
        ),
        json={
            "deviceName": "Synthetic Test Device",
            "deviceType": "mobile",
        },
    )

    assert response.status_code == 201

    return response.json()


def new_device(http, email):
    session = create_account_session(
        http,
        email,
    )

    return register_device(
        http,
        session,
    )


def create_circle(http, advance, admin):
    advance()

    response = http.post(
        "/api/circles",
        headers=headers(
            admin["accessToken"]
        ),
        json={
            "circleName": "Synthetic Family Circle",
        },
    )

    assert response.status_code == 201

    return response.json()


def issue_invitation(http, admin, circle_id):
    response = http.post(
        f"/api/circles/{circle_id}/invitations",
        headers=headers(
            admin["accessToken"]
        ),
    )

    assert response.status_code == 201

    return response.json()


def accept_invitation(http, applicant, invitation):
    response = http.post(
        "/api/circles/invitations/accept",
        headers=headers(
            applicant["accessToken"]
        ),
        json={
            "invitationCode": invitation["invitationCode"],
        },
    )

    assert response.status_code == 201

    return response.json()["application"]


def status(http, device):
    response = http.get(
        "/api/account/onboarding-status",
        headers=headers(
            device["accessToken"]
        ),
    )

    assert response.status_code == 200

    assert response.headers["Cache-Control"] == "no-store"

    return response.json()


@pytest.fixture
def circle_env(client):
    http, advance = client

    admin = new_device(
        http,
        "admin@example.test",
    )

    result = create_circle(
        http,
        advance,
        admin,
    )

    return http, advance, admin, result


@pytest.fixture
def application_env(circle_env):
    http, advance, admin, result = circle_env

    circle_id = result["circle"]["circleId"]

    invitation = issue_invitation(
        http,
        admin,
        circle_id,
    )

    applicant = new_device(
        http,
        "applicant@example.test",
    )

    advance()

    application = accept_invitation(
        http,
        applicant,
        invitation,
    )

    return (
        http,
        advance,
        admin,
        result,
        applicant,
        application,
        invitation,
    )


def decide_application(env, decision="APPROVE", version=None):
    (
        http,
        advance,
        admin,
        result,
        applicant,
        application,
        invitation,
    ) = env

    circle_id = result["circle"]["circleId"]

    application_id = application["applicationId"]

    return http.post(
        f"/api/circles/{circle_id}/membership-applications/"
        f"{application_id}/decision",
        headers=headers(
            admin["accessToken"]
        ),
        json={
            "decision": decision,
            "expectedUpdatedAt": (
                application["updatedAt"]
                if version is None else version
            ),
        },
    )


def test_http_onboarding_requires_authentication(client):
    http, _ = client

    response = http.get(
        "/api/account/onboarding-status"
    )

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHENTICATED"


def test_http_account_only_onboarding(client):
    http, _ = client

    session = create_account_session(
        http,
        "account-only@example.test",
    )

    result = status(
        http,
        session,
    )

    assert result["state"] == (
        "DEVICE_REGISTRATION_REQUIRED"
    )

    assert result["verificationAccessGranted"] is False


def test_http_device_requires_circle(client):
    http, _ = client

    device = new_device(
        http,
        "new-device@example.test",
    )

    result = status(
        http,
        device,
    )

    assert result["state"] == "CIRCLE_REQUIRED"
    assert result["canCreateCircle"] is True
    assert result["canJoinCircle"] is True


def test_http_create_circle(circle_env):
    http, _, admin, result = circle_env

    assert result["membership"]["status"] == "ACTIVE"

    assert "CIRCLE_ADMIN" in result["membership"]["roles"]

    current = status(
        http,
        admin,
    )

    assert current["state"] == "VERIFICATION_READY"


def test_http_circle_creation_requires_device(client):
    http, _ = client

    session = create_account_session(
        http,
        "unbound@example.test",
    )

    response = http.post(
        "/api/circles",
        headers=headers(
            session["accessToken"]
        ),
        json={
            "circleName": "Not Allowed",
        },
    )

    assert response.status_code == 403


def test_http_duplicate_circle_refused(circle_env):
    http, _, admin, _ = circle_env

    response = http.post(
        "/api/circles",
        headers=headers(
            admin["accessToken"]
        ),
        json={
            "circleName": "Another Circle",
        },
    )

    assert response.status_code == 409
    assert error_code(response) == "ACTIVE_CIRCLE_EXISTS"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"circleName": ""},
        {"circleName": 123},
        {"circleName": "A" * 101},
        {
            "circleName": "Valid Name",
            "userId": "unexpected-field",
        },
    ],
)
def test_http_invalid_circle_body(client, payload):
    http, _ = client

    admin = new_device(
        http,
        "invalid-body@example.test",
    )

    response = http.post(
        "/api/circles",
        headers=headers(
            admin["accessToken"]
        ),
        json=payload,
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_INPUT"


def test_http_generate_invitation(circle_env):
    http, _, admin, result = circle_env

    circle_id = result["circle"]["circleId"]

    invitation = issue_invitation(
        http,
        admin,
        circle_id,
    )

    assert invitation["circleId"] == circle_id
    assert invitation["status"] == "ISSUED"
    assert len(invitation["invitationCode"]) == 43


def test_http_accept_invitation(application_env):
    http, _, _, _, applicant, application, _ = application_env

    assert application["status"] == "PENDING_APPROVAL"

    current = status(
        http,
        applicant,
    )

    assert current["state"] == "MEMBERSHIP_PENDING"
    assert current["verificationAccessGranted"] is False


def test_http_invitation_replay_refused(application_env):
    http, _, _, _, _, _, invitation = application_env

    second = new_device(
        http,
        "second-applicant@example.test",
    )

    response = http.post(
        "/api/circles/invitations/accept",
        headers=headers(
            second["accessToken"]
        ),
        json={
            "invitationCode": invitation["invitationCode"],
        },
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_INVITATION"


def test_http_pending_applications(application_env):
    http, _, admin, result, _, application, _ = application_env

    circle_id = result["circle"]["circleId"]

    response = http.get(
        f"/api/circles/{circle_id}/membership-applications",
        headers=headers(
            admin["accessToken"]
        ),
    )

    assert response.status_code == 200

    rows = response.json()["pendingApplications"]

    assert len(rows) == 1

    assert rows[0]["applicationId"] == (
        application["applicationId"]
    )

    assert rows[0]["canApprove"] is True


def test_http_applicant_cannot_list_applications(application_env):
    http, _, _, result, applicant, _, _ = application_env

    circle_id = result["circle"]["circleId"]

    response = http.get(
        f"/api/circles/{circle_id}/membership-applications",
        headers=headers(
            applicant["accessToken"]
        ),
    )

    assert response.status_code == 403


def test_http_approve_membership(application_env):
    http, _, _, _, applicant, _, _ = application_env

    response = decide_application(
        application_env
    )

    assert response.status_code == 200

    assert response.json()["application"]["status"] == (
        "APPROVED"
    )

    current = status(
        http,
        applicant,
    )

    assert current["state"] == "DEVICE_APPROVAL_REQUIRED"
    assert current["verificationAccessGranted"] is False


def test_http_reject_membership(application_env):
    http, _, _, _, applicant, _, _ = application_env

    response = decide_application(
        application_env,
        decision="REJECT",
    )

    assert response.status_code == 200

    current = status(
        http,
        applicant,
    )

    assert current["state"] == "MEMBERSHIP_REJECTED"
    assert current["canJoinCircle"] is True


def test_http_duplicate_decision_refused(application_env):
    assert decide_application(
        application_env
    ).status_code == 200

    duplicate = decide_application(
        application_env
    )

    assert duplicate.status_code == 409

    assert error_code(duplicate) == (
        "MEMBERSHIP_APPLICATION_CONFLICT"
    )


def test_http_stale_decision_refused(application_env):
    response = decide_application(
        application_env,
        version="stale-version",
    )

    assert response.status_code == 409

    assert error_code(response) == (
        "MEMBERSHIP_APPLICATION_CONFLICT"
    )


def test_http_circle_directory(circle_env):
    http, _, admin, result = circle_env

    circle_id = result["circle"]["circleId"]

    response = http.get(
        f"/api/circles/{circle_id}",
        headers=headers(
            admin["accessToken"]
        ),
    )

    assert response.status_code == 200

    directory = response.json()

    assert len(directory["members"]) == 1
    assert len(directory["devices"]) == 1

    assert directory["permissions"]["canInviteMembers"] is True


def test_http_untrusted_member_directory_refused(application_env):
    http, _, _, result, applicant, _, _ = application_env

    assert decide_application(
        application_env
    ).status_code == 200

    circle_id = result["circle"]["circleId"]

    response = http.get(
        f"/api/circles/{circle_id}",
        headers=headers(
            applicant["accessToken"]
        ),
    )

    assert response.status_code == 403

    assert error_code(response) == (
        "TRUSTED_DEVICE_REQUIRED"
    )


def test_http_complete_onboarding_lifecycle(application_env):
    (
        http,
        advance,
        admin,
        result,
        applicant,
        application,
        invitation,
    ) = application_env

    circle_id = result["circle"]["circleId"]
    device_id = applicant["deviceId"]

    assert status(
        http,
        applicant,
    )["state"] == "MEMBERSHIP_PENDING"

    assert decide_application(
        application_env
    ).status_code == 200

    assert status(
        http,
        applicant,
    )["state"] == "DEVICE_APPROVAL_REQUIRED"

    advance()

    pending = http.post(
        f"/api/circles/{circle_id}/devices/approval-request",
        headers=headers(
            applicant["accessToken"]
        ),
    )

    assert pending.status_code == 200

    assert status(
        http,
        applicant,
    )["state"] == "DEVICE_APPROVAL_PENDING"

    advance()

    approved = http.post(
        f"/api/circles/{circle_id}/devices/"
        f"{device_id}/approval-decision",
        headers=headers(
            admin["accessToken"]
        ),
        json={
            "decision": "APPROVE",
            "expectedUpdatedAt": pending.json()["updatedAt"],
        },
    )

    assert approved.status_code == 200

    final = status(
        http,
        applicant,
    )

    assert final["state"] == "VERIFICATION_READY"

    assert final["verificationAccessGranted"] is True

    directory = http.get(
        f"/api/circles/{circle_id}",
        headers=headers(
            applicant["accessToken"]
        ),
    )

    assert directory.status_code == 200

    assert len(directory.json()["members"]) == 2
    assert len(directory.json()["devices"]) == 2

    assert directory.json()["permissions"] == {
        "canInviteMembers": False,
        "canApproveMembership": False,
        "canApproveDevices": False,
    }


def test_http_invitation_validation_does_not_echo_secret(circle_env):
    http, _, admin, _ = circle_env

    synthetic_secret = "Synthetic-Secret-Should-Not-Be-Echoed"

    response = http.post(
        "/api/circles/invitations/accept",
        headers=headers(
            admin["accessToken"]
        ),
        json={
            "invitationCode": synthetic_secret,
        },
    )

    assert response.status_code == 422

    assert synthetic_secret not in response.text

    assert response.headers["Cache-Control"] == "no-store"


def test_http_circle_body_size_limit(circle_env):
    http, _, admin, _ = circle_env

    response = http.post(
        "/api/circles",
        headers=headers(
            admin["accessToken"]
        ),
        json={
            "circleName": "A" * 20000,
        },
    )

    assert response.status_code == 413

    assert error_code(response) == "REQUEST_TOO_LARGE"

    assert response.headers["Cache-Control"] == "no-store"


def test_http_circle_api_refuses_demo_mode(circle_env, monkeypatch):
    http, _, admin, _ = circle_env

    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    response = http.get(
        "/api/account/onboarding-status",
        headers=headers(
            admin["accessToken"]
        ),
    )

    assert response.status_code == 503

    assert error_code(response) == "ACCOUNT_MODE_UNAVAILABLE"


def test_http_same_second_circle_creation(client):
    http, advance = client

    device = new_device(
        http,
        "same-second-creator@example.test",
    )

    token = device["accessToken"]

    response = http.post(
        "/api/circles",
        headers=headers(token),
        json={
            "circleName": "Synthetic Timing Circle",
        },
    )

    assert response.status_code == 409

    assert error_code(response) == (
        "TRUST_EVENT_TIME_CONFLICT"
    )

    current = status(http, device)

    assert current["state"] == "CIRCLE_REQUIRED"
    assert current["circle"] is None
    assert current["membership"] is None
    assert current["verificationAccessGranted"] is False

    from contextlib import closing

    with closing(database.get_connection()) as conn:
        for table in (
            "circles",
            "circle_members",
            "circle_device_trust",
            "circle_device_trust_history",
        ):
            assert conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0] == 0

    result = create_circle(
        http,
        advance,
        device,
    )

    assert result["membership"]["status"] == "ACTIVE"

    assert status(
        http,
        device,
    )["state"] == "VERIFICATION_READY"


def test_http_same_second_device_approval(application_env):
    http, advance, admin, result, applicant, _, _ = (
        application_env
    )

    circle_id = result["circle"]["circleId"]
    device_id = applicant["deviceId"]

    assert decide_application(
        application_env
    ).status_code == 200

    advance()

    pending = http.post(
        f"/api/circles/{circle_id}/devices/approval-request",
        headers=headers(applicant["accessToken"]),
    )

    assert pending.status_code == 200

    payload = {
        "decision": "APPROVE",
        "expectedUpdatedAt": pending.json()["updatedAt"],
    }

    endpoint = (
        f"/api/circles/{circle_id}/devices/"
        f"{device_id}/approval-decision"
    )

    conflict = http.post(
        endpoint,
        headers=headers(admin["accessToken"]),
        json=payload,
    )

    assert conflict.status_code == 409

    assert error_code(conflict) == (
        "TRUST_EVENT_TIME_CONFLICT"
    )

    current = status(http, applicant)

    assert current["state"] == "DEVICE_APPROVAL_PENDING"
    assert current["verificationAccessGranted"] is False

    advance()

    approved = http.post(
        endpoint,
        headers=headers(admin["accessToken"]),
        json=payload,
    )

    assert approved.status_code == 200

    assert status(
        http,
        applicant,
    )["state"] == "VERIFICATION_READY"


def test_http_same_second_compromise_report(client):
    http, advance = client

    device = new_device(
        http,
        "same-second-compromise@example.test",
    )

    token = device["accessToken"]

    endpoint = (
        f"/api/account/devices/"
        f"{device['deviceId']}/compromise"
    )

    conflict = http.post(
        endpoint,
        headers=headers(token),
    )

    assert conflict.status_code == 409

    assert error_code(conflict) == (
        "TRUST_EVENT_TIME_CONFLICT"
    )

    current = status(http, device)

    assert current["identity"]["deviceStatus"] == "SUSPENDED"
    assert current["verificationAccessGranted"] is False

    advance()

    reported = http.post(
        endpoint,
        headers=headers(token),
    )

    assert reported.status_code == 200

    assert reported.json()["device"]["status"] == (
        "COMPROMISED"
    )

    assert reported.json()["sessionInvalidated"] is True

    refused = http.get(
        "/api/account/onboarding-status",
        headers=headers(token),
    )

    assert refused.status_code == 401

    assert error_code(refused) == "UNAUTHENTICATED"


def test_http_same_second_device_approval_retry(
    application_env,
):
    http, advance, admin, result, applicant, _, _ = (
        application_env
    )

    circle_id = result["circle"]["circleId"]
    device_id = applicant["deviceId"]

    assert decide_application(
        application_env
    ).status_code == 200

    advance()

    request_endpoint = (
        f"/api/circles/{circle_id}/devices/approval-request"
    )

    pending = http.post(
        request_endpoint,
        headers=headers(applicant["accessToken"]),
    )

    assert pending.status_code == 200

    advance()

    rejected = http.post(
        f"/api/circles/{circle_id}/devices/"
        f"{device_id}/approval-decision",
        headers=headers(admin["accessToken"]),
        json={
            "decision": "REJECT",
            "expectedUpdatedAt": pending.json()["updatedAt"],
        },
    )

    assert rejected.status_code == 200

    conflict = http.post(
        request_endpoint,
        headers=headers(applicant["accessToken"]),
    )

    assert conflict.status_code == 409

    assert error_code(conflict) == (
        "TRUST_EVENT_TIME_CONFLICT"
    )

    assert status(
        http,
        applicant,
    )["state"] == "DEVICE_APPROVAL_REJECTED"

    advance()

    retried = http.post(
        request_endpoint,
        headers=headers(applicant["accessToken"]),
    )

    assert retried.status_code == 200

    assert retried.json()["status"] == "PENDING_APPROVAL"

    assert status(
        http,
        applicant,
    )["state"] == "DEVICE_APPROVAL_PENDING"


def test_new_circle_credential_compatibility(circle_env):
    from app import credential_registry as registry

    from app.credential_commitment import (
        calculate_credential_commitment,
    )

    http, advance, admin, result = circle_env

    member_id = result["membership"]["memberId"]

    assert member_id.startswith("member_")

    assert status(
        http,
        admin,
    )["verificationAccessGranted"] is True

    assert registry.get_member_credential(
        member_id
    ) is None

    advance()

    secret = bytes(range(32))

    credential = registry.issue_credential_v1(
        member_id=member_id,
        secret=secret,
        expires_at=clock.now() + timedelta(days=30),
    )

    assert credential["memberId"] == member_id
    assert credential["status"] == "ACTIVE"

    expected = calculate_credential_commitment(
        member_id=member_id,
        credential_id=credential["credentialId"],
        secret=secret,
    )

    assert credential["credentialCommitment"] == expected

    stored = registry.get_member_credential(
        member_id
    )

    assert stored == credential

    assert "secret" not in stored
    assert "privateWitness" not in stored


def test_approved_member_credential_compatibility(application_env):
    from app import credential_registry as registry

    http, advance, admin, result, applicant, _, _ = (
        application_env
    )

    circle_id = result["circle"]["circleId"]
    device_id = applicant["deviceId"]

    approved = decide_application(
        application_env
    )

    assert approved.status_code == 200

    member_id = approved.json()["membership"]["memberId"]

    assert registry.get_member_credential(
        member_id
    ) is None

    assert status(
        http,
        applicant,
    )["verificationAccessGranted"] is False

    advance()

    pending = http.post(
        f"/api/circles/{circle_id}/devices/approval-request",
        headers=headers(applicant["accessToken"]),
    )

    assert pending.status_code == 200

    advance()

    trusted = http.post(
        f"/api/circles/{circle_id}/devices/"
        f"{device_id}/approval-decision",
        headers=headers(admin["accessToken"]),
        json={
            "decision": "APPROVE",
            "expectedUpdatedAt": pending.json()["updatedAt"],
        },
    )

    assert trusted.status_code == 200

    assert status(
        http,
        applicant,
    )["verificationAccessGranted"] is True

    advance()

    credential = registry.issue_credential_v1(
        member_id=member_id,
        secret=bytes(range(32)),
        expires_at=clock.now() + timedelta(days=30),
    )

    assert credential["memberId"] == member_id

    assert registry.get_member_credential(
        member_id
    ) == credential

    assert registry.get_member_credential(
        result["membership"]["memberId"]
    ) is None


def test_account_credential_transaction_rollback(circle_env):
    from app import credential_registry as registry

    http, advance, admin, result = circle_env

    member_id = result["membership"]["memberId"]

    advance()

    with pytest.raises(
        RuntimeError,
        match="Synthetic provisioning rollback",
    ):
        with database.transaction() as conn:
            credential = registry.issue_credential_v1(
                member_id=member_id,
                secret=bytes(range(32)),
                expires_at=clock.now() + timedelta(days=30),
                connection=conn,
            )

            assert credential["memberId"] == member_id

            raise RuntimeError(
                "Synthetic provisioning rollback"
            )

    assert registry.get_member_credential(
        member_id
    ) is None


def test_account_credential_issuance_is_internal(client):
    http, _ = client

    response = http.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert not any(
        "credential" in path.lower()
        or "witness" in path.lower()
        for path in paths
    )
