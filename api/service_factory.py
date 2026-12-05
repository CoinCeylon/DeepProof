import os

from app import clock
from app.account_authentication import AccountAuthenticationService

from app.demo_auth import (
    create_demo_authentication,
)

from app.integration_adapters import (
    IdentityServiceAdapter,
    MembershipServiceAdapter,
)

from api.dependencies import (
    ApplicationServices,
)


def create_authoritative_services(
    *,
    request_service,
    policy_service,
    corroboration_service,
    receipt_service,
) -> ApplicationServices:
    """
    Assemble Person 3 services using Person 1's
    authoritative foundation implementation.

    Remaining services are supplied by their
    respective component owners.
    """

    return ApplicationServices(
        request_service=request_service,
        membership_service=MembershipServiceAdapter(),
        identity_service=IdentityServiceAdapter(),
        policy_service=policy_service,
        corroboration_service=corroboration_service,
        receipt_service=receipt_service,
        clock_service=clock,
        authentication_service=(
            create_demo_authentication()
            if os.environ.get("DEEPPROOF_DEMO_AUTH") == "1"
            else AccountAuthenticationService()
        ),
    )

def create_integrated_services(
    *,
    policy_service,
    corroboration_service=None,
    receipt_service=None,
    cardano_client=None,
) -> ApplicationServices:
    """Assemble services using authoritative P1 and P2 components."""

    from app.request_integration import (
        configure_request_dependencies,
    )

    from decisions.request_repository_adapter import (
        AuthoritativeRequestService,
    )

    from decisions.receipt_integration_adapter import (
        create_authoritative_receipt_trigger,
    )

    configure_request_dependencies()

    if corroboration_service is None:
        from decisions.corroboration_service import AuthoritativeCorroborationService
        corroboration_service = AuthoritativeCorroborationService()

    if receipt_service is None:
        receipt_service = (
            create_authoritative_receipt_trigger(
                cardano_client=cardano_client,
            )
        )

        from decisions.durable_receipt_recovery import DurableReceiptTrigger
        receipt_service = DurableReceiptTrigger(receipt_service)

    elif cardano_client is not None:
        raise ValueError(
            "Supply either receipt_service or cardano_client"
        )

    return create_authoritative_services(
        request_service=AuthoritativeRequestService(),
        policy_service=policy_service,
        corroboration_service=corroboration_service,
        receipt_service=receipt_service,
    )
