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

def create_integrated_app(
    *,
    policy_service,
    corroboration_service=None,
    receipt_service=None,
    cardano_client=None,
) -> FastAPI:
    """Create the application using integrated backend services."""

    from app.integrated_database import (
        initialize_integrated_database,
    )

    from api.service_factory import (
        create_integrated_services,
    )

    initialize_integrated_database()

    services = create_integrated_services(
        policy_service=policy_service,
        corroboration_service=corroboration_service,
        receipt_service=receipt_service,
        cardano_client=cardano_client,
    )

    application = create_app(services)
    from api.p2_integration import install_p2_routes
    install_p2_routes(application, services)
    return application
