from fastapi import APIRouter, Request, HTTPException

from app.account_authentication import (
    AccountAuthenticationService,
    AccountAuthenticatedIdentity,
)

from shared.schemas import OutcomeResponse

from api.dependencies import (
    get_services,
    get_authenticated_identity,
)

from api.error_handlers import (
    convert_service_error,
)

from decisions.finalisation_workflow import (
    finalise_authoritative_request,
)

from decisions.result_service import (
    build_result_response,
)


router = APIRouter(
    prefix="/api/requests",
    tags=["Outcomes"],
)


@router.get(
    "/{requestId}/result",
    response_model=OutcomeResponse,
)
def get_request_result(
    requestId: str,
    request: Request,
):
    """
    Retrieve the current or final verification outcome.

    Receipt processing is permitted only after
    genuine committed finalisation.
    """

    services = get_services(request=request)

    try:

        identity = get_authenticated_identity(
            request=request,
            services=services,
        )

        if isinstance(
            services.authentication_service,
            AccountAuthenticationService,
        ) and (
            not isinstance(identity, AccountAuthenticatedIdentity)
            or identity.simulated is not False
        ):
            raise HTTPException(
                status_code=401,
                detail={"code": "UNAUTHENTICATED"},
                headers={
                    "WWW-Authenticate": "Bearer",
                    "Cache-Control": "no-store",
                },
            )

        result = finalise_authoritative_request(
            request_id=requestId,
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
            corroboration_service=(
                services.corroboration_service
            ),
            clock_service=(
                services.clock_service
            ),
            receipt_service=(
                services.receipt_service
            ),
            authenticated_user_id=identity.user_id,
            authenticated_device_id=identity.device_id,
            authenticated_identity=identity,
        )

        return build_result_response(result)

    except Exception as error:

        raise convert_service_error(error) from error