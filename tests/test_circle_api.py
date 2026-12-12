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

    # Deliberately do not advance the clock.

    response = http.post(
        "/api/circles",
        headers=headers(token),
        json={
            "circleName": "Synthetic Timing Circle",
        },
    )

    assert response.status_code == 201

    result = response.json()

    assert result["membership"]["status"] == "ACTIVE"

    assert result["identity"]["deviceStatus"] == "ACTIVE"

    assert result["identity"]["circleTrustStatus"] == "TRUSTED"

    assert result["identity"]["verificationAccessGranted"] is True

    current = status(http, device)

    assert current["state"] == "VERIFICATION_READY"

    assert current["verificationAccessGranted"] is True

    from app import device_registry

    history = device_registry.get_device_trust_history(
        device["deviceId"]
    )

    assert len(history) == 2

    assert history[0]["new_status"] == "SUSPENDED"
    assert history[1]["new_status"] == "ACTIVE"

    assert history[0]["effective_at"] == (
        history[1]["effective_at"]
    )

    assert history[1]["event_id"] > history[0]["event_id"]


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

    # Deliberately do not advance the clock.

    reported = http.post(
        endpoint,
        headers=headers(token),
    )

    assert reported.status_code == 200

    assert reported.json()["device"]["status"] == (
        "COMPROMISED"
    )

    assert reported.json()["changed"] is True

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


def test_http_circle_description_round_trip(client):
    http, advance = client

    admin = new_device(
        http,
        "description-admin@example.test",
    )

    advance()

    description = "Our family verification circle."

    response = http.post(
        "/api/circles",
        headers=headers(admin["accessToken"]),
        json={
            "circleName": "Description Circle",
            "description": description,
        },
    )

    assert response.status_code == 201

    circle = response.json()["circle"]

    assert circle["description"] == description

    response = http.get(
        f"/api/circles/{circle['circleId']}",
        headers=headers(admin["accessToken"]),
    )

    assert response.status_code == 200
    assert response.json()["circle"]["description"] == description

    state = status(http, admin)

    assert state["circle"]["description"] == description


@pytest.mark.parametrize(
    "description",
    [
        123,
        True,
        [],
        {},
        "A" * 501,
        "Invalid\x00Description",
    ],
)
def test_http_invalid_circle_description(
    client,
    description,
):
    http, advance = client

    admin = new_device(
        http,
        "invalid-description@example.test",
    )

    advance()

    response = http.post(
        "/api/circles",
        headers=headers(admin["accessToken"]),
        json={
            "circleName": "Valid Circle",
            "description": description,
        },
    )

    assert response.status_code == 422

    assert error_code(response) in {
        "INVALID_INPUT",
        "INVALID_CIRCLE_DESCRIPTION",
    }


def test_http_circle_description_omitted(circle_env):
    _, _, _, result = circle_env

    assert result["circle"]["description"] is None


def test_http_invitation_history_empty(circle_env):
    http, _, admin, result = circle_env

    circle_id = result["circle"]["circleId"]

    response = http.get(
        f"/api/circles/{circle_id}/invitations",
        headers=headers(admin["accessToken"]),
    )

    assert response.status_code == 200

    assert response.json() == {
        "circleId": circle_id,
        "invitations": [],
    }

    assert response.headers["Cache-Control"] == "no-store"


def test_http_invitation_history_metadata_only(circle_env):
    import hashlib

    http, _, admin, result = circle_env

    circle_id = result["circle"]["circleId"]

    invitation = issue_invitation(
        http,
        admin,
        circle_id,
    )

    response = http.get(
        f"/api/circles/{circle_id}/invitations",
        headers=headers(admin["accessToken"]),
    )

    assert response.status_code == 200

    records = response.json()["invitations"]

    assert len(records) == 1

    record = records[0]

    assert record["invitationId"] == invitation["invitationId"]
    assert record["status"] == "ISSUED"
    assert record["expiresAt"] == invitation["expiresAt"]

    assert "invitationCode" not in record
    assert "codeHash" not in record
    assert "code_hash" not in record

    secret = invitation["invitationCode"]

    digest = hashlib.sha256(
        secret.encode("ascii")
    ).hexdigest()

    assert secret not in response.text
    assert digest not in response.text


