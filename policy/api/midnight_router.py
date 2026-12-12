"""Authenticated Midnight endpoints.

Authentication must be supplied by the consolidated application.
No client-supplied identity or private witness is accepted.
"""

from contextlib import closing
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from fastapi.routing import APIRoute
from fastapi.exceptions import RequestValidationError
from starlette.responses import JSONResponse

from policy.services.proof_generation import ProofGenerationError


class GenerateProofBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    response: Literal[
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    ]


def error(status, code):
    return HTTPException(
        status_code=status,
        detail={"code": code},
        headers={"Cache-Control": "no-store"},
    )


class MidnightRoute(APIRoute):
    """Prevent validation errors from exposing submitted input."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def protected_handler(request):
            try:
                response = await handler(request)

            except RequestValidationError:
                response = JSONResponse(
                    status_code=422,
                    content={
                        "detail": {
                            "code": "INVALID_REQUEST"
                        }
                    },
                )

            except HTTPException as exc:
                headers = dict(exc.headers or {})
                headers["Cache-Control"] = "no-store"

                raise HTTPException(
                    status_code=exc.status_code,
                    detail=exc.detail,
                    headers=headers,
                ) from None

            response.headers["Cache-Control"] = "no-store"
            return response

        return protected_handler


def create_midnight_router(
    *,
    runtime,
    authenticate,
    memberships,
    devices,
    get_connection,
    now,
    validate_session=None,
):
    if not callable(authenticate):
        raise RuntimeError(
            "Application authentication required"
        )

    router = APIRouter(
        prefix="/api/midnight",
        tags=["Midnight"],
        route_class=MidnightRoute,
    )

    def identity(request):
        result = authenticate(request)

        for value in (
            result.user_id,
            result.device_id,
        ):
            if not isinstance(value, str) or not value.strip():
                raise error(401, "UNAUTHENTICATED")

        return result

    @router.get("/credentials/{circle_id}/status")
    def credential_status(
        circle_id: str,
        request: Request,
        response: Response,
    ):
        principal = identity(request)

        response.headers["Cache-Control"] = "no-store"

        try:
            with closing(get_connection()) as conn:
                if not conn.in_transaction:
                    conn.execute("BEGIN")

                try:
                    if validate_session is not None:
                        validate_session(
                            principal=principal,
                            circle_id=circle_id,
                            connection=conn,
                        )

                    member = memberships.get_circle_member(
                        circle_id,
                        principal.user_id,
                        connection=conn,
                    )

                    if (
                        member is None
                        or member["userId"] != principal.user_id
                        or member["circleId"] != circle_id
                        or member["status"] != "ACTIVE"
                    ):
                        raise error(
                            403,
                            "MEMBERSHIP_INELIGIBLE",
                        )

                    if not devices.device_belongs_to_user(
                        principal.device_id,
                        principal.user_id,
                        connection=conn,
                    ):
                        raise error(
                            403,
                            "DEVICE_INELIGIBLE",
                        )

                    if devices.is_circle_device_trusted_now(
                        device_id=principal.device_id,
                        circle_id=circle_id,
                        connection=conn,
                    ) is not True:
                        raise error(
                            403,
                            "DEVICE_INELIGIBLE",
                        )

                    return runtime.credential_status.get_status(
                        connection=conn,
                        member_id=member["memberId"],
                        checked_at=now(),
                    )

                finally:
                    if conn.in_transaction:
                        conn.rollback()

        except HTTPException:
            raise

        except ProofGenerationError as exc:
            code = str(exc)

            if code == "UNAUTHENTICATED":
                raise HTTPException(
                    status_code=401,
                    detail={"code": code},
                    headers={
                        "Cache-Control": "no-store",
                        "WWW-Authenticate": "Bearer",
                    },
                ) from None

            if code == "ACCESS_DENIED":
                raise error(403, code) from None

            raise error(503, "DEPENDENCY_UNAVAILABLE") from None

        except Exception:
            raise error(
                503,
                "DEPENDENCY_UNAVAILABLE",
            ) from None

    @router.post("/requests/{request_id}/proof")
    def generate_proof(
        request_id: str,
        body: GenerateProofBody,
        request: Request,
        response: Response,
    ):
        principal = identity(request)

        response.headers["Cache-Control"] = "no-store"

        try:
            options = {}

            if validate_session is not None:
                def session_validator(*, connection, circle_id):
                    validate_session(
                        principal=principal,
                        circle_id=circle_id,
                        connection=connection,
                    )

                options["session_validator"] = session_validator

            return runtime.proof_generation.generate(
                authenticated_user_id=principal.user_id,
                authenticated_device_id=principal.device_id,
                request_id=request_id,
                response=body.response,
                **options,
            )

        except ProofGenerationError as exc:
            code = str(exc)

            if code == "UNAUTHENTICATED":
                raise HTTPException(
                    status_code=401,
                    detail={"code": code},
                    headers={
                        "Cache-Control": "no-store",
                        "WWW-Authenticate": "Bearer",
                    },
                ) from None

            if code == "ACCESS_DENIED":
                raise error(403, code) from None

            if code == "PROVER_BUSY":
                raise error(429, code) from None

            if code in {
                "MEMBERSHIP_INELIGIBLE",
                "DEVICE_INELIGIBLE",
                "CORROBORATION_INELIGIBLE",
                "REQUEST_UNAVAILABLE",
            }:
                raise error(
                    403,
                    "CORROBORATION_INELIGIBLE",
                ) from None

            if code in {
                "REQUEST_EXPIRED",
                "CONTEXT_CHANGED",
                "PROOF_CONTEXT_CHANGED",
                "CREDENTIAL_UNAVAILABLE",
            }:
                raise error(409, code) from None

            raise error(
                503,
                "PROOF_GENERATION_UNAVAILABLE",
            ) from None

        except HTTPException:
            raise

        except Exception:
            raise error(
                503,
                "PROOF_GENERATION_UNAVAILABLE",
            ) from None

    def evaluate_corroboration(
        *,
        request_id,
        body,
        request,
        readiness,
    ):
        principal = identity(request)

        if not callable(validate_session):
            raise error(503, "DEPENDENCY_UNAVAILABLE")

        def session_validator(*, connection, circle_id):
            validate_session(
                principal=principal,
                circle_id=circle_id,
                connection=connection,
            )

        try:
            service = runtime.proof_generation

            operation = (
                service.check_readiness
                if readiness
                else service.check_policy_eligibility
            )

            result = operation(
                authenticated_user_id=principal.user_id,
                authenticated_device_id=principal.device_id,
                request_id=request_id,
                response=body.response,
                session_validator=session_validator,
            )

            if result is not True:
                raise error(503, "DEPENDENCY_UNAVAILABLE")

            if readiness:
                return {"ready": True}

            return {"eligible": True}

        except ProofGenerationError as exc:
            code = str(exc)

            if code == "UNAUTHENTICATED":
                raise HTTPException(
                    status_code=401,
                    detail={"code": "UNAUTHENTICATED"},
                    headers={
                        "Cache-Control": "no-store",
                        "WWW-Authenticate": "Bearer",
                    },
                ) from None

            if code in {
                "ACCESS_DENIED",
                "MEMBERSHIP_INELIGIBLE",
                "DEVICE_INELIGIBLE",
                "CORROBORATION_INELIGIBLE",
                "REQUEST_UNAVAILABLE",
                "REQUEST_EXPIRED",
                "REQUEST_CANCELLED",
                "DECISION_ALREADY_ACCEPTED",
                "DEVICE_UNTRUSTED",
            }:
                raise error(
                    403,
                    "CORROBORATION_INELIGIBLE",
                ) from None

            if readiness and code in {
                "CREDENTIAL_UNAVAILABLE",
                "CREDENTIAL_MISSING",
            }:
                raise error(
                    409,
                    "CREDENTIAL_UNAVAILABLE",
                ) from None

            raise error(
                503,
                "DEPENDENCY_UNAVAILABLE",
            ) from None

        except HTTPException:
            raise

        except Exception:
            raise error(
                503,
                "DEPENDENCY_UNAVAILABLE",
            ) from None

    @router.post("/requests/{request_id}/eligibility")
    def corroboration_eligibility(
        request_id: str,
        body: GenerateProofBody,
        request: Request,
    ):
        return evaluate_corroboration(
            request_id=request_id,
            body=body,
            request=request,
            readiness=False,
        )

    @router.post("/requests/{request_id}/readiness")
    def corroboration_readiness(
        request_id: str,
        body: GenerateProofBody,
        request: Request,
    ):
        return evaluate_corroboration(
            request_id=request_id,
            body=body,
            request=request,
            readiness=True,
        )

    return router
