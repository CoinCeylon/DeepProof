"""Account-backed transactional finalisation security."""

from contextlib import closing
from datetime import timedelta

import pytest

from fastapi.testclient import TestClient

from app import database
from app import account_authentication
from app import account_service as accounts

from api.dependencies import AuthenticatedIdentity

from decisions import finalisation_workflow
from decisions.finalisation_store import get_finalisation_record

from request_management.app.repositories.request_repository import get_request
from request_management.app.repositories.challenge_repository import (
    get_challenge_for_request,
)

from tests.test_consolidated_request_creation_http import (
    creation_http_runtime,
    authoritative_request_runtime,
    authoritative_policy_runtime,
    authoritative_http_runtime,
)


@pytest.fixture
def finalisation_runtime(creation_http_runtime, monkeypatch):
    runtime, application, body, headers = creation_http_runtime

    calls = []

    def record_trigger(**kwargs):
        calls.append(kwargs["request_id"])

    monkeypatch.setattr(
        finalisation_workflow,
        "trigger_receipt_after_commit",
        record_trigger,
    )

    request_id = runtime.request["requestId"]

    return runtime, application, headers, request_id, calls


def snapshot(request_id):
    with closing(database.get_connection()) as conn:
        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        return (
            get_request(request_id, connection=conn),
            get_challenge_for_request(
                request_id,
                connection=conn,
            ),
            get_finalisation_record(
                request_id,
                connection=conn,
            ),
        )


@pytest.mark.parametrize(
    "scenario",
    ["missing", "invalid", "revoked"],
)
def test_invalid_session_cannot_finalise(
    finalisation_runtime,
    scenario,
):
    runtime, application, headers, request_id, calls = (
        finalisation_runtime
    )

    headers = dict(headers)
    before = snapshot(request_id)

    if scenario == "missing":
        headers.clear()
    elif scenario == "invalid":
        headers["Authorization"] = "Bearer invalid-test-session"
    else:
        accounts.logout_account(
            runtime.requester["accessToken"]
        )

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert response.status_code == 401, response.text
    assert snapshot(request_id) == before
    assert calls == []


def test_account_endpoint_rejects_untyped_identity(
    finalisation_runtime,
    monkeypatch,
):
    runtime, application, headers, request_id, calls = (
        finalisation_runtime
    )

    identity = runtime.identities["requester"]
    before = snapshot(request_id)

    monkeypatch.setattr(
        account_authentication.AccountAuthenticationService,
        "authenticate",
        lambda self, request: AuthenticatedIdentity(
            user_id=identity.user_id,
            device_id=identity.device_id,
        ),
    )

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert response.status_code == 401, response.text
    assert snapshot(request_id) == before
    assert calls == []


def test_valid_account_result_revalidates_session(
    finalisation_runtime,
    monkeypatch,
):
    runtime, application, headers, request_id, calls = (
        finalisation_runtime
    )

    original = (
        account_authentication.revalidate_authenticated_identity
    )

    validations = []

    def observe(**kwargs):
        conn = kwargs["connection"]
        assert conn.in_transaction

        result = original(**kwargs)
        validations.append(conn)

        return result

    monkeypatch.setattr(
        account_authentication,
        "revalidate_authenticated_identity",
        observe,
    )

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert response.status_code == 200, response.text
    assert len(validations) == 3
    assert all(
        conn is validations[0]
        for conn in validations
    )


def test_revocation_after_http_authentication(
    finalisation_runtime,
    monkeypatch,
):
    runtime, application, headers, request_id, calls = (
        finalisation_runtime
    )

    original = (
        account_authentication.AccountAuthenticationService.authenticate
    )

    before = snapshot(request_id)

    def authenticate_then_revoke(self, request):
        identity = original(self, request)

        accounts.logout_account(
            runtime.requester["accessToken"]
        )

        return identity

    monkeypatch.setattr(
        account_authentication.AccountAuthenticationService,
        "authenticate",
        authenticate_then_revoke,
    )

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert response.status_code == 401, response.text
    assert snapshot(request_id) == before
    assert calls == []


def test_final_revalidation_failure_rolls_back(
    finalisation_runtime,
    monkeypatch,
):
    runtime, application, headers, request_id, calls = (
        finalisation_runtime
    )

    before = snapshot(request_id)

    original = (
        account_authentication.revalidate_authenticated_identity
    )

    validations = []

    def fail_before_commit(**kwargs):
        conn = kwargs["connection"]
        assert conn.in_transaction

        current = original(**kwargs)
        validations.append(conn)

        if len(validations) == 3:
            raise accounts.AccountError(
                "UNAUTHENTICATED",
                "Controlled session validation failure.",
                401,
            )

        return current

    monkeypatch.setattr(
        account_authentication,
        "revalidate_authenticated_identity",
        fail_before_commit,
    )

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert response.status_code == 401, response.text
    assert len(validations) == 3
    assert snapshot(request_id) == before
    assert calls == []



def advance_past_challenge_expiry(runtime, request_id):
    from app import clock
    from datetime import datetime

    request, challenge, finalisation = snapshot(request_id)

    assert request["status"] == "delivered"
    assert challenge["state"] == "issued"
    assert finalisation is None

    expiry = datetime.fromisoformat(
        challenge["expiresAt"].replace("Z", "+00:00")
    )

    seconds = max(
        1,
        int((expiry - clock.now()).total_seconds()) + 2,
    )

    runtime.advance(seconds)

    assert clock.now() > expiry


def test_actual_session_expiry(
    finalisation_runtime,
    monkeypatch,
):
    runtime, application, headers, request_id, calls = (
        finalisation_runtime
    )

    before = snapshot(request_id)

    expired_time = accounts._now() + timedelta(
        seconds=accounts.SESSION_TTL_SECONDS + 1
    )

    monkeypatch.setattr(
        accounts,
        "_now",
        lambda: expired_time,
    )

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert response.status_code == 401
    assert snapshot(request_id) == before
    assert calls == []


