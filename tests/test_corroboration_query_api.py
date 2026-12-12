"""Corroboration retrieval HTTP boundary tests."""

from unittest.mock import Mock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app import corroboration_query_api as api
from policy.services.proof_generation import ProofGenerationError


PATHS = [
    "/api/corroboration/opportunities",
    "/api/corroboration/requests/request-1/review",
]


@pytest.fixture
def environment(monkeypatch):
    class Principal:
        simulated = False

    monkeypatch.setattr(
        api,
        "AccountAuthenticatedIdentity",
        Principal,
    )

    principal = Principal()

    authenticate = Mock(return_value=principal)
    service = Mock()

    record = {
        "requestId": "request-1",
        "requesterId": "requester",
        "expectedSenderId": "sender",
        "requestType": "PAYMENT",
        "amountMinor": 1000,
        "currency": "LKR",
        "createdAt": "2026-12-09T10:00:00Z",
        "expiresAt": "2026-12-09T10:10:00Z",
        "policyVersion": 1,
        "eligible": True,
    }

    service.list_opportunities.return_value = [record]
    service.retrieve_review.return_value = record

    application = FastAPI()

    application.include_router(
        api.create_corroboration_query_router(
            authenticate=authenticate,
            service=service,
        )
    )

    with TestClient(application) as client:
        yield (
            client,
            authenticate,
            service,
            principal,
            record,
        )


def test_authorized_opportunities(environment):
    client, _, service, principal, record = environment

    result = client.get(PATHS[0])

    assert result.status_code == 200
    assert result.json() == {"opportunities": [record]}
    assert result.headers["Cache-Control"] == "no-store"

    service.list_opportunities.assert_called_once_with(
        principal
    )


def test_authorized_review(environment):
    client, _, service, principal, record = environment

    result = client.get(PATHS[1])

    assert result.status_code == 200
    assert result.json() == record
    assert result.headers["Cache-Control"] == "no-store"

    service.retrieve_review.assert_called_once_with(
        principal,
        "request-1",
    )


def test_empty_opportunities(environment):
    client, _, service, _, _ = environment

    service.list_opportunities.return_value = []

    result = client.get(PATHS[0])

    assert result.status_code == 200
    assert result.json() == {"opportunities": []}


@pytest.mark.parametrize("path", PATHS)
def test_missing_authentication(environment, path):
    client, authenticate, service, _, _ = environment

    authenticate.side_effect = HTTPException(
        401,
        detail="private authentication detail",
    )

    result = client.get(path)

    assert result.status_code == 401
    assert result.json() == {
        "detail": {"code": "UNAUTHENTICATED"}
    }

    assert result.headers["WWW-Authenticate"] == "Bearer"
    assert result.headers["Cache-Control"] == "no-store"

    service.list_opportunities.assert_not_called()
    service.retrieve_review.assert_not_called()


@pytest.mark.parametrize("path", PATHS)
def test_simulated_identity_refused(environment, path):
    client, _, service, principal, _ = environment

    principal.simulated = True

    result = client.get(path)

    assert result.status_code == 401

    service.list_opportunities.assert_not_called()
    service.retrieve_review.assert_not_called()


@pytest.mark.parametrize("path", PATHS)
def test_revoked_session(environment, path):
    client, _, service, _, _ = environment

    error = ProofGenerationError("UNAUTHENTICATED")

    service.list_opportunities.side_effect = error
    service.retrieve_review.side_effect = error

    result = client.get(path)

    assert result.status_code == 401
    assert result.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize(
    "code",
    [
        "ACCESS_DENIED",
        "CORROBORATION_INELIGIBLE",
        "REQUEST_EXPIRED",
        "REQUEST_CANCELLED",
        "DECISION_ALREADY_ACCEPTED",
    ],
)
def test_generic_refusal(environment, path, code):
    client, _, service, _, _ = environment

    error = ProofGenerationError(code)

    service.list_opportunities.side_effect = error
    service.retrieve_review.side_effect = error

    result = client.get(path)

    assert result.status_code == 403
    assert result.json() == {
        "detail": {"code": "CORROBORATION_INELIGIBLE"}
    }

    assert result.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("private database error"),
        ProofGenerationError("DEPENDENCY_UNAVAILABLE"),
    ],
)
def test_dependency_failure_redacted(
    environment,
    path,
    error,
):
    client, _, service, _, _ = environment

    service.list_opportunities.side_effect = error
    service.retrieve_review.side_effect = error

    result = client.get(path)

    assert result.status_code == 503
    assert result.json() == {
        "detail": {"code": "DEPENDENCY_UNAVAILABLE"}
    }

    assert result.headers["Cache-Control"] == "no-store"
    assert "private" not in result.text