def test_http_invitation_history_used(application_env):
    (
        http,
        _,
        admin,
        result,
        applicant,
        application,
        invitation,
    ) = application_env

    circle_id = result["circle"]["circleId"]

    response = http.get(
        f"/api/circles/{circle_id}/invitations",
        headers=headers(admin["accessToken"]),
    )

    assert response.status_code == 200

    record = response.json()["invitations"][0]

    assert record["invitationId"] == invitation["invitationId"]
    assert record["status"] == "USED"
    assert record["consumedAt"] == application["submittedAt"]


def test_http_invitation_history_authentication_required(
    circle_env,
):
    http, _, _, result = circle_env

    circle_id = result["circle"]["circleId"]

    response = http.get(
        f"/api/circles/{circle_id}/invitations"
    )

    assert response.status_code == 401


def test_http_invitation_history_pending_applicant_refused(
    application_env,
):
    (
        http,
        _,
        admin,
        result,
        applicant,
        application,
        invitation,
    ) = application_env

    circle_id = result["circle"]["circleId"]

    response = http.get(
        f"/api/circles/{circle_id}/invitations",
        headers=headers(applicant["accessToken"]),
    )

    assert response.status_code == 403
    assert "invitations" not in response.json()
    assert invitation["invitationCode"] not in response.text


def test_http_lost_registration_response_replacement(client):
    http, advance = client

    email = "lost-registration@example.test"

    original = create_account_session(http, email)

    # Simulate successful registration whose response
    # is lost before the browser saves its credentials.
    register_device(http, original)

    # Retrying with the original session must fail.
    retry = http.post(
        "/api/account/devices/register",
        headers=headers(original["accessToken"]),
        json={
            "deviceName": "Synthetic Test Device",
            "deviceType": "mobile",
        },
    )

    assert retry.status_code == 401

    # Authenticate again without inheriting device trust.
    login = http.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": PASSWORD,
        },
    )

    assert login.status_code == 200

    fresh = login.json()

    current = status(http, fresh)

    assert current["state"] == "DEVICE_REGISTRATION_REQUIRED"
    assert current["verificationAccessGranted"] is False

    # Reconcile the authoritative device registry.
    response = http.get(
        "/api/account/devices",
        headers=headers(fresh["accessToken"]),
    )

    assert response.status_code == 200

    devices = response.json()["devices"]

    assert len(devices) == 1

    abandoned = devices[0]

    assert abandoned["status"] == "SUSPENDED"
    assert "deviceRecognitionCredential" not in abandoned
    assert "privateKey" not in abandoned

    # Explicitly register a replacement device.
    advance()

    replacement = register_device(http, fresh)

    assert replacement["deviceId"] != abandoned["deviceId"]
    assert replacement["status"] == "SUSPENDED"
    assert replacement["circleTrustStatus"] == "NOT_APPROVED"
    assert replacement["verificationAccessGranted"] is False

    current = status(http, replacement)

    assert current["state"] == "CIRCLE_REQUIRED"
    assert current["verificationAccessGranted"] is False

    response = http.get(
        "/api/account/devices",
        headers=headers(replacement["accessToken"]),
    )

    assert response.status_code == 200
    assert len(response.json()["devices"]) == 2


def test_http_registration_recovery_with_saved_credential(
    client,
):
    http, advance = client

    email = "saved-recognition@example.test"

    original = create_account_session(http, email)

    registered = register_device(http, original)

    # The recognition credential was saved, but the
    # browser no longer has a usable session token.
    login = http.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": PASSWORD,
        },
    )

    assert login.status_code == 200

    fresh = login.json()

    response = http.post(
        "/api/account/devices/bind",
        headers=headers(fresh["accessToken"]),
        json={
            "deviceId": registered["deviceId"],
            "deviceRecognitionCredential": (
                registered["deviceRecognitionCredential"]
            ),
        },
    )

    assert response.status_code == 200

    recovered = response.json()

    assert recovered["device"]["deviceId"] == (
        registered["deviceId"]
    )

    assert recovered["verificationAccessGranted"] is False

    current = status(http, recovered)

    assert current["state"] == "CIRCLE_REQUIRED"

    devices = http.get(
        "/api/account/devices",
        headers=headers(recovered["accessToken"]),
    )

    assert devices.status_code == 200
    assert len(devices.json()["devices"]) == 1

    # The pre-binding session must remain invalid.
    old = http.get(
        "/api/account/devices",
        headers=headers(fresh["accessToken"]),
    )

    assert old.status_code == 401


