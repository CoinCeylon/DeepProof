"""Authenticated corroboration eligibility and readiness HTTP contracts."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from policy.api.midnight_router import create_midnight_router
from policy.services.proof_generation import ProofGenerationError


@pytest.fixture
def environment():
    service = Mock()
    service.check_policy_eligibility.return_value = True
    service.check_readiness.return_value = True

    principal = SimpleNamespace(
        user_id="authenticated-user",
        device_id="authenticated-device",
    )

    authenticate = Mock(return_value=principal)
    validate_session = Mock()

    application = FastAPI()

    application.include_router(
        create_midnight_router(
            runtime=SimpleNamespace(
                proof_generation=service,
            ),
            authenticate=authenticate,
            memberships=Mock(),
            devices=Mock(),
            get_connection=Mock(),
            now=Mock(),
            validate_session=validate_session,
        )
    )

    return (
        TestClient(application),
        service,
        authenticate,
        validate_session,
        principal,
    )


def endpoint(operation):
    return (
        "/api/midnight/requests/request-1/"
        + operation
    )


@pytest.mark.parametrize(
    "operation,method,key",
    [
        (
            "eligibility",
            "check_policy_eligibility",
            "eligible",
        ),
        (
            "readiness",
            "check_readiness",
            "ready",
        ),
    ],
)
@pytest.mark.parametrize(
    "decision",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_authorized_result(
    environment, operation, method, key, decision
):
    client, service, auth, validator, principal = environment

    connection = object()

    def evaluate(**kwargs):
        assert kwargs["authenticated_user_id"] == principal.user_id
        assert kwargs["authenticated_device_id"] == principal.device_id
        assert kwargs["request_id"] == "request-1"
        assert kwargs["response"] == decision

        kwargs["session_validator"](
            connection=connection,
            circle_id="circle-1",
        )

        return True

    getattr(service, method).side_effect = evaluate

    response = client.post(
        endpoint(operation),
        json={"response": decision},
    )

    assert response.status_code == 200
    assert response.json() == {key: True}
    assert response.headers["cache-control"] == "no-store"

    auth.assert_called_once()

    validator.assert_called_once_with(
        principal=principal,
        circle_id="circle-1",
        connection=connection,
    )

    service.generate.assert_not_called()
    service.get_authorized_policy_context.assert_not_called()


@pytest.mark.parametrize(
    "operation",
    ["eligibility", "readiness"],
)
def test_unauthenticated(environment, operation):
    client, service, auth, _, _ = environment

    auth.side_effect = HTTPException(
        status_code=401,
        detail={"code": "UNAUTHENTICATED"},
    )

    response = client.post(
        endpoint(operation),
        json={"response": "SUPPORTS_REQUEST"},
    )

    assert response.status_code == 401
    assert response.headers["cache-control"] == "no-store"
    assert service.mock_calls == []


@pytest.mark.parametrize(
    "operation",
    ["eligibility", "readiness"],
)
@pytest.mark.parametrize(
    "field",
    [
        "userId",
        "deviceId",
        "circleId",
        "credential",
        "witness",
        "proof",
    ],
)
def test_client_identity_and_secret_fields_refused(
    environment, operation, field
):
    client, service, _, _, _ = environment

    response = client.post(
        endpoint(operation),
        json={
            "response": "SUPPORTS_REQUEST",
            field: "private-test-value",
        },
    )

    assert response.status_code == 422
    assert "private-test-value" not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert service.mock_calls == []


@pytest.mark.parametrize(
    "operation,method",
    [
        ("eligibility", "check_policy_eligibility"),
        ("readiness", "check_readiness"),
    ],
)
@pytest.mark.parametrize(
    "code",
    [
        "ACCESS_DENIED",
        "MEMBERSHIP_INELIGIBLE",
        "DEVICE_INELIGIBLE",
        "CORROBORATION_INELIGIBLE",
        "REQUEST_UNAVAILABLE",
        "REQUEST_EXPIRED",
        "REQUEST_CANCELLED",
        "DECISION_ALREADY_ACCEPTED",
        "DEVICE_UNTRUSTED",
    ],
)
def test_refusal_does_not_disclose_request_state(
    environment, operation, method, code
):
    client, service, _, _, _ = environment

    getattr(service, method).side_effect = (
        ProofGenerationError(code)
    )

    response = client.post(
        endpoint(operation),
        json={"response": "SUPPORTS_REQUEST"},
    )

    assert response.status_code == 403

    assert response.json() == {
        "detail": {
            "code": "CORROBORATION_INELIGIBLE",
        }
    }

    assert response.headers["cache-control"] == "no-store"

    service.generate.assert_not_called()


@pytest.mark.parametrize(
    "operation,method",
    [
        ("eligibility", "check_policy_eligibility"),
        ("readiness", "check_readiness"),
    ],
)
@pytest.mark.parametrize(
    "result",
    [False, None, 1, "true", {"secret": "hidden"}],
)
def test_non_boolean_success_refused(
    environment, operation, method, result
):
    client, service, _, _, _ = environment

    getattr(service, method).return_value = result

    response = client.post(
        endpoint(operation),
        json={"response": "SUPPORTS_REQUEST"},
    )

    assert response.status_code == 503

    assert response.json() == {
        "detail": {
            "code": "DEPENDENCY_UNAVAILABLE",
        }
    }


@pytest.mark.parametrize(
    "operation,method",
    [
        ("eligibility", "check_policy_eligibility"),
        ("readiness", "check_readiness"),
    ],
)
def test_internal_exception_redacted(
    environment, operation, method
):
    client, service, _, _, _ = environment

    getattr(service, method).side_effect = RuntimeError(
        "private-internal-exception"
    )

    response = client.post(
        endpoint(operation),
        json={"response": "SUPPORTS_REQUEST"},
    )

    assert response.status_code == 503
    assert "private-internal-exception" not in response.text


@pytest.mark.parametrize(
    "credential_error",
    ["CREDENTIAL_UNAVAILABLE", "CREDENTIAL_MISSING"],
)
def test_credential_unavailable_is_separate(
    environment, credential_error
):
    client, service, _, _, _ = environment

    service.check_readiness.side_effect = (
        ProofGenerationError(credential_error)
    )

    eligible = client.post(
        endpoint("eligibility"),
        json={"response": "SUPPORTS_REQUEST"},
    )

    ready = client.post(
        endpoint("readiness"),
        json={"response": "SUPPORTS_REQUEST"},
    )

    assert eligible.status_code == 200
    assert eligible.json() == {"eligible": True}

    assert ready.status_code == 409
    assert ready.json() == {
        "detail": {
            "code": "CREDENTIAL_UNAVAILABLE",
        }
    }

    service.generate.assert_not_called()


def test_missing_session_validator_fails_closed():
    service = Mock()

    application = FastAPI()

    application.include_router(
        create_midnight_router(
            runtime=SimpleNamespace(
                proof_generation=service,
            ),
            authenticate=lambda request: SimpleNamespace(
                user_id="user",
                device_id="device",
            ),
            memberships=Mock(),
            devices=Mock(),
            get_connection=Mock(),
            now=Mock(),
            validate_session=None,
        )
    )

    client = TestClient(application)

    for operation in ("eligibility", "readiness"):
        response = client.post(
            endpoint(operation),
            json={"response": "SUPPORTS_REQUEST"},
        )

        assert response.status_code == 503

    assert service.mock_calls == []


@pytest.mark.parametrize(
    "operation,method",
    [
        ("eligibility", "check_policy_eligibility"),
        ("readiness", "check_readiness"),
    ],
)
def test_session_revocation(environment, operation, method):
    client, service, _, _, _ = environment

    getattr(service, method).side_effect = (
        ProofGenerationError("UNAUTHENTICATED")
    )

    response = client.post(
        endpoint(operation),
        json={"response": "SUPPORTS_REQUEST"},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.headers["cache-control"] == "no-store"

@pytest.mark.parametrize(
    "credential_error",
    ["CREDENTIAL_UNAVAILABLE", "CREDENTIAL_MISSING"],
)
def test_policy_eligibility_does_not_expose_credential_error(
    environment, credential_error
):
    client, service, _, _, _ = environment

    service.check_policy_eligibility.side_effect = (
        ProofGenerationError(credential_error)
    )

    response = client.post(
        endpoint("eligibility"),
        json={"response": "SUPPORTS_REQUEST"},
    )

    assert response.status_code == 503
    assert response.json() == {
        "detail": {
            "code": "DEPENDENCY_UNAVAILABLE",
        }
    }
    assert response.headers["cache-control"] == "no-store"

    service.generate.assert_not_called()
    service.check_readiness.assert_not_called()