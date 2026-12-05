"""Authoritative account-session validation for request creation."""

import sqlite3

from app import account_service
from app import circle_device_trust
from app import device_registry
from app import membership_service

from app.account_authentication import (
    AccountAuthenticatedIdentity,
    revalidate_authenticated_identity,
)

from request_management.app.services.request_creation_dependencies import (
    CreationForbiddenError,
    CreationDependencyError,
)


def build_request_creation_session_validator(*, identity):

    if (
        not isinstance(identity, AccountAuthenticatedIdentity)
        or identity.simulated is not False
    ):
        raise CreationForbiddenError(
            "Authoritative account identity required."
        )

    def validate_session(
        *,
        circle_id,
        authenticated_user_id,
        connection,
    ):

        if connection is None or not connection.in_transaction:
            raise CreationDependencyError(
                "Active creation transaction required."
            )

        if connection.execute(
            "PRAGMA query_only"
        ).fetchone()[0] != 0:
            raise CreationDependencyError(
                "Writable creation transaction required."
            )

        if (
            authenticated_user_id != identity.user_id
            or circle_id != identity.circle_id
        ):
            raise CreationForbiddenError(
                "Authenticated identity binding mismatch."
            )

        try:
            current = revalidate_authenticated_identity(
                identity=identity,
                circle_id=circle_id,
                connection=connection,
            )

        except account_service.AccountError as exc:

            if exc.status_code in (401, 403):
                raise CreationForbiddenError(
                    "Account session is no longer authorised."
                ) from None

            raise CreationDependencyError(
                "Account session validation unavailable."
            ) from None

        except (
            sqlite3.Error,
            circle_device_trust.CircleDeviceTrustError,
            device_registry.DeviceRegistryError,
            membership_service.MembershipError,
        ):
            raise CreationDependencyError(
                "Authoritative identity validation unavailable."
            ) from None

        if not isinstance(
            current,
            AccountAuthenticatedIdentity,
        ):
            raise CreationDependencyError(
                "Malformed authoritative identity."
            )

        if (
            current.simulated is not False
            or current.user_id != identity.user_id
            or current.device_id != identity.device_id
            or current.member_id != identity.member_id
            or current.circle_id != circle_id
            or current.membership_status != "ACTIVE"
            or current.device_status != "ACTIVE"
            or current.circle_trust_status != "TRUSTED"
            or current.verification_access_granted is not True
            or current._session_reference != identity._session_reference
        ):
            raise CreationForbiddenError(
                "Account verification access denied."
            )

        if not connection.in_transaction:
            raise CreationDependencyError(
                "Creation transaction terminated unexpectedly."
            )

    return validate_session