def test_http_replacement_does_not_inherit_circle_trust(
    circle_env,
):
    http, advance, admin, result = circle_env

    login = http.post(
        "/api/auth/login",
        json={
            "email": "admin@example.test",
            "password": PASSWORD,
        },
    )

    assert login.status_code == 200

    fresh = login.json()

    advance()

    replacement = register_device(http, fresh)

    assert replacement["deviceId"] != admin["deviceId"]
    assert replacement["status"] == "SUSPENDED"
    assert replacement["verificationAccessGranted"] is False

    current = status(http, replacement)

    assert current["state"] == "DEVICE_APPROVAL_REQUIRED"
    assert current["verificationAccessGranted"] is False

    circle_id = result["circle"]["circleId"]

    refused = http.get(
        f"/api/circles/{circle_id}",
        headers=headers(replacement["accessToken"]),
    )

    assert refused.status_code == 403

    # The original trusted device remains unaffected.
    original = status(http, admin)

    assert original["state"] == "VERIFICATION_READY"
    assert original["verificationAccessGranted"] is True


# --------------------------------------------------
# Higher-precision account onboarding lifecycle
# --------------------------------------------------

def test_http_precise_approval_same_second(
    application_env,
    monkeypatch,
):
    from datetime import timedelta
    from app import clock
    from app import device_registry
    from app import circle_trust_service

    http, advance, admin, result, applicant, _, _ = (
        application_env
    )

    circle_id = result["circle"]["circleId"]
    device_id = applicant["deviceId"]

    assert decide_application(
        application_env
    ).status_code == 200

    advance()

    base = clock.now().replace(
        microsecond=0
    )

    current = [
        base + timedelta(microseconds=100000)
    ]

    monkeypatch.setattr(
        clock,
        "now",
        lambda: current[0],
    )

    pending = http.post(
        f"/api/circles/{circle_id}/devices/approval-request",
        headers=headers(applicant["accessToken"]),
    )

    assert pending.status_code == 200

    requested_at = pending.json()["updatedAt"]

    assert requested_at == (
        clock.format_internal_timestamp(current[0])
    )

    assert status(
        http,
        applicant,
    )["state"] == "DEVICE_APPROVAL_PENDING"

    current[0] = base + timedelta(
        microseconds=500000
    )

    approved = http.post(
        f"/api/circles/{circle_id}/devices/"
        f"{device_id}/approval-decision",
        headers=headers(admin["accessToken"]),
        json={
            "decision": "APPROVE",
            "expectedUpdatedAt": requested_at,
        },
    )

    assert approved.status_code == 200

    assert approved.json()["status"] == "TRUSTED"

    assert approved.json()["updatedAt"] == (
        clock.format_internal_timestamp(current[0])
    )

    assert clock.format_timestamp(
        clock.parse_internal_timestamp(requested_at)
    ) == clock.format_timestamp(current[0])

    assert status(
        http,
        applicant,
    )["state"] == "VERIFICATION_READY"

    assert device_registry.is_device_trusted_now(
        device_id
    )

    assert circle_trust_service.is_device_trusted_now(
        device_id=device_id,
        circle_id=circle_id,
    )

    assert not circle_trust_service.is_device_trusted_at(
        device_id=device_id,
        circle_id=circle_id,
        checked_at=current[0] - timedelta(microseconds=1),
    )

    assert circle_trust_service.is_device_trusted_at(
        device_id=device_id,
        circle_id=circle_id,
        checked_at=current[0],
    )