def test_session_expires_after_http_authentication(
    finalisation_runtime,
    monkeypatch,
):
    runtime, application, headers, request_id, calls = (
        finalisation_runtime
    )

    before = snapshot(request_id)

    original = (
        account_authentication.AccountAuthenticationService
        .authenticate
    )

    def authenticate_then_expire(self, request):
        identity = original(self, request)

        expired_time = accounts._now() + timedelta(
            seconds=accounts.SESSION_TTL_SECONDS + 1
        )

        monkeypatch.setattr(
            accounts,
            "_now",
            lambda: expired_time,
        )

        return identity

    monkeypatch.setattr(
        account_authentication.AccountAuthenticationService,
        "authenticate",
        authenticate_then_expire,
    )

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert response.status_code == 401
    assert snapshot(request_id) == before
    assert calls == []


def test_mismatched_circle_binding_cannot_finalise(
    finalisation_runtime,
    monkeypatch,
):
    from dataclasses import replace
    from uuid import uuid4

    runtime, application, headers, request_id, calls = (
        finalisation_runtime
    )

    before = snapshot(request_id)

    original = (
        account_authentication.AccountAuthenticationService
        .authenticate
    )

    def mismatched_circle(self, request):
        identity = original(self, request)

        return replace(
            identity,
            circle_id=str(uuid4()),
        )

    monkeypatch.setattr(
        account_authentication.AccountAuthenticationService,
        "authenticate",
        mismatched_circle,
    )

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert response.status_code == 403
    assert snapshot(request_id) == before
    assert calls == []


def test_actual_finalisation_and_lifecycle_rollback(
    finalisation_runtime,
    monkeypatch,
):
    runtime, application, headers, request_id, calls = (
        finalisation_runtime
    )

    advance_past_challenge_expiry(runtime, request_id)

    before = snapshot(request_id)

    assert before[0]["status"] == "delivered"
    assert before[1]["state"] == "issued"
    assert before[2] is None

    original = (
        account_authentication.revalidate_authenticated_identity
    )

    observations = []

    def fail_after_actual_writes(**kwargs):
        conn = kwargs["connection"]

        assert conn.in_transaction

        current = original(**kwargs)

        observations.append(conn)

        if len(observations) == 3:

            written_request = get_request(
                request_id,
                connection=conn,
            )

            written_challenge = get_challenge_for_request(
                request_id,
                connection=conn,
            )

            written_finalisation = get_finalisation_record(
                request_id,
                connection=conn,
            )

            assert written_request["status"] == "expired"
            assert written_challenge["state"] == "expired"

            assert written_finalisation is not None
            assert written_finalisation["isFinal"] is True

            assert written_finalisation["outcome"] == (
                "UNVERIFIED"
            )

            assert written_finalisation["reasonCode"] == (
                "NO_CORROBORATION"
            )

            assert calls == []

            raise accounts.AccountError(
                "UNAUTHENTICATED",
                "Controlled failure after actual writes.",
                401,
            )

        return current

    monkeypatch.setattr(
        account_authentication,
        "revalidate_authenticated_identity",
        fail_after_actual_writes,
    )

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert response.status_code == 401
    assert len(observations) == 3

    assert all(
        conn is observations[0]
        for conn in observations
    )

    assert snapshot(request_id) == before
    assert calls == []

    print("PASS: Actual finalisation insert rolled back")
    print("PASS: Request expiry rolled back")
    print("PASS: Challenge expiry rolled back")
    print("PASS: Receipt trigger prevented")


def test_successful_finalisation_commits_before_receipt(
    finalisation_runtime,
    monkeypatch,
):
    runtime, application, headers, request_id, calls = (
        finalisation_runtime
    )

    advance_past_challenge_expiry(runtime, request_id)

    def observe_committed_state(**kwargs):
        assert kwargs["request_id"] == request_id

        request, challenge, finalisation = snapshot(
            request_id
        )

        assert request["status"] == "expired"
        assert challenge["state"] == "expired"

        assert finalisation is not None
        assert finalisation["isFinal"] is True
        assert finalisation["outcome"] == "UNVERIFIED"

        calls.append(request_id)

    monkeypatch.setattr(
        finalisation_workflow,
        "trigger_receipt_after_commit",
        observe_committed_state,
    )

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert response.status_code == 200

    result = response.json()

    assert result["isFinal"] is True
    assert result["outcome"] == "UNVERIFIED"

    assert calls == [request_id]

    persisted = snapshot(request_id)

    assert persisted[2]["reasonCode"] == "NO_CORROBORATION"

    print("PASS: Receipt trigger observes committed state")


def test_existing_finalisation_remains_immutable(
    finalisation_runtime,
):
    runtime, application, headers, request_id, calls = (
        finalisation_runtime
    )

    advance_past_challenge_expiry(runtime, request_id)

    with TestClient(application) as client:

        first = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

        assert first.status_code == 200
        assert first.json()["isFinal"] is True

        before = snapshot(request_id)

        assert before[2] is not None

        runtime.advance()

        second = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

        assert second.status_code == 200
        assert second.json() == first.json()

        assert snapshot(request_id) == before

        assert calls == [request_id, request_id]

        accounts.logout_account(
            runtime.requester["accessToken"]
        )

        denied = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

        assert denied.status_code == 401

    assert snapshot(request_id) == before
    assert calls == [request_id, request_id]

    print("PASS: Existing finalisation remains immutable")
    print("PASS: Revoked session cannot retrieve finalisation")
