"""HTTP receipt query contracts and session security."""

from dataclasses import replace
import sqlite3
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app import receipt_query_api as api
from app import receipt_query_service as service


REQUEST_ID = "req_11111111-1111-4111-8111-111111111111"


@pytest.fixture
def client(monkeypatch):
    application = FastAPI()
    application.include_router(api.router)

    identity = object()
    dependencies = object()

    application.dependency_overrides[
        api.get_authoritative_identity
    ] = lambda: identity

    application.dependency_overrides[
        api.get_request_status_dependencies
    ] = lambda: dependencies

    def history(**kwargs):
        assert kwargs["identity"] is identity
        assert kwargs["dependencies"] is dependencies
        return {"receipts": []}

    def retrieve(**kwargs):
        assert kwargs["identity"] is identity
        assert kwargs["dependencies"] is dependencies
        assert kwargs["request_id"] == REQUEST_ID
        return {
            "receipt": {"requestId": REQUEST_ID},
            "salt": "test-only",
            "cardano": {"status": "CONFIRMED"},
        }

    monkeypatch.setattr(
        api, "list_owned_receipts", history
    )
    monkeypatch.setattr(
        api, "retrieve_owned_receipt", retrieve
    )

    with TestClient(application) as http:
        yield http, application


def test_history_response(client):
    http, _ = client
    result = http.get("/api/receipts")

    assert result.status_code == 200
    assert result.json() == {"receipts": []}
    assert result.headers["cache-control"] == "no-store"


def test_original_envelope_response(client):
    http, _ = client
    result = http.get(f"/api/receipts/{REQUEST_ID}")

    assert result.status_code == 200
    assert result.json()["receipt"]["requestId"] == REQUEST_ID
    assert result.json()["salt"] == "test-only"
    assert result.headers["cache-control"] == "no-store"


def test_pagination_forwarded(client, monkeypatch):
    http, _ = client

    def history(**kwargs):
        assert kwargs["limit"] == 5
        assert kwargs["offset"] == 10
        return {"receipts": []}

    monkeypatch.setattr(
        api, "list_owned_receipts", history
    )

    assert http.get(
        "/api/receipts?limit=5&offset=10"
    ).status_code == 200


@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=21",
        "limit=-1",
        "limit=abc",
        "offset=-1",
        "offset=1000001",
    ],
)
def test_invalid_pagination(client, query):
    http, _ = client

    assert http.get(
        f"/api/receipts?{query}"
    ).status_code == 422


@pytest.mark.parametrize(
    "request_id",
    [
        "invalid",
        "req_11111111",
        "REQ_11111111-1111-4111-8111-111111111111",
        "req_aaaaaaaa-AAAA-4111-8111-111111111111",
    ],
)
def test_invalid_request_id(
    client, monkeypatch, request_id
):
    http, _ = client

    def forbidden(**kwargs):
        pytest.fail("Unexpected receipt lookup")

    monkeypatch.setattr(
        api, "retrieve_owned_receipt", forbidden
    )

    response = http.get(
        f"/api/receipts/{request_id}"
    )

    assert response.status_code == 422
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "error,status,code",
    [
        (
            service.ReceiptAccessError("private"),
            403,
            "ACCESS_DENIED",
        ),
        (
            service.QueryNotFoundError("private"),
            404,
            "RECEIPT_NOT_FOUND",
        ),
        (
            service.ReceiptUnavailableError("private"),
            503,
            "RECEIPT_UNAVAILABLE",
        ),
        (
            service.QueryIntegrityError("private"),
            503,
            "RECEIPT_UNAVAILABLE",
        ),
        (
            sqlite3.OperationalError("private"),
            503,
            "RECEIPT_UNAVAILABLE",
        ),
    ],
)
def test_sanitised_error_response(
    client, monkeypatch, error, status, code
):
    http, _ = client

    def failed(**kwargs):
        raise error

    monkeypatch.setattr(
        api, "retrieve_owned_receipt", failed
    )

    response = http.get(
        f"/api/receipts/{REQUEST_ID}"
    )

    assert response.status_code == status
    assert response.json()["detail"]["code"] == code
    assert "private" not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_authentication_required(client, monkeypatch):
    http, application = client

    def unauthenticated():
        raise HTTPException(
            401,
            detail="Authentication required",
            headers={"Cache-Control": "no-store"},
        )

    def forbidden(**kwargs):
        pytest.fail("Unauthenticated receipt lookup")

    application.dependency_overrides[
        api.get_authoritative_identity
    ] = unauthenticated

    monkeypatch.setattr(
        api, "list_owned_receipts", forbidden
    )

    assert http.get(
        "/api/receipts"
    ).status_code == 401