@pytest.mark.parametrize("path", PATHS)
def test_client_cannot_override_identity(
    environment,
    path,
):
    client, _, service, principal, _ = environment

    result = client.get(
        path,
        params={
            "userId": "other-user",
            "deviceId": "other-device",
            "circleId": "other-circle",
        },
    )

    assert result.status_code == 200

    if path == PATHS[0]:
        service.list_opportunities.assert_called_once_with(
            principal
        )
    else:
        service.retrieve_review.assert_called_once_with(
            principal,
            "request-1",
        )


COMPLETED_PATH = "/api/corroboration/completed"


def test_completed_history_http_success(environment):
    client, _, service, principal, _ = environment

    record = {
        "requestId": "request-1",
        "response": "SUPPORTS_REQUEST",
        "proofStatus": "VERIFIED",
    }

    service.list_completed.return_value = [record]

    result = client.get(COMPLETED_PATH)

    assert result.status_code == 200
    assert result.json() == {"completed": [record]}
    assert result.headers["Cache-Control"] == "no-store"
    service.list_completed.assert_called_once_with(principal)


def test_completed_history_http_empty(environment):
    client, _, service, _, _ = environment
    service.list_completed.return_value = []

    result = client.get(COMPLETED_PATH)

    assert result.status_code == 200
    assert result.json() == {"completed": []}


def test_completed_history_http_unauthenticated(environment):
    client, authenticate, service, _, _ = environment

    authenticate.side_effect = HTTPException(
        401,
        detail="private authentication detail",
    )

    result = client.get(COMPLETED_PATH)

    assert result.status_code == 401
    assert result.json() == {
        "detail": {"code": "UNAUTHENTICATED"}
    }
    assert result.headers["Cache-Control"] == "no-store"
    service.list_completed.assert_not_called()


def test_completed_history_http_simulated_refused(environment):
    client, _, service, principal, _ = environment
    principal.simulated = True

    result = client.get(COMPLETED_PATH)

    assert result.status_code == 401
    service.list_completed.assert_not_called()


def test_completed_history_http_access_refused(environment):
    client, _, service, _, _ = environment

    service.list_completed.side_effect = ProofGenerationError(
        "ACCESS_DENIED"
    )

    result = client.get(COMPLETED_PATH)

    assert result.status_code == 403
    assert result.json() == {
        "detail": {"code": "CORROBORATION_INELIGIBLE"}
    }


def test_completed_history_http_dependency_redacted(environment):
    client, _, service, _, _ = environment

    service.list_completed.side_effect = RuntimeError(
        "private database information"
    )

    result = client.get(COMPLETED_PATH)

    assert result.status_code == 503
    assert result.json() == {
        "detail": {"code": "DEPENDENCY_UNAVAILABLE"}
    }
    assert "private database" not in result.text


def test_completed_history_http_identity_override(environment):
    client, _, service, principal, _ = environment
    service.list_completed.return_value = []

    result = client.get(
        COMPLETED_PATH,
        params={
            "userId": "another-user",
            "memberId": "another-member",
            "circleId": "another-circle",
            "deviceId": "another-device",
        },
    )

    assert result.status_code == 200
    service.list_completed.assert_called_once_with(principal)


def test_completed_history_http_read_only_method(environment):
    client, _, service, _, _ = environment

    result = client.post(COMPLETED_PATH, json={})

    assert result.status_code == 405
    service.list_completed.assert_not_called()
