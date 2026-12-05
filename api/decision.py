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

from request_management.app.services.submission_service import create_submission_context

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

        submission = create_submission_context()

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
            submitted_at=submission.received_at,
            submission_id=submission.submission_id,
            authenticated_identity=identity,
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

@router.get("/{challengeId}/decision-status")
def decision_status(challengeId: str, request: Request):
    from decisions.decision_status import get_decision_status
    from decisions.decision_store import read_connection
    from fastapi.responses import JSONResponse
    services = get_services(request=request)
    try:
        identity = get_authenticated_identity(request=request, services=services)
        with read_connection() as conn:
            conn.execute("PRAGMA query_only = ON")
            conn.execute("BEGIN")
            result = get_decision_status(services=services, identity=identity,
                challenge_id=challengeId, connection=conn)
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
    except Exception as error:
        raise convert_service_error(error) from error
