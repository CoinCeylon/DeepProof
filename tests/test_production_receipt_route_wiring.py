"""Production receipt route registration and security regression."""

from fastapi.testclient import TestClient

from app.account_integration import _route_keys

from tests.test_application_signed_receipts import (
    signed_receipt_runtime,
)

from tests.test_consolidated_request_creation_http import (
    creation_http_runtime,
    authoritative_request_runtime,
    authoritative_policy_runtime,
    authoritative_http_runtime,
)


RECEIPT_ROUTES = {
    ("GET", "/api/receipts"),
    ("GET", "/api/receipts/{request_id}"),
    ("POST", "/api/receipts/verify"),
}


def test_receipt_routes_registered(signed_receipt_runtime):
    _, application, *_ = signed_receipt_runtime

    routes = _route_keys(application.routes)

    assert RECEIPT_ROUTES <= routes


def test_receipt_routes_exposed_in_openapi(signed_receipt_runtime):
    _, application, *_ = signed_receipt_runtime

    paths = application.openapi()["paths"]

    for method, path in RECEIPT_ROUTES:
        assert method.lower() in paths[path]


def test_receipt_history_requires_authentication(
    signed_receipt_runtime,
):
    _, application, *_ = signed_receipt_runtime

    with TestClient(application) as client:
        response = client.get("/api/receipts")

    assert response.status_code in (401, 403)
    assert response.headers["cache-control"] == "no-store"


def test_stored_receipt_requires_authentication(
    signed_receipt_runtime,
):
    (
        _,
        application,
        _,
        _,
        request_id,
        _,
        _,
    ) = signed_receipt_runtime

    with TestClient(application) as client:
        response = client.get(
            f"/api/receipts/{request_id}"
        )

    assert response.status_code in (401, 403)
    assert response.headers["cache-control"] == "no-store"


def test_authenticated_receipt_history_is_readable(
    signed_receipt_runtime,
):
    (
        _,
        application,
        requester_headers,
        _,
        _,
        _,
        _,
    ) = signed_receipt_runtime

    with TestClient(application) as client:
        response = client.get(
            "/api/receipts",
            headers=requester_headers,
        )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert isinstance(response.json()["receipts"], list)


def test_invalid_receipt_pagination_is_rejected(
    signed_receipt_runtime,
):
    (
        _,
        application,
        requester_headers,
        _,
        _,
        _,
        _,
    ) = signed_receipt_runtime

    with TestClient(application) as client:
        response = client.get(
            "/api/receipts?limit=21",
            headers=requester_headers,
        )

    assert response.status_code == 422
    assert response.headers["cache-control"] == "no-store"


def test_invalid_receipt_identifier_is_rejected(
    signed_receipt_runtime,
):
    (
        _,
        application,
        requester_headers,
        _,
        _,
        _,
        _,
    ) = signed_receipt_runtime

    with TestClient(application) as client:
        response = client.get(
            "/api/receipts/not-a-request-id",
            headers=requester_headers,
        )

    assert response.status_code == 422
    assert response.headers["cache-control"] == "no-store"


def test_receipt_routes_with_account_corroboration(
    creation_http_runtime,
):
    from fastapi import FastAPI

    applications = [
        value for value in creation_http_runtime
        if isinstance(value, FastAPI)
    ]

    assert len(applications) == 1

    application = applications[0]

    assert RECEIPT_ROUTES <= _route_keys(application.routes)

    paths = application.openapi()["paths"]

    for method, path in RECEIPT_ROUTES:
        assert method.lower() in paths[path]

    with TestClient(application) as client:
        response = client.get("/api/receipts")

    assert response.status_code in (401, 403)
    assert response.headers["cache-control"] == "no-store"


def test_account_installation_is_not_receipt_conditional():
    import ast
    import inspect
    from main import create_integrated_app

    factory = ast.parse(
        inspect.getsource(create_integrated_app)
    ).body[0]

    blocks = [
        node for node in factory.body
        if isinstance(node, ast.If)
        and ast.unparse(node.test)
        == "onboarding_hooks is not None"
    ]

    def is_account_installation(node):
        return (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and ast.unparse(node.value.func)
            == "install_account_routes"
        )

    matches = [
        block for block in blocks
        if any(
            is_account_installation(node)
            for node in block.body
        )
    ]

    assert len(matches) == 1

    account_block = matches[0]

    assert sum(
        is_account_installation(node)
        for node in account_block.body
    ) == 1

    receipt_conditions = [
        node for node in account_block.body
        if isinstance(node, ast.If)
        and ast.unparse(node.test)
        == "not enable_account_corroboration"
    ]

    assert len(receipt_conditions) == 1

    assert not any(
        is_account_installation(node)
        for node in ast.walk(receipt_conditions[0])
    )

