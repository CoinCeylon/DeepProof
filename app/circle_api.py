"""Account-mode circle onboarding HTTP endpoints."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app import account_service as accounts
from app import circle_onboarding_service as circles
from app import onboarding_completion_service as completion

from app.account_api import (
    AccountRoute,
    _account_endpoint,
    _bearer,
    _client_key,
)

from app.auth_rate_limit import AuthRateLimiter


class StrictRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )


class CircleCreationRequest(StrictRequest):
    circleName: str = Field(
        min_length=1,
        max_length=100,
    )


    description: str | None = Field(
        default=None,
        max_length=circles.CIRCLE_DESCRIPTION_MAX_LENGTH,
    )


class InvitationAcceptanceRequest(StrictRequest):
    invitationCode: str = Field(
        min_length=43,
        max_length=43,
    )


class MembershipDecisionRequest(StrictRequest):
    decision: str = Field(
        min_length=1,
        max_length=10,
    )

    expectedUpdatedAt: str = Field(
        min_length=1,
        max_length=64,
    )


def _parse_body(model, payload):
    try:
        return model.model_validate(payload)

    except ValidationError:
        raise accounts.AccountError(
            "INVALID_INPUT",
            "Invalid circle request.",
            422,
        ) from None


def create_circle_router(*, hooks=None):
    router = APIRouter(
        prefix="/api",
        tags=["Account circle onboarding"],
        route_class=AccountRoute,
    )

    limiter = AuthRateLimiter()

    @router.post(
        "/circles",
        status_code=201,
    )
    @_account_endpoint
    def create_circle(
        payload: dict,
        request: Request,
    ):
        limiter.check(
            ("circle-create", _client_key(request)),
            limit=10,
            window=60,
        )

        token = _bearer(request)

        body = _parse_body(
            CircleCreationRequest,
            payload,
        )

        return circles.create_circle(
            token=token,
            circle_name=body.circleName,
            description=body.description,
            hooks=hooks,
        )

    @router.post(
        "/circles/{circleId}/invitations",
        status_code=201,
    )
    @_account_endpoint
    def create_invitation(
        circleId: str,
        request: Request,
    ):
        limiter.check(
            ("circle-invitation-create", _client_key(request)),
            limit=15,
            window=60,
        )

        return circles.create_circle_invitation(
            token=_bearer(request),
            circle_id=circleId,
        )

    @router.get(
        "/circles/{circleId}/invitations"
    )
    @_account_endpoint
    def list_invitations(
        circleId: str,
        request: Request,
    ):
        return circles.list_circle_invitations(
            token=_bearer(request),
            circle_id=circleId,
        )

    @router.post(
        "/circles/invitations/accept",
        status_code=201,
    )
    @_account_endpoint
    def accept_invitation(
        payload: dict,
        request: Request,
    ):
        limiter.check(
            ("circle-invitation-accept", _client_key(request)),
            limit=15,
            window=60,
        )

        token = _bearer(request)

        body = _parse_body(
            InvitationAcceptanceRequest,
            payload,
        )

        return circles.accept_circle_invitation(
            token=token,
            invitation_code=body.invitationCode,
        )

    @router.get("/account/onboarding-completion")
    @_account_endpoint
    def get_onboarding_completion(request: Request):
        return completion.get_completion(
            token=_bearer(request),
        )

    @router.post("/account/onboarding-completion")
    @_account_endpoint
    def complete_account_onboarding(request: Request):
        limiter.check(
            ("onboarding-completion", _client_key(request)),
            limit=30,
            window=60,
        )

        return completion.complete_onboarding(
            token=_bearer(request),
        )

    @router.get("/account/onboarding-status")
    @_account_endpoint
    def get_onboarding_status(
        request: Request,
    ):
        return circles.get_onboarding_status(
            token=_bearer(request),
        )

    @router.get(
        "/circles/{circleId}/membership-applications"
    )
    @_account_endpoint
    def list_membership_applications(
        circleId: str,
        request: Request,
    ):
        return circles.list_pending_membership_applications(
            token=_bearer(request),
            circle_id=circleId,
        )

    @router.post(
        "/circles/{circleId}/membership-applications/"
        "{applicationId}/decision"
    )
    @_account_endpoint
    def decide_membership_application(
        circleId: str,
        applicationId: str,
        payload: dict,
        request: Request,
    ):
        limiter.check(
            ("circle-membership-decision", _client_key(request)),
            limit=30,
            window=60,
        )

        token = _bearer(request)

        body = _parse_body(
            MembershipDecisionRequest,
            payload,
        )

        return circles.decide_membership_application(
            token=token,
            circle_id=circleId,
            application_id=applicationId,
            decision=body.decision,
            expected_updated_at=body.expectedUpdatedAt,
            hooks=hooks,
        )

    @router.get("/circles/{circleId}")
    @_account_endpoint
    def get_circle(
        circleId: str,
        request: Request,
    ):
        return circles.get_account_circle(
            token=_bearer(request),
            circle_id=circleId,
        )

    @router.get("/circles/{circleId}/policy")
    @_account_endpoint
    def get_circle_policy(
        circleId: str,
        request: Request,
    ):
        return circles.get_account_circle_policy(
            token=_bearer(request),
            circle_id=circleId,
        )

    return router