@pytest.fixture
def account():
    return service.AccountAuthenticatedIdentity(
        user_id="user-test",
        device_id="device-test",
        circle_id="circle-test",
        member_id="member-test",
        membership_status="ACTIVE",
        device_status="ACTIVE",
        circle_trust_status="TRUSTED",
        verification_access_granted=True,
        simulated=False,
        _session_reference="test-session-reference",
    )


@pytest.fixture
def transaction():
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA query_only = ON")
    connection.execute("BEGIN")

    try:
        yield connection
    finally:
        connection.rollback()
        connection.close()


def require_account(account, transaction):
    service.require_receipt_account(
        account,
        SimpleNamespace(query_dependencies=object()),
        transaction,
    )


def test_session_revalidated(
    monkeypatch, account, transaction
):
    calls = []

    def revalidate(**kwargs):
        assert kwargs["identity"] is account
        assert kwargs["circle_id"] == account.circle_id
        assert kwargs["connection"] is transaction
        assert transaction.in_transaction
        calls.append(True)
        return account

    monkeypatch.setattr(
        service,
        "revalidate_authenticated_identity",
        revalidate,
    )
    monkeypatch.setattr(
        service,
        "is_active_member",
        lambda **kwargs: True,
    )

    require_account(account, transaction)

    assert calls == [True]


@pytest.mark.parametrize(
    "field,value",
    [
        ("user_id", "other-user"),
        ("device_id", "other-device"),
        ("member_id", "other-member"),
        ("circle_id", "other-circle"),
        ("membership_status", "REVOKED"),
        ("device_status", "COMPROMISED"),
        ("circle_trust_status", "UNTRUSTED"),
        ("verification_access_granted", False),
        ("simulated", True),
        ("_session_reference", "different-session"),
    ],
)
def test_changed_session_refused(
    monkeypatch, account, transaction, field, value
):
    monkeypatch.setattr(
        service,
        "revalidate_authenticated_identity",
        lambda **kwargs: replace(
            account, **{field: value}
        ),
    )

    def forbidden(**kwargs):
        pytest.fail("Invalid session reached membership")

    monkeypatch.setattr(
        service, "is_active_member", forbidden
    )

    with pytest.raises(service.ReceiptAccessError):
        require_account(account, transaction)


@pytest.mark.parametrize("status", [401, 403])
def test_revoked_session_refused(
    monkeypatch, account, transaction, status
):
    def revoked(**kwargs):
        raise service.AccountError(
            "TEST_DENIED", "private", status
        )

    monkeypatch.setattr(
        service,
        "revalidate_authenticated_identity",
        revoked,
    )

    with pytest.raises(service.ReceiptAccessError):
        require_account(account, transaction)


def test_writable_transaction_refused(
    account, monkeypatch
):
    connection = sqlite3.connect(":memory:")

    def forbidden(**kwargs):
        pytest.fail("Writable session validation")

    monkeypatch.setattr(
        service,
        "revalidate_authenticated_identity",
        forbidden,
    )

    try:
        connection.execute("BEGIN")

        with pytest.raises(
            service.ReceiptUnavailableError
        ):
            require_account(account, connection)
    finally:
        connection.rollback()
        connection.close()


def test_session_validator_cannot_end_transaction(
    monkeypatch, account, transaction
):
    def invalid(**kwargs):
        transaction.rollback()
        return account

    monkeypatch.setattr(
        service,
        "revalidate_authenticated_identity",
        invalid,
    )

    with pytest.raises(service.ReceiptUnavailableError):
        require_account(account, transaction)
