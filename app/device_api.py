"""Account-mode device onboarding and approval HTTP endpoints."""

from functools import wraps

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app import account_service as accounts
from app import browser_authentication as browser
from app import browser_device_recognition as recognition
from app import device_onboarding_service as onboarding
from app import device_approval_service as approvals
from app import account_identity_service as identity
from app import circle_device_trust as trust
from app import device_registry
from app import membership_service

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


class DeviceRegistrationRequest(StrictRequest):
    deviceName: str = Field(
        min_length=1,
        max_length=100,
    )

    deviceType: str = Field(
        min_length=1,
        max_length=20,
    )


class DeviceBindingRequest(StrictRequest):
    deviceId: str = Field(
        min_length=1,
        max_length=100,
    )

    deviceRecognitionCredential: str = Field(
        min_length=43,
        max_length=43,
    )


class DeviceApprovalDecisionRequest(StrictRequest):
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
            "Invalid device request.",
            422,
        ) from None


def _device_endpoint(function):
    @_account_endpoint
    @wraps(function)
    def wrapped(*args, **kwargs):
        try:
            return function(*args, **kwargs)

        except (
            trust.CircleDeviceTrustError,
            device_registry.DeviceRegistryError,
            membership_service.MembershipError,
        ):
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "DEPENDENCY_UNAVAILABLE",
                    "message": "Device service unavailable.",
                },
                headers={"Cache-Control": "no-store"},
            ) from None

    return wrapped


def create_device_router():
    router = APIRouter(
        prefix="/api",
        tags=["Account devices and approval"],
        route_class=AccountRoute,
    )

    limiter = AuthRateLimiter()

    @router.post(
        "/account/devices/register",
        status_code=201,
    )
    @_device_endpoint
    def register_device(
        payload: dict,
        request: Request,
        response: Response,
    ):
        limiter.check(
            ("device-register", _client_key(request)),
            limit=10,
            window=60,
        )

        body = _parse_body(
            DeviceRegistrationRequest,
            payload,
        )

        if browser.is_browser_request(request):
            return recognition.register_browser_device(
                request,
                response,
                device_name=body.deviceName,
                device_type=body.deviceType,
            )

        token = _bearer(request)

        return onboarding.register_account_device(
            token=token,
            device_name=body.deviceName,
            device_type=body.deviceType,
        )

    @router.post("/account/devices/bind")
    @_device_endpoint
    def bind_device(
        payload: dict,
        request: Request,
        response: Response,
    ):
        limiter.check(
            ("device-bind", _client_key(request)),
            limit=20,
            window=60,
        )

        if browser.is_browser_request(request):
            browser.require_browser_request(request)

            if payload != {}:
                raise accounts.AccountError(
                    "INVALID_INPUT",
                    "Browser binding requires an empty request body.",
                    422,
                )

            return recognition.bind_browser_device(
                request,
                response,
            )

        token = _bearer(request)

        body = _parse_body(
            DeviceBindingRequest,
            payload,
        )

        return onboarding.bind_existing_account_device(
            token=token,
            device_id=body.deviceId,
            device_credential=body.deviceRecognitionCredential,
        )

    @router.get("/account/devices")
    @_device_endpoint
    def list_devices(request: Request):
        return {
            "devices": onboarding.get_registered_account_devices(
                token=_bearer(request),
            )
        }

    @router.get("/account/identity")
    @_device_endpoint
    def get_identity(request: Request):
        return identity.resolve_account_identity(
            token=_bearer(request),
        )

    @router.post(
        "/account/devices/{deviceId}/compromise"
    )
    @_device_endpoint
    def report_compromise(
        deviceId: str,
        request: Request,
    ):
        limiter.check(
            ("device-compromise", _client_key(request)),
            limit=10,
            window=60,
        )

        return onboarding.report_account_device_compromised(
            token=_bearer(request),
            device_id=deviceId,
        )

    @router.post(
        "/circles/{circleId}/devices/approval-request"
    )
    @_device_endpoint
    def request_approval(
        circleId: str,
        request: Request,
    ):
        limiter.check(
            ("device-approval-request", _client_key(request)),
            limit=15,
            window=60,
        )

        return approvals.request_device_approval(
            token=_bearer(request),
            circle_id=circleId,
        )

    @router.post(
        "/circles/{circleId}/devices/initial-approval-request"
    )
    @_device_endpoint
    def request_initial_approval(
        circleId: str,
        request: Request,
    ):
        limiter.check(
            ("device-approval-request", _client_key(request)),
            limit=15,
            window=60,
        )

        return approvals.request_device_approval(
            token=_bearer(request),
            circle_id=circleId,
            first_request_only=True,
        )

    @router.post(
        "/circles/{circleId}/devices/{deviceId}/approval-decision"
    )
    @_device_endpoint
    def decide_approval(
        circleId: str,
        deviceId: str,
        payload: dict,
        request: Request,
    ):
        limiter.check(
            ("device-approval-decision", _client_key(request)),
            limit=30,
            window=60,
        )

        token = _bearer(request)

        body = _parse_body(
            DeviceApprovalDecisionRequest,
            payload,
        )

        return approvals.decide_device_approval(
            token=token,
            circle_id=circleId,
            device_id=deviceId,
            decision=body.decision,
            expected_updated_at=body.expectedUpdatedAt,
        )

    @router.get(
        "/circles/{circleId}/devices/pending-approvals"
    )
    @_device_endpoint
    def pending_device_approvals(
        circleId: str,
        request: Request,
    ):
        return approvals.list_pending_device_approvals(
            token=_bearer(request),
            circle_id=circleId,
        )

    return router
