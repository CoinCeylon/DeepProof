"""Authenticated Midnight endpoints.

Authentication must be supplied by the consolidated application.
No client-supplied identity or private witness is accepted.
"""

from contextlib import closing
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict

from person5.services.proof_generation import ProofGenerationError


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


def create_midnight_router(
    *,
    runtime,
    authenticate,
    memberships,
    devices,
    get_connection,
    now,
):
    if not callable(authenticate):
        raise RuntimeError(
            "Application authentication required"
        )

    router = APIRouter(
        prefix="/api/midnight",
        tags=["Midnight"],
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

                    if not devices.is_device_trusted_now(
                        principal.device_id,
                        connection=conn,
                    ):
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
            return runtime.proof_generation.generate(
                authenticated_user_id=principal.user_id,
                authenticated_device_id=principal.device_id,
                request_id=request_id,
                response=body.response,
            )

        except ProofGenerationError as exc:
            code = str(exc)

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
                "CREDENTIAL_UNAVAILABLE",
            }:
                raise error(409, code) from None

            raise error(
                503,
                "PROOF_GENERATION_UNAVAILABLE",
            ) from None

        except Exception:
            raise error(
                503,
                "PROOF_GENERATION_UNAVAILABLE",
            ) from None

    return router
