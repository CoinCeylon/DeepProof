from fastapi import APIRouter, Request

from api.dependencies import (
    get_services,
    get_authenticated_identity,
)

from api.error_handlers import (
    convert_service_error,
)

from decisions.decision_store import (
    write_connection,
)

from decisions.device_access import (
    verify_authenticated_device,
)

from decisions.review_service import (
    get_request_review,
)

from decisions.membership_service import (
    resolve_member_id,
)


router = APIRouter(
    prefix="/api/requests",
    tags=["Requests"],
)


@router.get("/{requestId}/review")
def review_request(
    requestId: str,
    request: Request,
):
    """
    Retrieve authenticated request review details.
    """

    services = get_services(request=request)

    try:

        identity = get_authenticated_identity(
            request=request,
            services=services,
        )

        with write_connection() as conn:


            request_record = (
                services.request_service.get_request(
                    requestId,
                    connection=conn,
                )
            )

            if request_record is None:
                raise ValueError("REQUEST_NOT_FOUND")

            if request_record.get("requestId") != requestId:
                raise ValueError(
                    "REQUEST_CONTEXT_MISMATCH"
                )

            if identity.user_id not in (
                request_record["requesterId"],
                request_record["expectedSenderId"],
            ):
                raise ValueError("ACCESS_DENIED")

            verify_authenticated_device(
                membership_service=(
                    services.membership_service
                ),
                identity_service=(
                    services.identity_service
                ),
                authenticated_user_id=identity.user_id,
                device_id=identity.device_id,
                circle_id=request_record["circleId"],
                connection=conn,
            )

            resolve_member_id(
                membership_service=(
                    services.membership_service
                ),
                circle_id=request_record["circleId"],
                user_id=identity.user_id,
                connection=conn,
            )

            result = get_request_review(
                request_service=(
                    services.request_service
                ),
                request_id=requestId,
                authenticated_user_id=identity.user_id,
                connection=conn,
            )

        return result

    except Exception as error:

        raise convert_service_error(error) from error