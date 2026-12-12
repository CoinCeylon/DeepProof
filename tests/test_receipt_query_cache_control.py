"""Receipt cache-control boundary regression."""

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app import receipt_query_api as api


REQUEST_ID = "req_11111111-1111-4111-8111-111111111111"


@pytest.fixture
def application(monkeypatch):
    app = FastAPI()
    app.include_router(api.router)

    app.dependency_overrides[
        api.get_authoritative_identity
    ] = lambda: object()

    app.dependency_overrides[
        api.get_request_status_dependencies
    ] = lambda: object()

    monkeypatch.setattr(
        api,
        "list_owned_receipts",
        lambda **kwargs: {"receipts": []},
    )

    monkeypatch.setattr(
        api,
        "retrieve_owned_receipt",
        lambda **kwargs: {"receipt": {"requestId": REQUEST_ID}},
    )

    return app


@pytest.mark.parametrize(
    "path,status",
    [
        ("/api/receipts", 200),
        ("/api/receipts?limit=0", 422),
        ("/api/receipts?limit=21", 422),
        ("/api/receipts?limit=invalid", 422),
        ("/api/receipts?offset=-1", 422),
        ("/api/receipts?offset=1000001", 422),
        ("/api/receipts/invalid", 422),
        (f"/api/receipts/{REQUEST_ID}", 200),
    ],
)
def test_route_responses_not_cached(
    application, path, status
):
    with TestClient(application) as client:
        response = client.get(path)

    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("status", [401, 403, 503])
@pytest.mark.parametrize(
    "path",
    ["/api/receipts", f"/api/receipts/{REQUEST_ID}"],
)
def test_dependency_errors_not_cached(
    application, status, path
):
    def denied():
        raise HTTPException(
            status_code=status,
            detail="Request refused.",
            headers={
                "cache-control": "public, max-age=600",
                "X-Test-Header": "preserved",
            },
        )

    application.dependency_overrides[
        api.get_authoritative_identity
    ] = denied

    with TestClient(application) as client:
        response = client.get(path)

    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-test-header"] == "preserved"


def test_unexpected_dependency_failure_sanitised(
    application,
):
    def failure():
        raise RuntimeError("private-internal-error")

    application.dependency_overrides[
        api.get_request_status_dependencies
    ] = failure

    with TestClient(application) as client:
        response = client.get("/api/receipts")

    assert response.status_code == 503
    assert response.headers["cache-control"] == "no-store"
    assert "private-internal-error" not in response.text


def test_authentication_header_preserved(application):
    def denied():
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    application.dependency_overrides[
        api.get_authoritative_identity
    ] = denied

    with TestClient(application) as client:
        response = client.get("/api/receipts")

    assert response.status_code == 401
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["www-authenticate"] == "Bearer"
