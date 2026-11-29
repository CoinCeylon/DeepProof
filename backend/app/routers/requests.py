"""DeepProof - Requests API Router.

Owner: Person 2
Reference: Integration Specification v5.4
"""

import logging
import sqlite3

from typing import Annotated, Any

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)

from backend.app.models.request import (
    CreateRequestInput,
)

from backend.app.models.request_api import (
    CreateRequestResponse,
    CreatedChallengeResponse,
)

from backend.app.services.request_api_dependencies import (
    get_authenticated_user_id,
    get_request_creation_dependencies,
)

from backend.app.services.request_creation_dependencies import (
    CreationDependencies,
    CreationDependencyError,
    CreationForbiddenError,
    CreationConflictError,
)

from backend.app.services.request_creation_service import (
    create_request,
)

from backend.app.services.request_validation_service import (
    RequestBusinessValidationError,
)


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/api/requests",
    tags=["Requests"],
)


# --------------------------------------------------
# 1. Shared API error helper
# --------------------------------------------------

def request_api_error(
    status_code: int,
    code: str,
    message: str,
    **extra: Any,
) -> HTTPException:

    return HTTPException(
        status_code=status_code,
        detail={
            "code": code,
            "message": message,
            **extra,
        },
    )


# --------------------------------------------------
# 2. Public response construction
# --------------------------------------------------

def build_creation_response(
    result: dict[str, Any],
) -> CreateRequestResponse:

    request = result["request"]

    challenge = result["challenge"]

    return CreateRequestResponse(
        requestId=request["requestId"],
        requestHash=request["requestHash"],
        policyVersion=request["policyVersion"],
        status=request["status"],
        createdAt=request["createdAt"],
        challenge=CreatedChallengeResponse(
            challengeId=challenge["challengeId"],
            issuedAt=challenge["issuedAt"],
            expiresAt=challenge["expiresAt"],
            state=challenge["state"],
        ),
    )


# --------------------------------------------------
# 3. Atomic request creation endpoint
# --------------------------------------------------

@router.post(
    "",
    response_model=CreateRequestResponse,
    status_code=201,
    summary="Create and lock a verification request",
    responses={
        401: {
            "description": "Authentication required",
        },
        403: {
            "description": "Request creation forbidden",
        },
        409: {
            "description": "Request creation conflict",
        },
        422: {
            "description": "Invalid request input",
        },
        500: {
            "description": "Internal request creation error",
        },
        503: {
            "description": "Authoritative dependency unavailable",
        },
    },
)
def create_request_endpoint(
    request: CreateRequestInput,
    authenticated_user_id: Annotated[
        str,
        Depends(get_authenticated_user_id),
    ],
    dependencies: Annotated[
        CreationDependencies,
        Depends(get_request_creation_dependencies),
    ],
) -> CreateRequestResponse:

    """
    Validate, construct, lock and persist a request
    together with its associated direct challenge.

    HTTP 201 is returned only after the atomic
    creation service successfully commits.
    """

    try:

        return create_request(
            request,
            authenticated_requester_id=(
                authenticated_user_id
            ),
            dependencies=dependencies,
            prepare_response=build_creation_response,
        )

    except RequestBusinessValidationError as exc:

        raise request_api_error(
            422,
            "REQUEST_VALIDATION_FAILED",
            "Request business validation failed.",
            fieldErrors=exc.field_errors,
        ) from exc

    except CreationForbiddenError as exc:

        raise request_api_error(
            403,
            "REQUEST_CREATION_FORBIDDEN",
            "The requester or expected sender "
            "is not authorised for this operation.",
        ) from exc

    except CreationConflictError as exc:

        raise request_api_error(
            409,
            "REQUEST_CREATION_CONFLICT",
            "Request creation could not be completed "
            "because its authoritative context "
            "or lifecycle state changed.",
        ) from exc

    except CreationDependencyError as exc:

        raise request_api_error(
            503,
            "DEPENDENCY_UNAVAILABLE",
            "An authoritative request creation "
            "dependency is unavailable.",
        ) from exc

    except sqlite3.OperationalError as exc:

        logger.error(
            "Request creation database operation failed."
        )

        raise request_api_error(
            503,
            "DATABASE_UNAVAILABLE",
            "The request database is temporarily "
            "unavailable.",
        ) from exc

    except Exception as exc:

        logger.error(
            "Unexpected request creation failure."
        )

        raise request_api_error(
            500,
            "INTERNAL_ERROR",
            "Request creation could not be completed.",
        ) from exc

# --------------------------------------------------
# Request retrieval endpoints
# --------------------------------------------------

from backend.app.models.request import RequestId

from backend.app.models.request_api import (
    MyRequestsResponse,
    RequestDetailsResponse,
)

from backend.app.services.request_api_dependencies import (
    RequestQueryDependencies,
    get_request_query_dependencies,
)

from backend.app.services.request_query_service import (
    list_my_requests,
    retrieve_request_details,
    QueryNotFoundError,
    QueryIntegrityError,
)


