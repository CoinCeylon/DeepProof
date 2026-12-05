from dataclasses import dataclass
from typing import Any, Protocol

from fastapi import HTTPException, Request

from app import clock
from decisions.clock_service import ClockService


@dataclass(frozen=True)
class AuthenticatedIdentity:

    user_id: str
    device_id: str


class AuthenticationService(Protocol):

    def authenticate(
        self,
        request: Request,
    ) -> AuthenticatedIdentity:
        """
        Resolve authenticated identity using
        authoritative backend authentication.

        Must not trust arbitrary user or device IDs
        supplied by the frontend.
        """
        ...


@dataclass(frozen=True)
class ApplicationServices:

    request_service: Any
    membership_service: Any
    identity_service: Any
    policy_service: Any
    corroboration_service: Any
    receipt_service: Any

    # Person 1's authoritative shared clock.
    # Explicit clock injection remains available
    # for isolated regression testing.
    clock_service: ClockService = clock

    authentication_service: (
        AuthenticationService | None
    ) = None


_services: ApplicationServices | None = None


def configure_services(
    services: ApplicationServices,
) -> None:

    global _services

    if not isinstance(
        services,
        ApplicationServices,
    ):
        raise TypeError(
            "Invalid application services"
        )

    _services = services


def clear_services() -> None:

    global _services

    _services = None


def integration_pending() -> HTTPException:

    return HTTPException(
        status_code=503,
        detail={
            "code": "INTEGRATION_PENDING",
            "message": (
                "Authoritative services "
                "are not configured"
            ),
        },
    )


def get_services(
    request: Request | None = None,
) -> ApplicationServices:

    if request is not None:

        services = getattr(
            request.app.state,
            "services",
            None,
        )

    else:

        # Compatibility for standalone tests.
        services = _services

    if not isinstance(
        services,
        ApplicationServices,
    ):
        raise integration_pending()

    if services.authentication_service is None:
        raise integration_pending()

    required_services = (
        services.request_service,
        services.membership_service,
        services.identity_service,
        services.policy_service,
        services.corroboration_service,
        services.receipt_service,
        services.clock_service,
    )

    if any(
        service is None
        for service in required_services
    ):
        raise integration_pending()

    return services


def get_authenticated_identity(
    *,
    request: Request,
    services: ApplicationServices,
) -> AuthenticatedIdentity:

    if services.authentication_service is None:
        raise integration_pending()

    identity = (
        services.authentication_service.authenticate(
            request
        )
    )

    if not isinstance(
        identity,
        AuthenticatedIdentity,
    ):
        raise HTTPException(
            status_code=401,
            detail={
                "code": "UNAUTHENTICATED",
                "message": "Authentication required",
            },
        )

    if any(
        not isinstance(value, str)
        or not value.strip()
        for value in (
            identity.user_id,
            identity.device_id,
        )
    ):
        raise HTTPException(
            status_code=401,
            detail={
                "code": "UNAUTHENTICATED",
                "message": "Invalid authenticated identity",
            },
        )

    return identity