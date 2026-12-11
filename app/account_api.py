"""HTTP endpoints for password-based account authentication."""

import sqlite3

from functools import wraps

from argon2.exceptions import Argon2Error
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app import account_service as accounts
from app import browser_authentication as browser
from app import circle_device_trust
from app import device_registry
from app import membership_service
from app.auth_rate_limit import AuthRateLimiter


class RegisterRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    fullName: str = Field(max_length=120)
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)
    confirmPassword: str = Field(max_length=256)


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class ProfileRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    fullName: str = Field(max_length=120)


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    currentPassword: str = Field(max_length=256)
    newPassword: str = Field(max_length=256)
    confirmPassword: str = Field(max_length=256)


def _bearer(request):
    if browser.is_browser_request(request):
        return browser.read_browser_session(request)

    value = request.headers.get("authorization", "")

    scheme, _, token = value.partition(" ")

    if (
        scheme.lower() != "bearer"
        or not token
        or len(token) > 256
        or any(character.isspace() for character in token)
    ):
        raise accounts.AccountError(
            "UNAUTHENTICATED",
            "Valid account session required.",
            401,
        )

    return token


def _client_key(request):
    if request.client is None:
        return "unknown"

    return request.client.host


def _account_endpoint(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        try:
            return function(*args, **kwargs)

        except accounts.AccountError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={
                    "code": exc.code,
                    "message": str(exc),
                },
                headers={"Cache-Control": "no-store"},
            ) from None

        except (
            sqlite3.Error,
            Argon2Error,
            circle_device_trust.CircleDeviceTrustError,
            device_registry.DeviceRegistryError,
            membership_service.MembershipError,
        ):
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "DEPENDENCY_UNAVAILABLE",
                    "message": "Account service unavailable.",
                },
                headers={"Cache-Control": "no-store"},
            ) from None

    return wrapped


MAX_ACCOUNT_BODY_BYTES = 16384


class AccountRoute(APIRoute):
    """Limit account request bodies and sanitize validation errors."""

    def get_route_handler(self):
        original_handler = super().get_route_handler()

        async def protected_handler(request):
            if request.method in ("POST", "PATCH"):
                body = bytearray()

                async for chunk in request.stream():
                    if len(body) + len(chunk) > MAX_ACCOUNT_BODY_BYTES:
                        return JSONResponse(
                            status_code=413,
                            content={
                                "detail": {
                                    "code": "REQUEST_TOO_LARGE",
                                    "message": "Account request is too large.",
                                }
                            },
                            headers={"Cache-Control": "no-store"},
                        )

                    body.extend(chunk)

                delivered = False
                original_receive = request.receive

                async def receive():
                    nonlocal delivered

                    if delivered:
                        return await original_receive()

                    delivered = True

                    return {
                        "type": "http.request",
                        "body": bytes(body),
                        "more_body": False,
                    }

                request = Request(
                    request.scope,
                    receive=receive,
                )

            try:
                response = await original_handler(request)

            except RequestValidationError:
                response = JSONResponse(
                    status_code=422,
                    content={
                        "detail": {
                            "code": "INVALID_INPUT",
                            "message": "Invalid account request.",
                        }
                    },
                )

            response.headers["Cache-Control"] = "no-store"

            return response

        return protected_handler


def create_account_router():
    router = APIRouter(
        prefix="/api/auth",
        tags=["Account authentication"],
        route_class=AccountRoute,
    )

    limiter = AuthRateLimiter()

    def parse_body(model, payload):
        try:
            return model.model_validate(payload)
        except ValidationError:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "INVALID_INPUT",
                    "message": "Invalid account request.",
                },
                headers={"Cache-Control": "no-store"},
            ) from None

    @router.post("/register", status_code=201)
    @_account_endpoint
    def register(
        payload: dict,
        request: Request,
        response: Response,
    ):
        response.headers["Cache-Control"] = "no-store"

        limiter.check(
            ("register", _client_key(request)),
            limit=10,
            window=60,
        )

        if browser.is_browser_request(request):
            browser.require_browser_request(request)

        body = parse_body(RegisterRequest, payload)

        return accounts.register_account(
            full_name=body.fullName,
            email=body.email,
            password=body.password,
            confirm_password=body.confirmPassword,
        )

    @router.post("/login")
    @_account_endpoint
    def login(
        payload: dict,
        request: Request,
        response: Response,
    ):
        response.headers["Cache-Control"] = "no-store"

        limiter.check(
            ("login", _client_key(request)),
            limit=15,
            window=60,
        )

        body = parse_body(LoginRequest, payload)

        limiter.check(
            ("login-account", body.email.strip().lower()),
            limit=5,
            window=60,
        )

        browser_mode = browser.is_browser_request(request)

        if browser_mode:
            browser.require_browser_request(request)

        result = accounts.login_account(
            email=body.email,
            password=body.password,
        )

        if not browser_mode:
            return result

        token = result["accessToken"]

        try:
            identity = browser.issue_authoritative_session(
                request,
                response,
                token,
            )
        except Exception:
            accounts.logout_account(token)
            raise

        from app import browser_device_recognition

        return {
            **identity,
            "deviceRecognitionAvailable": (
                browser_device_recognition.recognition_available(
                    request,
                    identity["userId"],
                )
            ),
        }

    @router.get("/session")
    @_account_endpoint
    def session(
        request: Request,
        response: Response,
    ):
        response.headers["Cache-Control"] = "no-store"

        if browser.is_browser_request(request):
            from app import browser_device_recognition

            identity = browser.restore_browser_session(
                request
            )

            return {
                **identity,
                "deviceRecognitionAvailable": (
                    browser_device_recognition.recognition_available(
                        request,
                        identity["userId"],
                    )
                ),
            }

        return accounts.get_account_session(
            _bearer(request)
        )

    @router.delete("/session")
    @_account_endpoint
    def logout(
        request: Request,
        response: Response,
    ):
        response.headers["Cache-Control"] = "no-store"

        if browser.is_browser_request(request):
            return browser.logout_browser_session(
                request, response
            )

        return accounts.logout_account(
            _bearer(request)
        )

    @router.patch("/profile")
    @_account_endpoint
    def profile(
        payload: dict,
        request: Request,
        response: Response,
    ):
        response.headers["Cache-Control"] = "no-store"

        body = parse_body(ProfileRequest, payload)

        return accounts.update_account_profile(
            token=_bearer(request),
            full_name=body.fullName,
        )

    @router.post("/change-password")
    @_account_endpoint
    def change_password(
        payload: dict,
        request: Request,
        response: Response,
    ):
        response.headers["Cache-Control"] = "no-store"

        limiter.check(
            ("change-password", _client_key(request)),
            limit=10,
            window=60,
        )

        body = parse_body(
            ChangePasswordRequest,
            payload,
        )

        result = accounts.change_account_password(
            token=_bearer(request),
            current_password=body.currentPassword,
            new_password=body.newPassword,
            confirm_password=body.confirmPassword,
        )

        if browser.is_browser_request(request):
            browser.clear_session_cookie(
                response,
                secure=browser.browser_secure(),
            )

        return result

    return router