def test_http_precise_rejection_retry_same_second(
    application_env,
    monkeypatch,
):
    from datetime import timedelta
    from app import clock

    http, advance, admin, result, applicant, _, _ = (
        application_env
    )

    circle_id = result["circle"]["circleId"]
    device_id = applicant["deviceId"]

    assert decide_application(
        application_env
    ).status_code == 200

    advance()

    base = clock.now().replace(microsecond=0)

    current = [
        base + timedelta(microseconds=100000)
    ]

    monkeypatch.setattr(
        clock,
        "now",
        lambda: current[0],
    )

    request_endpoint = (
        f"/api/circles/{circle_id}/devices/approval-request"
    )

    decision_endpoint = (
        f"/api/circles/{circle_id}/devices/"
        f"{device_id}/approval-decision"
    )

    first = http.post(
        request_endpoint,
        headers=headers(applicant["accessToken"]),
    )

    assert first.status_code == 200

    first_version = first.json()["updatedAt"]

    current[0] = base + timedelta(
        microseconds=300000
    )

    rejected = http.post(
        decision_endpoint,
        headers=headers(admin["accessToken"]),
        json={
            "decision": "REJECT",
            "expectedUpdatedAt": first_version,
        },
    )

    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"

    assert status(
        http,
        applicant,
    )["state"] == "DEVICE_APPROVAL_REJECTED"

    current[0] = base + timedelta(
        microseconds=500000
    )

    retried = http.post(
        request_endpoint,
        headers=headers(applicant["accessToken"]),
    )

    assert retried.status_code == 200

    assert retried.json()["status"] == (
        "PENDING_APPROVAL"
    )

    new_version = retried.json()["updatedAt"]

    assert new_version != first_version

    current[0] = base + timedelta(
        microseconds=700000
    )

    # An old approval request must not authorize
    # the newly submitted request.

    stale = http.post(
        decision_endpoint,
        headers=headers(admin["accessToken"]),
        json={
            "decision": "APPROVE",
            "expectedUpdatedAt": first_version,
        },
    )

    assert stale.status_code == 409

    assert error_code(stale) == (
        "DEVICE_APPROVAL_CONFLICT"
    )

    assert status(
        http,
        applicant,
    )["state"] == "DEVICE_APPROVAL_PENDING"

    approved = http.post(
        decision_endpoint,
        headers=headers(admin["accessToken"]),
        json={
            "decision": "APPROVE",
            "expectedUpdatedAt": new_version,
        },
    )

    assert approved.status_code == 200
    assert approved.json()["status"] == "TRUSTED"

    assert status(
        http,
        applicant,
    )["state"] == "VERIFICATION_READY"

    assert clock.format_timestamp(
        clock.parse_internal_timestamp(first_version)
    ) == clock.format_timestamp(current[0])


def test_http_precise_creator_compromise_same_second(
    client,
    monkeypatch,
):
    from datetime import timedelta
    from app import clock
    from app import circle_trust_service

    http, _ = client

    base = clock.now().replace(microsecond=0)

    current = [
        base + timedelta(microseconds=100000)
    ]

    monkeypatch.setattr(
        clock,
        "now",
        lambda: current[0],
    )

    device = new_device(
        http,
        "precise-creator@example.test",
    )

    device_id = device["deviceId"]
    token = device["accessToken"]

    current[0] = base + timedelta(
        microseconds=300000
    )

    created = http.post(
        "/api/circles",
        headers=headers(token),
        json={
            "circleName": "Precise Creator Circle",
        },
    )

    assert created.status_code == 201

    circle_id = created.json()["circle"]["circleId"]

    assert circle_trust_service.is_device_trusted_now(
        device_id=device_id,
        circle_id=circle_id,
    )

    signed_observation = base + timedelta(
        microseconds=400000
    )

    current[0] = signed_observation

    assert circle_trust_service.is_device_trusted_at(
        device_id=device_id,
        circle_id=circle_id,
        checked_at=signed_observation,
    )

    current[0] = base + timedelta(
        microseconds=800000
    )

    reported = http.post(
        f"/api/account/devices/{device_id}/compromise",
        headers=headers(token),
    )

    assert reported.status_code == 200

    assert reported.json()["sessionInvalidated"] is True

    assert not circle_trust_service.is_device_trusted_now(
        device_id=device_id,
        circle_id=circle_id,
    )

    assert circle_trust_service.is_device_trusted_at(
        device_id=device_id,
        circle_id=circle_id,
        checked_at=signed_observation,
    )

    assert not circle_trust_service.is_device_trusted_at(
        device_id=device_id,
        circle_id=circle_id,
        checked_at=current[0],
    )

    refused = http.get(
        "/api/account/onboarding-status",
        headers=headers(token),
    )

    assert refused.status_code == 401

    assert error_code(refused) == "UNAUTHENTICATED"

    assert clock.format_timestamp(
        signed_observation
    ) == clock.format_timestamp(current[0])