def map_query_error(
    exc: Exception,
) -> HTTPException:

    if isinstance(
        exc,
        HTTPException,
    ):

        return exc

    if isinstance(
        exc,
        QueryNotFoundError,
    ):

        return request_api_error(
            404,
            "RESOURCE_NOT_FOUND",
            "The requested resource was not found.",
        )

    if isinstance(
        exc,
        CreationForbiddenError,
    ):

        return request_api_error(
            403,
            "ACCESS_FORBIDDEN",
            "Access to this resource is forbidden.",
        )

    if isinstance(
        exc,
        (
            CreationDependencyError,
            sqlite3.OperationalError,
        ),
    ):

        return request_api_error(
            503,
            "DEPENDENCY_UNAVAILABLE",
            "A required retrieval dependency "
            "is unavailable.",
        )

    logger.error(
        "Unexpected request retrieval failure."
    )

    return request_api_error(
        500,
        "INTERNAL_ERROR",
        "The requested information "
        "could not be retrieved.",
    )


@router.get(
    "",
    response_model=MyRequestsResponse,
    summary="Retrieve my verification requests",
)
def get_my_requests_endpoint(
    authenticated_user_id: Annotated[
        str,
        Depends(get_authenticated_user_id),
    ],
    dependencies: Annotated[
        RequestQueryDependencies,
        Depends(get_request_query_dependencies),
    ],
) -> MyRequestsResponse:

    try:

        return list_my_requests(
            authenticated_user_id=(
                authenticated_user_id
            ),
            dependencies=dependencies,
        )

    except Exception as exc:

        raise map_query_error(exc) from exc


@router.get(
    "/{requestId}",
    response_model=RequestDetailsResponse,
    summary="Retrieve an authorised request",
)
def get_request_details_endpoint(
    requestId: RequestId,
    authenticated_user_id: Annotated[
        str,
        Depends(get_authenticated_user_id),
    ],
    dependencies: Annotated[
        RequestQueryDependencies,
        Depends(get_request_query_dependencies),
    ],
) -> RequestDetailsResponse:

    try:

        return retrieve_request_details(
            request_id=requestId,
            authenticated_user_id=(
                authenticated_user_id
            ),
            dependencies=dependencies,
        )

    except Exception as exc:

        raise map_query_error(exc) from exc


# --------------------------------------------------
# Waiting status and early corroboration endpoints
# --------------------------------------------------

from fastapi import Request as HTTPRequest

from backend.app.models.request_api import (
    WaitingStatusResponse,
    EarlyCorroborationResponse,
)

from backend.app.services.request_api_dependencies import (
    RequestStatusDependencies,
    get_request_status_dependencies,
)

from backend.app.services.request_status_service import (
    retrieve_waiting_status,
    submit_early_corroboration,
)

from backend.app.services.request_lifecycle_service import (
    LifecycleConflictError,
    LifecycleForbiddenError,
    LifecycleDependencyError,
    LifecycleNotFoundError,
)


def map_lifecycle_error(
    exc: Exception,
) -> HTTPException:

    if isinstance(
        exc,
        LifecycleConflictError,
    ):

        return request_api_error(
            409,
            "LIFECYCLE_CONFLICT",
            "The request lifecycle does not "
            "permit this operation.",
        )

    if isinstance(
        exc,
        LifecycleForbiddenError,
    ):

        return request_api_error(
            403,
            "CORROBORATION_FORBIDDEN",
            "The applicable policy does not "
            "permit this operation.",
        )

    if isinstance(
        exc,
        LifecycleDependencyError,
    ):

        return request_api_error(
            503,
            "DEPENDENCY_UNAVAILABLE",
            "An authoritative lifecycle "
            "dependency is unavailable.",
        )

    if isinstance(
        exc,
        LifecycleNotFoundError,
    ):

        return request_api_error(
            404,
            "RESOURCE_NOT_FOUND",
            "The requested resource was not found.",
        )

    return map_query_error(exc)


@router.get(
    "/{requestId}/status",
    response_model=WaitingStatusResponse,
    summary="Retrieve authoritative waiting status",
)
def get_waiting_status_endpoint(
    requestId: RequestId,
    authenticated_user_id: Annotated[
        str,
        Depends(get_authenticated_user_id),
    ],
    dependencies: Annotated[
        RequestStatusDependencies,
        Depends(get_request_status_dependencies),
    ],
) -> WaitingStatusResponse:

    try:

        return retrieve_waiting_status(
            request_id=requestId,
            authenticated_user_id=(
                authenticated_user_id
            ),
            dependencies=dependencies,
        )

    except Exception as exc:

        raise map_lifecycle_error(exc) from exc


@router.post(
    "/{requestId}/early-corroboration",
    response_model=EarlyCorroborationResponse,
    status_code=200,
    summary="Request early corroboration",
)
async def early_corroboration_endpoint(
    requestId: RequestId,
    http_request: HTTPRequest,
    authenticated_user_id: Annotated[
        str,
        Depends(get_authenticated_user_id),
    ],
    dependencies: Annotated[
        RequestStatusDependencies,
        Depends(get_request_status_dependencies),
    ],
) -> EarlyCorroborationResponse:

    from starlette.concurrency import (
        run_in_threadpool,
    )

    # This endpoint accepts no client-supplied
    # identity, timestamp or policy fields.

    body = await http_request.body()

    if body.strip():

        raise request_api_error(
            422,
            "UNEXPECTED_REQUEST_BODY",
            "Early corroboration does not "
            "accept a request body.",
        )

    try:

        return await run_in_threadpool(
            submit_early_corroboration,
            request_id=requestId,
            authenticated_user_id=(
                authenticated_user_id
            ),
            dependencies=dependencies,
        )

    except Exception as exc:

        raise map_lifecycle_error(exc) from exc
