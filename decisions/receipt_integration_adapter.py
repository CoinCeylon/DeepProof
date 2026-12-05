"""Connect P4 receipt orchestration to authoritative P3 evidence."""

from app.integration_adapters import (
    create_receipt_service,
)

from app.receipt_trigger_support import (
    ReceiptTriggerAdapter,
)

from app.corroboration_store import (
    get_verified_corroborations,
)

from decisions.decision_store import (
    get_accepted_sender_decision,
)

from decisions.finalisation_store import (
    get_finalisation_record,
)


def create_authoritative_receipt_service(
    *,
    cardano_client=None,
):

    from request_management.app.repositories.request_repository import (
        get_request,
    )

    return create_receipt_service(
        request_status_provider=get_request,
        finalisation_provider=get_finalisation_record,
        sender_decision_provider=get_accepted_sender_decision,
        corroboration_provider=get_verified_corroborations,
        cardano_client=cardano_client,
    )


def create_authoritative_receipt_trigger(
    *,
    cardano_client=None,
):

    receipt_service = (
        create_authoritative_receipt_service(
            cardano_client=cardano_client,
        )
    )

    return ReceiptTriggerAdapter(receipt_service)