@pytest.fixture
def policy_circle_env(circle_env, tmp_path):
    """Prepare a legitimate policy in the isolated test database only."""

    from contextlib import closing
    from pathlib import Path

    from policy.repositories.policy_repository import (
        init_policy_tables,
        get_current_policy,
        save_policy_snapshot,
    )

    from policy.services.policy_config_service import default_policy

    http, advance, admin, result = circle_env

    circle_id = result["circle"]["circleId"]

    expected_db = (
        tmp_path / "circle-api-test.db"
    ).resolve()

    assert Path(database.DATABASE_PATH).resolve() == expected_db

    with closing(database.get_connection()) as conn:
        actual_db = Path(
            conn.execute("PRAGMA database_list").fetchone()[2]
        ).resolve()

        assert actual_db == expected_db

        conn.execute("BEGIN")

        try:
            init_policy_tables(conn)

            existing = get_current_policy(
                conn,
                circle_id,
            )

            if existing is None:
                save_policy_snapshot(
                    conn,
                    default_policy(circle_id),
                    clock.now(),
                    changed_by="system",
                )

            conn.commit()

        except Exception:
            conn.rollback()
            raise

        assert get_current_policy(
            conn,
            circle_id,
        ) is not None

    return http, advance, admin, result


def test_current_circle_policy_readonly(policy_circle_env):
    http, advance, admin, result = policy_circle_env

    circle_id = result["circle"]["circleId"]

    from contextlib import closing
    from policy.repositories.policy_repository import get_current_policy

    with closing(database.get_connection()) as conn:
        original = get_current_policy(conn, circle_id)

        assert original is not None

        before = [
            tuple(row)
            for row in conn.execute(
                "SELECT * FROM policy_snapshots ORDER BY circle_id, policy_version"
            ).fetchall()
        ]

        audit_before = [
            tuple(row)
            for row in conn.execute(
                "SELECT * FROM policy_audit ORDER BY audit_id"
            ).fetchall()
        ]

    for _ in range(2):
        response = http.get(
            f"/api/circles/{circle_id}/policy",
            headers=headers(admin["accessToken"]),
        )

        assert response.status_code == 200, response.text
        assert response.headers["Cache-Control"] == "no-store"

        body = response.json()

        assert body == {
            "circleId": circle_id,
            "circleName": result["circle"]["circleName"],
            "policyVersion": original.policy_version,
            "membership": {
                "eligibleStatus": original.eligible_status,
            },
            "corroboration": {
                "requiredCount": original.required_count,
                "distinctMembersOnly": original.distinct_members_only,
                "requesterAllowed": original.requester_allowed,
                "expectedSenderAllowed": original.expected_sender_allowed,
                "requiredRole": original.required_role,
                "requiredPermission": original.required_permission,
                "conflictRule": original.conflict_rule,
            },
            "timing": {
                "corroborationUnlockMinutes": original.unlock_minutes,
                "requestExpiryMinutes": original.expiry_minutes,
                "earlyCorroborationAllowed": original.early_corroboration_allowed,
                "sharedClockRequired": original.shared_clock_required,
            },
            "proof": {
                "midnightRequired": original.midnight_required,
                "failClosed": original.fail_closed,
                "verificationMode": original.verification_mode,
            },
        }

    with closing(database.get_connection()) as conn:
        after = [
            tuple(row)
            for row in conn.execute(
                "SELECT * FROM policy_snapshots ORDER BY circle_id, policy_version"
            ).fetchall()
        ]

        audit_after = [
            tuple(row)
            for row in conn.execute(
                "SELECT * FROM policy_audit ORDER BY audit_id"
            ).fetchall()
        ]

        assert after == before
        assert audit_after == audit_before


def test_current_circle_policy_requires_authentication(policy_circle_env):
    http, advance, admin, result = policy_circle_env

    circle_id = result["circle"]["circleId"]

    response = http.get(
        f"/api/circles/{circle_id}/policy"
    )

    assert response.status_code == 401


def test_current_circle_policy_rejects_invalid_token(policy_circle_env):
    http, advance, admin, result = policy_circle_env

    circle_id = result["circle"]["circleId"]

    response = http.get(
        f"/api/circles/{circle_id}/policy",
        headers=headers("invalid-test-token"),
    )

    assert response.status_code == 401


