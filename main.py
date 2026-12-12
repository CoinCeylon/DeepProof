from fastapi import FastAPI

from api.review import router as review_router
from api.decision import router as decision_router
from api.outcome import router as outcome_router

from api.dependencies import ApplicationServices

from app.demo_auth import (
    DemoAuthenticationService,
    create_demo_router,
)

from app.demo_controls import create_controls_router


def create_app(
    services: ApplicationServices | None = None,
) -> FastAPI:
    """
    Create an isolated Person 3 FastAPI application.

    Authoritative services are supplied during
    team integration.
    """

    if services is not None and not isinstance(
        services,
        ApplicationServices,
    ):
        raise TypeError("Invalid application services")

    application = FastAPI(
        title="DeepProof Person 3 API",
        version="0.2.0",
    )

    application.state.services = services

    if services is not None:
        from request_management.app.services.lifecycle_clock import (
            configure_lifecycle_clock,
        )

        configure_lifecycle_clock(
            services.clock_service.now
        )


    # Register Person 1's demo authentication and controls
    # using the same authentication service instance.
    if services is not None:

        if isinstance(
            services.authentication_service,
            DemoAuthenticationService,
        ):

            application.include_router(
                create_demo_router(
                    services.authentication_service
                )
            )

            application.include_router(
                create_controls_router(
                    services.authentication_service
                )
            )


    application.include_router(review_router)
    application.include_router(decision_router)
    application.include_router(outcome_router)

    @application.get("/health")
    def health():

        return {
            "status": "ok"
        }

    return application


app = create_app()

def create_integrated_app(*, policy_service, corroboration_service=None, receipt_service=None, cardano_client=None, enable_account_corroboration=False, onboarding_hooks=None, request_creation_dependencies=None) -> FastAPI:
    """Create the application using integrated backend services."""
    from app.integrated_database import initialize_integrated_database
    from api.service_factory import create_integrated_services
    if onboarding_hooks is not None:
        from app.account_integration import require_account_mode
        from app.onboarding_hooks import OnboardingHooks
        require_account_mode()
        if not isinstance(onboarding_hooks, OnboardingHooks):
            raise TypeError('Authoritative onboarding hooks required')
    initialize_integrated_database()
    services = create_integrated_services(policy_service=policy_service, corroboration_service=corroboration_service, receipt_service=receipt_service, cardano_client=cardano_client)
    application = create_app(services)
    from api.request_integration import install_p2_routes
    install_p2_routes(
        application,
        services,
        enable_account_corroboration=enable_account_corroboration,
        request_creation_dependencies=request_creation_dependencies,
    )
    if onboarding_hooks is not None:
        from app.account_integration import (
            install_account_routes,
            _route_keys,
        )
        from app.receipt_query_api import (
            router as receipt_query_router,
        )

        install_account_routes(
            application,
            authentication_service=services.authentication_service,
            hooks=onboarding_hooks,
        )

        if not enable_account_corroboration:
            existing_routes = _route_keys(application.routes)
            receipt_routes = _route_keys(receipt_query_router.routes)

            if existing_routes & receipt_routes:
                raise RuntimeError(
                    "Receipt query route collision: "
                    + repr(sorted(existing_routes & receipt_routes))
                )

            application.include_router(receipt_query_router)

    return application



def create_consolidated_midnight_app(
    *,
    runtime_root,
    witness_key_path,
    request_creation_dependencies,
    receipt_service=None,
    cardano_client=None,
) -> FastAPI:
    """Create the account-mode application with genuine Midnight."""

    from app.account_integration import require_account_mode
    from app.midnight_integration import initialize_consolidated_midnight
    from app.midnight_http_integration import install_midnight_routes
    from request_management.app.services.request_creation_dependencies import (
        CreationDependencies,
    )
    from policy.services import eligibility_service

    require_account_mode()

    if not isinstance(
        request_creation_dependencies,
        CreationDependencies,
    ):
        raise TypeError("Request creation configuration required")

    if receipt_service is not None and cardano_client is not None:
        raise ValueError("Supply either receipt_service or cardano_client")

    runtime, hooks = initialize_consolidated_midnight(
        runtime_root=runtime_root,
        witness_key_path=witness_key_path,
    )

    application = create_integrated_app(
        policy_service=eligibility_service,
        receipt_service=receipt_service,
        cardano_client=cardano_client,
        enable_account_corroboration=True,
        onboarding_hooks=hooks,
        request_creation_dependencies=request_creation_dependencies,
    )

    install_midnight_routes(
        application,
        runtime=runtime,
    )

    from decisions.receipt_recovery_worker import (
        install_receipt_recovery_worker,
    )

    install_receipt_recovery_worker(application)

    return application
