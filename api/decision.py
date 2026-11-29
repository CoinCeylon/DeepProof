from fastapi import APIRouter, Request

from shared.schemas import (
    DecisionInput,
    DecisionResponse,
)

from api.dependencies import (
    get_services,
    get_authenticated_identity,
)

from api.error_handlers import (
    convert_service_error,
)

from decisions.acceptance_workflow import (
    accept_sender_decision,
)

from decisions.clock_service import (
    get_authoritative_time,
)

from decisions.receipt_trigger import (
    trigger_receipt_after_commit,
)


router = APIRouter(
    prefix="/api/challenges",
    tags=["Decisions"],
)


@router.post(
    "/{challengeId}/decision",
    response_model=DecisionResponse,
)
def submit_decision(
    challengeId: str,
    decision_input: DecisionInput,
    request: Request,
):
    """
    Accept an authenticated direct sender decision.

    Identity and device information must originate
    from authoritative backend authentication.
    """

    services = get_services(request=request)

    try:

        submitted_at = get_authoritative_time(
            services.clock_service
        )

        identity = get_authenticated_identity(
            request=request,
            services=services,
        )

        decision = decision_input.decision

        if hasattr(decision, "value"):
            decision = decision.value

        result = accept_sender_decision(
            request_service=(
                services.request_service
            ),
            membership_service=(
                services.membership_service
            ),
            identity_service=(
                services.identity_service
            ),
            policy_service=(
                services.policy_service
            ),
            clock_service=(
                services.clock_service
            ),
            authenticated_user_id=identity.user_id,
            challenge_id=challengeId,
            device_id=identity.device_id,
            decision=decision,
            submitted_at=submitted_at,
        )

    except Exception as error:

        raise convert_service_error(error) from error

    # The acceptance workflow owns its transaction.
    # Reaching this point means that it has committed.

    trigger_receipt_after_commit(
        request_id=result["requestId"],
        receipt_service=services.receipt_service,
    )

    return result