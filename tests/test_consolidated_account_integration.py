import pytest

from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app import database
from app.account_api import create_account_router
from app.device_api import create_device_router
from app.circle_api import create_circle_router

from app.account_authentication import (
    AccountAuthenticationService,
)

from app.account_integration import (
    build_onboarding_hooks,
    install_account_routes,
)

from app.onboarding_hooks import (
    CredentialProvisioningUnavailable,
)


@pytest.fixture
def account_hooks(monkeypatch):
    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    def unavailable_credential(**kwargs):
        raise CredentialProvisioningUnavailable(
            "Native runtime unavailable in this test."
        )

    return build_onboarding_hooks(
        provision_credential=unavailable_credential,
    )


def route_keys(routes):
    from app.account_integration import _route_keys

    return _route_keys(routes)


def openapi_route_keys(application):
    methods = {
        "get", "post", "put", "patch",
        "delete", "head", "options", "trace",
    }

    return {
        (method.upper(), path)
        for path, operations in application.openapi()["paths"].items()
        for method in operations
        if method in methods
    }


def expected_account_routes(hooks):
    return route_keys([
        route
        for router in (
            create_account_router(),
            create_device_router(),
            create_circle_router(hooks=hooks),
        )
        for route in router.routes
    ])


def install(application, hooks):
    install_account_routes(
        application,
        authentication_service=AccountAuthenticationService(),
        hooks=hooks,
    )


def test_consolidated_account_routes(account_hooks):
    application = FastAPI()

    install(application, account_hooks)

    actual = route_keys(application.routes)
    expected = expected_account_routes(account_hooks)

    assert actual == expected
    assert openapi_route_keys(application) == expected
    assert len(expected) == 22
    assert len(expected) > 0

    assert ("POST", "/api/auth/register") in actual
    assert ("POST", "/api/auth/login") in actual
    assert ("GET", "/api/auth/session") in actual

    assert application.state.account_routes_installed is True


def test_duplicate_installation_rejected(account_hooks):
    application = FastAPI()

    install(application, account_hooks)

    count = len(application.routes)

    with pytest.raises(RuntimeError):
        install(application, account_hooks)

    assert len(application.routes) == count


def test_existing_route_collision_rejected(account_hooks):
    application = FastAPI()

    @application.post("/api/auth/register")
    def existing():
        return {}

    count = len(application.routes)

    with pytest.raises(RuntimeError):
        install(application, account_hooks)

    assert len(application.routes) == count


def test_demo_mode_rejected(account_hooks, monkeypatch):
    monkeypatch.setenv("DEEPPROOF_DEMO_AUTH", "1")

    application = FastAPI()
    count = len(application.routes)

    with pytest.raises(RuntimeError):
        install(application, account_hooks)

    assert len(application.routes) == count


def test_invalid_authentication_rejected(account_hooks):
    application = FastAPI()

    with pytest.raises(TypeError):
        install_account_routes(
            application,
            authentication_service=object(),
            hooks=account_hooks,
        )


def test_missing_credential_provisioner_rejected(account_hooks):
    with pytest.raises(TypeError):
        build_onboarding_hooks(
            provision_credential=None,
        )


def test_account_http_requires_authentication(account_hooks):
    application = FastAPI()

    install(application, account_hooks)

    with TestClient(application) as client:
        response = client.get("/api/auth/session")

    assert response.status_code == 401
    assert response.headers["Cache-Control"] == "no-store"


def test_actual_integrated_factory(
    account_hooks,
    tmp_path,
    monkeypatch,
):
    from main import create_integrated_app
    from policy.services import eligibility_service

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "consolidated-account.sqlite3",
    )

    application = create_integrated_app(
        policy_service=eligibility_service,
        enable_account_corroboration=True,
        onboarding_hooks=account_hooks,
    )

    actual = route_keys(application.routes)

    assert expected_account_routes(account_hooks) <= actual
    assert expected_account_routes(account_hooks) <= openapi_route_keys(application)

    assert "/api/requests" in application.openapi()["paths"]

    assert application.state.account_routes_installed is True

    with TestClient(application) as client:
        response = client.get("/api/auth/session")

    assert response.status_code == 401

    with database.transaction() as connection:
        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def test_integrated_factory_rejects_demo_mode(
    account_hooks,
    monkeypatch,
    tmp_path,
):
    from main import create_integrated_app
    from policy.services import eligibility_service

    path = tmp_path / "must-not-be-created.sqlite3"

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        path,
    )

    monkeypatch.setenv("DEEPPROOF_DEMO_AUTH", "1")

    with pytest.raises(RuntimeError):
        create_integrated_app(
            policy_service=eligibility_service,
            onboarding_hooks=account_hooks,
        )

    assert not path.exists()


def test_included_router_collision_rejected(account_hooks):
    from fastapi import APIRouter

    application = FastAPI()
    router = APIRouter()

    @router.post("/register")
    def existing():
        return {}

    application.include_router(
        router,
        prefix="/api/auth",
    )

    count = len(application.routes)

    with pytest.raises(
        RuntimeError,
        match="Account route collision",
    ):
        install(application, account_hooks)

    assert len(application.routes) == count

    assert not getattr(
        application.state,
        "account_routes_installed",
        False,
    )


def test_nested_router_prefixes():
    from fastapi import APIRouter

    application = FastAPI()
    outer = APIRouter()
    inner = APIRouter()

    @inner.get("/example")
    def example():
        return {}

    outer.include_router(inner, prefix="/nested")
    application.include_router(outer, prefix="/api")

    assert route_keys(application.routes) == {
        ("GET", "/api/nested/example"),
    }

    assert route_keys(application.routes) == openapi_route_keys(application)


def test_duplicate_included_routes_rejected():
    from fastapi import APIRouter

    application = FastAPI()
    router = APIRouter()

    @router.get("/example")
    def example():
        return {}

    application.include_router(router)
    application.include_router(router)

    with pytest.raises(
        RuntimeError,
        match="Duplicate application route",
    ):
        route_keys(application.routes)


def test_integrated_database_initializes_policy_tables(
    tmp_path,
    monkeypatch,
):
    from app.integrated_database import initialize_integrated_database

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "policy-schema.sqlite3",
    )

    initialize_integrated_database()

    with database.transaction() as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

        assert {
            "policy_snapshots",
            "policy_audit",
            "policy_decisions",
            "stored_proofs",
        } <= tables

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

    initialize_integrated_database()

    with database.transaction() as connection:
        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def test_policy_schema_initialization_is_transactional(
    tmp_path,
):
    import sqlite3

    from policy.repositories.policy_repository import (
        init_policy_tables,
    )

    connection = sqlite3.connect(
        tmp_path / "policy-rollback.sqlite3",
    )

    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")

        init_policy_tables(connection)

        assert connection.in_transaction

        connection.rollback()

        assert connection.execute(
            "SELECT name FROM sqlite_master "
            "WHERE name = 'policy_snapshots'"
        ).fetchone() is None

    finally:
        connection.close()
