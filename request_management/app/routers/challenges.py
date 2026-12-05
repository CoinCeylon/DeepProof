"""DeepProof - Challenge Retrieval Router."""

from typing import Annotated

from fastapi import APIRouter, Depends

from request_management.app.models.challenge import ChallengeId

from request_management.app.models.request_api import (
    ChallengeInboxResponse,
    ChallengeDetailsResponse,
)

from request_management.app.services.request_api_dependencies import (
    RequestQueryDependencies,
    get_authenticated_user_id,
    get_authenticated_device_id,
    get_request_query_dependencies,
)

from request_management.app.services.request_query_service import (
    list_pending_challenges,
    retrieve_challenge_details,
)

from request_management.app.routers.requests import (
    map_query_error,
)


router = APIRouter(
    prefix="/api/challenges",
    tags=["Challenges"],
)


# Register the static inbox route before
# the dynamic challenge identifier route.

@router.get(
    "/inbox",
    response_model=ChallengeInboxResponse,
    summary="Retrieve actionable direct challenges",
)
def get_challenge_inbox_endpoint(
    authenticated_user_id: Annotated[
        str,
        Depends(get_authenticated_user_id),
    ],
    authenticated_device_id: Annotated[
        str,
        Depends(get_authenticated_device_id),
    ],
    dependencies: Annotated[
        RequestQueryDependencies,
        Depends(get_request_query_dependencies),
    ],
) -> ChallengeInboxResponse:

    try:

        return list_pending_challenges(
            authenticated_user_id=(
                authenticated_user_id
            ),
            authenticated_device_id=(
                authenticated_device_id
            ),
            dependencies=dependencies,
        )

    except Exception as exc:

        raise map_query_error(exc) from exc


@router.get(
    "/{challengeId}",
    response_model=ChallengeDetailsResponse,
    summary="Retrieve an authorised challenge",
)
def get_challenge_details_endpoint(
    challengeId: ChallengeId,
    authenticated_user_id: Annotated[
        str,
        Depends(get_authenticated_user_id),
    ],
    authenticated_device_id: Annotated[
        str,
        Depends(get_authenticated_device_id),
    ],
    dependencies: Annotated[
        RequestQueryDependencies,
        Depends(get_request_query_dependencies),
    ],
) -> ChallengeDetailsResponse:

    try:

        return retrieve_challenge_details(
            challenge_id=challengeId,
            authenticated_user_id=(
                authenticated_user_id
            ),
            authenticated_device_id=(
                authenticated_device_id
            ),
            dependencies=dependencies,
        )

    except Exception as exc:

        raise map_query_error(exc) from exc
