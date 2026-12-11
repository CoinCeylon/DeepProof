"""Authenticated, read-only corroboration retrieval endpoints."""

from fastapi import APIRouter, HTTPException, Request, Response

from app import database, clock, membership_service
from app.account_authentication import AccountAuthenticatedIdentity
from app.corroboration_query_service import CorroborationQueryService
from app.midnight_account_session import validate_midnight_session

from policy.services.eligibility_service import (
    authorize_corroboration_retrieval,
)
from policy.services.proof_generation import ProofGenerationError

from request_management.app.repositories import request_repository
from request_management.app.services.request_context_service import (
    AuthoritativeRequestContextService,
)


def build_corroboration_query_service():
    contexts = AuthoritativeRequestContextService(
        database.get_connection
    )

    return CorroborationQueryService(
        get_connection=database.get_connection,
        now=clock.now,
        get_request=request_repository.get_request,
        get_request_context=contexts.get_request_context,
        memberships=membership_service,
        authorize=authorize_corroboration_retrieval,
        validate_session=validate_midnight_session,
    )


def _error(status, code):
    headers = {"Cache-Control": "no-store"}

    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"

    return HTTPException(
        status_code=status,
        detail={"code": code},
        headers=headers,
    )


def create_corroboration_query_router(
    *,
    authenticate,
    service=None,
):
    if not callable(authenticate):
        raise TypeError("Account authentication required")

    if service is None:
        service = build_corroboration_query_service()

    router = APIRouter(prefix="/api/corroboration")

    def execute(request, operation):
        try:
            principal = authenticate(request)

            if (
                not isinstance(
                    principal,
                    AccountAuthenticatedIdentity,
                )
                or principal.simulated is not False
            ):
                raise _error(401, "UNAUTHENTICATED")

            return operation(principal)

        except HTTPException as exc:
            if exc.status_code == 401:
                raise _error(
                    401, "UNAUTHENTICATED"
                ) from None

            if exc.status_code == 403:
                raise _error(
                    403, "CORROBORATION_INELIGIBLE"
                ) from None

            raise _error(
                503, "DEPENDENCY_UNAVAILABLE"
            ) from None

        except ProofGenerationError as exc:
            code = getattr(exc, "code", str(exc))

            if code == "UNAUTHENTICATED":
                raise _error(
                    401, "UNAUTHENTICATED"
                ) from None

            if code in (
                "ACCESS_DENIED",
                "CORROBORATION_INELIGIBLE",
                "MEMBERSHIP_INELIGIBLE",
                "DEVICE_INELIGIBLE",
                "DEVICE_UNTRUSTED",
                "REQUEST_UNAVAILABLE",
                "REQUEST_EXPIRED",
                "REQUEST_CANCELLED",
                "DECISION_ALREADY_ACCEPTED",
            ):
                raise _error(
                    403, "CORROBORATION_INELIGIBLE"
                ) from None

            raise _error(
                503, "DEPENDENCY_UNAVAILABLE"
            ) from None

        except Exception:
            raise _error(
                503, "DEPENDENCY_UNAVAILABLE"
            ) from None

    @router.get("/opportunities")
    def opportunities(
        request: Request,
        response: Response,
    ):
        response.headers["Cache-Control"] = "no-store"

        return execute(
            request,
            lambda principal: {
                "opportunities": service.list_opportunities(
                    principal
                )
            },
        )

    @router.get("/requests/{request_id}/review")
    def review(
        request_id: str,
        request: Request,
        response: Response,
    ):
        response.headers["Cache-Control"] = "no-store"

        return execute(
            request,
            lambda principal: service.retrieve_review(
                principal,
                request_id,
            ),
        )

    @router.get("/completed")
    def completed(
        request: Request,
        response: Response,
    ):
        response.headers["Cache-Control"] = "no-store"

        return execute(
            request,
            lambda principal: {
                "completed": service.list_completed(
                    principal
                )
            },
        )

    return router
