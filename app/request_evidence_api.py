"""Authenticated requester-only evidence presentation endpoint."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.routing import APIRoute
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import (
    request_validation_exception_handler,
)
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.request_evidence_models import RequestEvidenceResponse
from starlette.concurrency import run_in_threadpool

from app.account_authentication import AccountAuthenticatedIdentity
from app.cardano_client import CardanoClient
from app.request_evidence_service import build_request_evidence

from request_management.app.services.authentication_compatibility import (
    get_authoritative_identity,
)
from request_management.app.services.request_api_dependencies import (
    RequestStatusDependencies,
    get_request_status_dependencies,
)
from request_management.app.services.request_query_service import (
    query_transaction,
)
from request_management.app.services.request_status_service import (
    load_owned_request,
)
from request_management.app.repositories.challenge_repository import (
    get_challenge_for_request,
)
from request_management.app.routers.requests import (
    RequestId,
    map_lifecycle_error,
)

class EvidenceNoStoreRoute(APIRoute):

    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request):
            try:
                response = await original(request)

            except StarletteHTTPException as exc:
                exc.headers = {
                    key: value
                    for key, value in (exc.headers or {}).items()
                    if key.lower() != "cache-control"
                }
                exc.headers["Cache-Control"] = "no-store"
                raise

            except RequestValidationError as exc:
                response = await request_validation_exception_handler(
                    request, exc
                )

            except Exception:
                raise HTTPException(
                    status_code=503,
                    detail="Verification evidence unavailable.",
                    headers={"Cache-Control": "no-store"},
                ) from None

            response.headers["Cache-Control"] = "no-store"
            return response

        return handler


router = APIRouter(
    prefix="/api/requests",
    route_class=EvidenceNoStoreRoute,
)


def get_evidence_receipt_lookup():
    return CardanoClient(timeout=10).get_receipt_by_request_id


@router.get(
    "/{requestId}/evidence",
    response_model=RequestEvidenceResponse,
    summary="Retrieve authoritative request verification evidence",
)
async def get_request_evidence_endpoint(
    requestId: RequestId,
    response: Response,
    identity: Annotated[
        object,
        Depends(get_authoritative_identity),
    ],
    dependencies: Annotated[
        RequestStatusDependencies,
        Depends(get_request_status_dependencies),
    ],
):
    response.headers["Cache-Control"] = "no-store"

    if (
        not isinstance(identity, AccountAuthenticatedIdentity)
        or identity.simulated is not False
    ):
        raise HTTPException(
            status_code=403,
            detail="Account verification access required.",
            headers={"Cache-Control": "no-store"},
        )

    evidence = await run_in_threadpool(
        _build_authorised_evidence,
        requestId,
        identity,
        dependencies,
    )

    if evidence.get("requestId") != requestId:
        raise HTTPException(
            status_code=503,
            detail="Verification evidence unavailable.",
            headers={"Cache-Control": "no-store"},
        )

    return RequestEvidenceResponse.model_validate(evidence)


def _build_authorised_evidence(
    requestId,
    identity,
    dependencies,
):
    return asyncio.run(
        _build_authorised_evidence_async(
            requestId,
            identity,
            dependencies,
        )
    )


async def _build_authorised_evidence_async(
    requestId,
    identity,
    dependencies,
):
    try:
        with query_transaction(
            dependencies.query_dependencies
        ) as connection:

            # Reuse the account query membership adapter,
            # which must revalidate the authenticated session.
            request = load_owned_request(
                request_id=requestId,
                authenticated_user_id=identity.user_id,
                dependencies=dependencies,
                connection=connection,
            )

            if request["circleId"] != identity.circle_id:
                raise HTTPException(
                    status_code=404,
                    detail="Request not found.",
                )

            challenge = get_challenge_for_request(
                requestId,
                connection=connection,
            )

            if challenge is None:
                raise HTTPException(
                    status_code=503,
                    detail="Verification evidence unavailable.",
                )

            return await build_request_evidence(
                request=request,
                challenge=challenge,
                connection=connection,
                receipt_lookup=lambda request_id: (
                    get_evidence_receipt_lookup()(request_id)
                ),
            )

    except HTTPException as exc:
        exc.headers = {
            **(exc.headers or {}),
            "Cache-Control": "no-store",
        }
        raise

    except Exception as exc:
        error = map_lifecycle_error(exc)
        error.headers = {
            **(error.headers or {}),
            "Cache-Control": "no-store",
        }
        raise error from exc
