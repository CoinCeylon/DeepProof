"""Consolidated authoritative account onboarding integration."""

import os

from fastapi.routing import APIRoute

from app import clock
from app import membership_service

from app.account_api import create_account_router
from app.device_api import create_device_router
from app.circle_api import create_circle_router

from app.account_authentication import (
    AccountAuthenticationService,
)

from app.onboarding_hooks import OnboardingHooks


def require_account_mode():
    from app import account_service

    if os.environ.get("DEEPPROOF_DEMO_AUTH") == "1":
        raise RuntimeError(
            "Consolidated account mode cannot use demo authentication."
        )

    account_service._require_account_mode()


def initialize_circle_policy(
    *,
    circle_id,
    creator_member_id,
    connection,
):
    """Persist the initial authoritative policy in the caller transaction."""

    from policy.services.policy_config_service import default_policy

    from policy.repositories.policy_repository import (
        get_current_policy,
        save_policy_snapshot,
    )

    require_account_mode()

    if not connection.in_transaction:
        raise RuntimeError(
            "Caller-owned transaction required."
        )

    if connection.execute(
        "PRAGMA query_only"
    ).fetchone()[0]:
        raise RuntimeError(
            "Writable transaction required."
        )

    creator = membership_service.get_member_by_id(
        creator_member_id,
        connection=connection,
    )

    if (
        creator is None
        or creator["circleId"] != circle_id
        or creator["status"] != "ACTIVE"
        or "CIRCLE_ADMIN" not in creator["roles"]
        or "MANAGE_CIRCLE_POLICY"
            not in creator["permissions"]
    ):
        raise RuntimeError(
            "Invalid policy initialization authority."
        )

    existing = get_current_policy(
        connection,
        circle_id,
    )

    if existing is not None:
        raise RuntimeError(
            "Initial circle policy already exists."
        )

    settings = default_policy(circle_id)

    if hasattr(settings, "settings"):
        settings = settings.settings

    result = save_policy_snapshot(
        connection,
        settings,
        clock.now(),
        changed_by=creator_member_id,
    )

    if result.policy_version != 1:
        raise RuntimeError(
            "Invalid initial policy version."
        )

    if not connection.in_transaction:
        raise RuntimeError(
            "Policy initializer lost caller transaction."
        )

    return result


def build_onboarding_hooks(*, provision_credential):
    """Require an explicitly supplied credential provisioner."""

    require_account_mode()

    if not callable(provision_credential):
        raise TypeError(
            "Authoritative credential provisioner required."
        )

    return OnboardingHooks(
        initialize_circle_policy=initialize_circle_policy,
        provision_credential=provision_credential,
    )


def _route_keys(routes, *, prefix="", ancestry=()):
    """Enumerate direct and deferred included API routes."""

    keys = set()

    def add(key):
        if key in keys:
            raise RuntimeError(
                "Duplicate application route: "
                + key[0] + " " + key[1]
            )

        keys.add(key)

    for route in routes:
        if isinstance(route, APIRoute):
            for method in route.methods or ():
                add((method, prefix + route.path_format))

            continue

        original_router = getattr(
            route,
            "original_router",
            None,
        )

        if original_router is not None:
            context = getattr(
                route,
                "include_context",
                None,
            )

            if context is None:
                raise RuntimeError(
                    "Included router context unavailable."
                )

            included_prefix = getattr(
                context,
                "prefix",
                None,
            )

            if not isinstance(included_prefix, str):
                raise RuntimeError(
                    "Included router prefix unavailable."
                )

            if id(original_router) in ancestry:
                raise RuntimeError(
                    "Recursive router inclusion."
                )

            nested = _route_keys(
                original_router.routes,
                prefix=prefix + included_prefix,
                ancestry=ancestry + (id(original_router),),
            )

            for key in nested:
                add(key)

            continue

        if type(route).__name__ == "_IncludedRouter":
            raise RuntimeError(
                "Unsupported included router representation."
            )

    return keys


def install_account_routes(
    application,
    *,
    authentication_service,
    hooks,
):
    """Mount existing P1 routers without duplicating their logic."""

    require_account_mode()

    if not isinstance(
        authentication_service,
        AccountAuthenticationService,
    ):
        raise TypeError(
            "Authoritative account authentication required."
        )

    if not isinstance(hooks, OnboardingHooks):
        raise TypeError(
            "Authoritative onboarding hooks required."
        )

    if getattr(
        application.state,
        "account_routes_installed",
        False,
    ):
        raise RuntimeError(
            "Account routes already installed."
        )

    routers = (
        create_account_router(),
        create_device_router(),
        create_circle_router(hooks=hooks),
    )

    existing = _route_keys(application.routes)

    proposed = _route_keys([
        route
        for router in routers
        for route in router.routes
    ])

    if existing & proposed:
        raise RuntimeError(
            "Account route collision: "
            + repr(sorted(existing & proposed))
        )

    for router in routers:
        application.include_router(router)

    application.state.account_routes_installed = True
