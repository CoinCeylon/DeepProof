"""Authoritative account-mode authentication adapter.

Internal identity objects must never be serialized into
HTTP responses, receipts or application logs.

Account onboarding continues to use the existing
account-level authentication interfaces.
"""

import sqlite3

from dataclasses import dataclass, field

from fastapi import HTTPException, Request

from api.dependencies import AuthenticatedIdentity

from app import account_service as accounts
from app import account_identity_service as identity_service
from app import circle_device_trust
from app import device_registry
from app import membership_service


@dataclass(frozen=True)
class AccountAuthenticatedIdentity(AuthenticatedIdentity):
    circle_id: str | None
    member_id: str | None
    membership_status: str | None
    device_status: str
    circle_trust_status: str | None
    verification_access_granted: bool
    simulated: bool

    _session_reference: str = field(
        repr=False,
        compare=False,
    )


def _require_protected_identity(identity):
    if identity["deviceId"] is None:
        raise accounts.AccountError(
            "DEVICE_REQUIRED",
            "A registered device is required.",
            403,
        )

    if (
        identity["circleId"] is None
        or identity["memberId"] is None
        or identity["membershipStatus"] != "ACTIVE"
    ):
        raise accounts.AccountError(
            "ACTIVE_MEMBERSHIP_REQUIRED",
            "Active circle membership is required.",
            403,
        )

    if not identity["verificationAccessGranted"]:
        raise accounts.AccountError(
            "TRUSTED_DEVICE_REQUIRED",
            "A trusted circle device is required.",
            403,
        )


def _typed_identity(identity, session_reference):
    _require_protected_identity(identity)

    return AccountAuthenticatedIdentity(
        user_id=identity["userId"],
        device_id=identity["deviceId"],
        circle_id=identity["circleId"],
        member_id=identity["memberId"],
        membership_status=identity["membershipStatus"],
        device_status=identity["deviceStatus"],
        circle_trust_status=identity["circleTrustStatus"],
        verification_access_granted=(
            identity["verificationAccessGranted"]
        ),
        simulated=False,
        _session_reference=session_reference,
    )


def authenticate_account_token(
    *,
    token,
    connection=None,
) -> AccountAuthenticatedIdentity:
    """Authenticate an account for protected verification."""

    accounts._require_account_mode()

    session_reference = accounts._token_hash(token)

    with identity_service._read(connection) as conn:
        identity = identity_service._resolve_identity_by_hash(
            conn,
            session_reference,
        )

        return _typed_identity(
            identity,
            session_reference,
        )


def _bearer(request):
    value = request.headers.get("authorization", "")

    scheme, _, token = value.partition(" ")

    if (
        scheme.lower() != "bearer"
        or not token
        or len(token) > 256
        or any(c.isspace() for c in token)
    ):
        raise accounts.AccountError(
            "UNAUTHENTICATED",
            "Valid account session required.",
            401,
        )

    return token


class AccountAuthenticationService:
    """Shared HTTP authentication adapter for account mode."""

    def authenticate(
        self,
        request: Request,
    ) -> AccountAuthenticatedIdentity:

        try:
            return authenticate_account_token(
                token=_bearer(request),
            )

        except accounts.AccountError as exc:
            headers = {
                "Cache-Control": "no-store",
            }

            if exc.status_code == 401:
                headers["WWW-Authenticate"] = "Bearer"

            raise HTTPException(
                status_code=exc.status_code,
                detail={
                    "code": exc.code,
                    "message": str(exc),
                },
                headers=headers,
            ) from None

        except (
            sqlite3.Error,
            circle_device_trust.CircleDeviceTrustError,
            device_registry.DeviceRegistryError,
            membership_service.MembershipError,
        ):
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "DEPENDENCY_UNAVAILABLE",
                    "message": (
                        "Authoritative authentication "
                        "is unavailable."
                    ),
                },
                headers={
                    "Cache-Control": "no-store",
                },
            ) from None


def revalidate_authenticated_identity(
    *,
    identity: AccountAuthenticatedIdentity,
    circle_id: str,
    connection,
) -> AccountAuthenticatedIdentity:
    """Revalidate an authenticated account inside a caller transaction.

    The caller must hold an active BEGIN IMMEDIATE transaction
    for protected acceptance or other authoritative writes.

    The identity must originate from request_management authentication,
    never from a client-supplied identity object.

    This function does not commit, roll back or close
    the caller-owned connection.
    """

    accounts._require_account_mode()

    if connection is None or not connection.in_transaction:
        raise ValueError(
            "Active caller-owned transaction required."
        )

    if (
        not isinstance(identity, AccountAuthenticatedIdentity)
        or identity.simulated is not False
    ):
        raise accounts.AccountError(
            "UNAUTHENTICATED",
            "Authoritative account identity required.",
            401,
        )

    if (
        not isinstance(circle_id, str)
        or not circle_id.strip()
    ):
        raise accounts.AccountError(
            "INVALID_CIRCLE",
            "A valid circle is required.",
            422,
        )

    if identity.circle_id != circle_id:
        raise accounts.AccountError(
            "ACTIVE_MEMBERSHIP_REQUIRED",
            "Active membership in this circle is required.",
            403,
        )

    current = identity_service._resolve_identity_by_hash(
        connection,
        identity._session_reference,
    )

    refreshed = _typed_identity(
        current,
        identity._session_reference,
    )

    if (
        refreshed.user_id != identity.user_id
        or refreshed.device_id != identity.device_id
        or refreshed.member_id != identity.member_id
        or refreshed.circle_id != circle_id
    ):
        raise accounts.AccountError(
            "IDENTITY_BINDING_CHANGED",
            "Authenticated identity association has changed.",
            403,
        )

    return refreshed
