"""Install genuine Midnight HTTP endpoints in account mode."""

from app import database, clock, membership_service

from app.account_authentication import (
    AccountAuthenticationService,
    AccountAuthenticatedIdentity,
)

from app.account_integration import (
    require_account_mode,
    _route_keys,
)

from app.midnight_account_session import (
    validate_midnight_session,
)

from policy.adapters.foundation_adapter import FoundationPolicyAdapter
from policy.services.midnight_runtime import MidnightRuntime
from policy.api.midnight_router import create_midnight_router
from policy.api.body_limit import MidnightBodyLimitMiddleware

from fastapi import HTTPException
from app.corroboration_recovery_api import (
    create_corroboration_recovery_router,
)
from app.corroboration_query_api import (
    create_corroboration_query_router,
)


def install_midnight_routes(application, *, runtime):
    require_account_mode()

    if not isinstance(runtime, MidnightRuntime):
        raise TypeError("Authoritative Midnight runtime required")

    if getattr(application.state, "midnight_routes_installed", False):
        raise RuntimeError("Midnight routes already installed")

    authentication = application.state.services.authentication_service

    if not isinstance(authentication, AccountAuthenticationService):
        raise TypeError("Account authentication required")

    def authenticate(request):
        principal = authentication.authenticate(request)

        if (
            not isinstance(principal, AccountAuthenticatedIdentity)
            or principal.simulated is not False
        ):
            raise HTTPException(
                status_code=401,
                detail={"code": "UNAUTHENTICATED"},
                headers={
                    "Cache-Control": "no-store",
                    "WWW-Authenticate": "Bearer",
                },
            )

        return principal

    router = create_midnight_router(
        runtime=runtime,
        authenticate=authenticate,
        memberships=membership_service,
        devices=FoundationPolicyAdapter(),
        get_connection=database.get_connection,
        now=clock.now,
        validate_session=validate_midnight_session,
    )

    query_router = create_corroboration_query_router(
        authenticate=authenticate,
    )

    recovery_router = create_corroboration_recovery_router(
        authenticate=authenticate,
    )

    existing = set(_route_keys(application.routes))
    incoming = (
        list(_route_keys(router.routes))
        + list(_route_keys(query_router.routes))
        + list(_route_keys(recovery_router.routes))
    )

    if (
        len(incoming) != len(set(incoming))
        or existing.intersection(incoming)
    ):
        raise RuntimeError("Duplicate Midnight routes")

    application.include_router(router)
    application.include_router(query_router)
    application.include_router(recovery_router)

    application.add_middleware(
        MidnightBodyLimitMiddleware,
        max_bytes=4096,
    )

    application.state.midnight_routes_installed = True