def test_current_circle_policy_rejects_outsider(policy_circle_env):
    http, advance, admin, result = policy_circle_env

    circle_id = result["circle"]["circleId"]

    outsider = new_device(
        http,
        "policy-outsider@example.test",
    )

    response = http.get(
        f"/api/circles/{circle_id}/policy",
        headers=headers(outsider["accessToken"]),
    )

    assert response.status_code in (403, 404)


def test_current_circle_policy_missing_snapshot_fails_closed(
    policy_circle_env,
    monkeypatch,
):
    http, advance, admin, result = policy_circle_env

    circle_id = result["circle"]["circleId"]

    from policy.repositories import policy_repository

    monkeypatch.setattr(
        policy_repository,
        "get_current_policy",
        lambda connection, circle_id: None,
    )

    response = http.get(
        f"/api/circles/{circle_id}/policy",
        headers=headers(admin["accessToken"]),
    )

    assert response.status_code == 503
    assert error_code(response) == "POLICY_UNAVAILABLE"


def test_current_circle_policy_invalid_snapshot_fails_closed(
    policy_circle_env,
    monkeypatch,
):
    http, advance, admin, result = policy_circle_env

    circle_id = result["circle"]["circleId"]

    from policy.repositories import policy_repository

    def invalid_policy(connection, circle_id):
        raise ValueError("Synthetic invalid snapshot")

    monkeypatch.setattr(
        policy_repository,
        "get_current_policy",
        invalid_policy,
    )

    response = http.get(
        f"/api/circles/{circle_id}/policy",
        headers=headers(admin["accessToken"]),
    )

    assert response.status_code == 503
    assert error_code(response) == "POLICY_UNAVAILABLE"
    assert "Synthetic invalid snapshot" not in response.text


def test_current_circle_policy_uses_readonly_transaction(
    policy_circle_env,
    monkeypatch,
):
    http, advance, admin, result = policy_circle_env

    circle_id = result["circle"]["circleId"]

    from policy.repositories import policy_repository

    original = policy_repository.get_current_policy
    observed = []

    def checked_policy(connection, circle_id):
        observed.append(
            (
                connection.in_transaction,
                connection.execute(
                    "PRAGMA query_only"
                ).fetchone()[0],
            )
        )

        return original(connection, circle_id)

    monkeypatch.setattr(
        policy_repository,
        "get_current_policy",
        checked_policy,
    )

    response = http.get(
        f"/api/circles/{circle_id}/policy",
        headers=headers(admin["accessToken"]),
    )

    assert response.status_code == 200, response.text
    assert observed == [(True, 1)]


def test_current_circle_policy_missing_schema_fails_closed(
    circle_env,
):
    from contextlib import closing

    http, advance, admin, result = circle_env

    circle_id = result["circle"]["circleId"]

    with closing(database.get_connection()) as conn:
        before = [
            tuple(row)
            for row in conn.execute(
                "SELECT name, sql FROM sqlite_master ORDER BY name"
            ).fetchall()
        ]

        assert not any(
            row[0] == "policy_snapshots"
            for row in before
        )

    response = http.get(
        f"/api/circles/{circle_id}/policy",
        headers=headers(admin["accessToken"]),
    )

    assert response.status_code == 503
    assert error_code(response) == "POLICY_UNAVAILABLE"
    assert "no such table" not in response.text

    with closing(database.get_connection()) as conn:
        after = [
            tuple(row)
            for row in conn.execute(
                "SELECT name, sql FROM sqlite_master ORDER BY name"
            ).fetchall()
        ]

        assert after == before


def test_current_circle_policy_database_error_fails_closed(
    policy_circle_env,
    monkeypatch,
):
    import sqlite3

    from policy.repositories import policy_repository

    http, advance, admin, result = policy_circle_env

    circle_id = result["circle"]["circleId"]

    def unavailable_database(connection, circle_id):
        raise sqlite3.OperationalError(
            "Synthetic private database failure"
        )

    monkeypatch.setattr(
        policy_repository,
        "get_current_policy",
        unavailable_database,
    )

    response = http.get(
        f"/api/circles/{circle_id}/policy",
        headers=headers(admin["accessToken"]),
    )

    assert response.status_code == 503
    assert error_code(response) == "POLICY_UNAVAILABLE"
    assert "Synthetic private database failure" not in response.text
