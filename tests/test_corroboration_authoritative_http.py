import json

from contextlib import contextmanager
from dataclasses import asdict
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app import corroboration_authoritative_http as http

from app.corroboration_idempotency import (
    SubmissionIdentity,
    IdempotencyConflict,
    IdempotencyUnavailable,
)

from test_corroboration_http_contract import make_case


@pytest.fixture
def http_case(monkeypatch):
    result, arguments = make_case("SUPPORTS_REQUEST")

    identity = SimpleNamespace(
        user_id="dilini",
        device_id="device_dilini_01",
        member_id="member_dilini",
        circle_id="circle_test",
    )

    calls = []

    def validator(**kwargs):
        return True

    def build(**kwargs):
        assert kwargs["identity"] is identity
        assert kwargs["request_id"] == arguments["request_id"]
        calls.append("build")
        return validator

    @contextmanager
    def transaction():
        calls.append("transaction")
        yield object()

    def require(**kwargs):
        assert kwargs["validate_session"] is validator
        assert kwargs["authenticated_user_id"] == "dilini"
        assert kwargs["authenticated_device_id"] == identity.device_id
        calls.append("session")
        return True

    def execute(**kwargs):
        assert kwargs["validate_session"] is validator
        assert kwargs["return_submission_identity"] is True

        calls.append("execute")

        return result, SubmissionIdentity(
            submission_id=arguments["submission_id"],
            received_at=arguments["received_at"],
        )

    monkeypatch.setattr(
        http, "build_account_session_validator", build
    )

    monkeypatch.setattr(
        http.database, "transaction", transaction
    )

    monkeypatch.setattr(
        http, "require_transactional_session", require
    )

    monkeypatch.setattr(
        http, "execute_idempotent_corroboration", execute
    )

    request = {
        "identity": identity,
        "idempotency_key": "controlled-key-0001",
        "submission_id": arguments["submission_id"],
        "received_at": arguments["received_at"],
        "request_id": arguments["request_id"],
        "response": arguments["response"],
        "proof": asdict(arguments["proof"]),
    }

    return request, result, calls


def test_http_composition_success(http_case):
    request, result, calls = http_case

    response = http.accept_authoritative_corroboration_http(
        **request
    )

    assert response.status_code == 200
    assert json.loads(response.body) == result
    assert response.headers["cache-control"] == "no-store"

    assert calls == [
        "build", "transaction", "session", "execute"
    ]


def test_http_composition_original_retry(http_case):
    request, result, calls = http_case

    request["submission_id"] = (
        "sub_550e8400-e29b-41d4-a716-446655440003"
    )

    request["received_at"] += timedelta(seconds=5)

    response = http.accept_authoritative_corroboration_http(
        **request
    )

    assert response.status_code == 200
    assert json.loads(response.body) == result
    assert calls[-1] == "execute"


@pytest.mark.parametrize(
    "field,value,status,code",
    [
        (
            "idempotency_key", "short", 422,
            "INVALID_IDEMPOTENCY_KEY",
        ),
        (
            "submission_id", "invalid", 400,
            "INVALID_SUBMISSION_BINDING",
        ),
        (
            "response", "APPROVED", 422,
            "INVALID_SUBMISSION",
        ),
        (
            "proof", {}, 422,
            "INVALID_SUBMISSION",
        ),
    ],
)
def test_http_composition_invalid_input(
    http_case, field, value, status, code
):
    request, _, calls = http_case

    request[field] = value

    response = http.accept_authoritative_corroboration_http(
        **request
    )

    assert response.status_code == status
    assert json.loads(response.body)["detail"]["code"] == code
    assert "execute" not in calls


@pytest.mark.parametrize(
    "error,status,code",
    [
        (
            IdempotencyConflict("conflicting submission"),
            409,
            "IDEMPOTENCY_CONFLICT",
        ),
        (
            IdempotencyUnavailable("database unavailable"),
            503,
            "DEPENDENCY_UNAVAILABLE",
        ),
        (
            http.service.CorroborationError(
                "UNAUTHENTICATED", "revoked"
            ),
            401,
            "UNAUTHENTICATED",
        ),
        (
            http.service.CorroborationError(
                "ACCESS_DENIED", "forbidden"
            ),
            403,
            "ACCESS_DENIED",
        ),
    ],
)
def test_http_composition_error_mapping(
    http_case, monkeypatch, error, status, code
):
    request, _, _ = http_case

    def fail(**kwargs):
        raise error

    monkeypatch.setattr(
        http, "execute_idempotent_corroboration", fail
    )

    response = http.accept_authoritative_corroboration_http(
        **request
    )

    assert response.status_code == status
    assert json.loads(response.body)["detail"]["code"] == code
    assert response.headers["cache-control"] == "no-store"

    if status == 401:
        assert response.headers["www-authenticate"] == "Bearer"


def test_http_composition_wrong_member(http_case):
    request, result, _ = http_case

    result["evidence"]["signedPayload"]["corroboratorId"] = (
        "member_other"
    )

    response = http.accept_authoritative_corroboration_http(
        **request
    )

    assert response.status_code == 503

    assert json.loads(response.body)["detail"]["code"] == (
        "INVALID_ACCEPTANCE_RESPONSE"
    )


def test_http_composition_session_refused_before_proof(
    http_case, monkeypatch
):
    request, _, calls = http_case

    def reject(**kwargs):
        raise http.service.CorroborationError(
            "UNAUTHENTICATED", "revoked"
        )

    monkeypatch.setattr(
        http, "require_transactional_session", reject
    )

    request["proof"] = {}

    response = http.accept_authoritative_corroboration_http(
        **request
    )

    assert response.status_code == 401
    assert "execute" not in calls


def test_http_without_idempotency_key(http_case):
    request, result, calls = http_case
    request["idempotency_key"] = None

    response = http.accept_authoritative_corroboration_http(
        **request
    )

    assert response.status_code == 200
    assert json.loads(response.body) == result
    assert calls == [
        "build", "transaction", "session", "execute"
    ]


@pytest.mark.parametrize("key", ["", " ", "short", "a" * 129])
def test_http_explicit_invalid_idempotency_key(http_case, key):
    request, _, calls = http_case
    request["idempotency_key"] = key

    response = http.accept_authoritative_corroboration_http(
        **request
    )

    assert response.status_code == 422
    assert json.loads(response.body)["detail"]["code"] == (
        "INVALID_IDEMPOTENCY_KEY"
    )
    assert "execute" not in calls
