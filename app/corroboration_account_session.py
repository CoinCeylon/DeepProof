"""Bind corroboration to an actual authenticated P1 account session."""

import sqlite3

from app import account_service as accounts
from app import corroboration_service as service

from app.account_authentication import (
    AccountAuthenticatedIdentity,
    revalidate_authenticated_identity,
)

from request_management.app.repositories.request_repository import get_request


def build_account_session_validator(
    *,
    identity,
    request_id,
):
    """Create a request-bound transactional session validator.

    Identity must originate from authoritative backend authentication.
    The request circle is resolved from persisted request data.
    No transaction ownership is transferred.
    """

    if (
        not isinstance(identity, AccountAuthenticatedIdentity)
        or identity.simulated is not False
    ):
        raise service.CorroborationError(
            "UNAUTHENTICATED",
            "Authoritative account session required",
        )

    if (
        type(request_id) is not str
        or not request_id
        or request_id != request_id.strip()
    ):
        raise service.CorroborationError(
            "INVALID_REQUEST",
            "Invalid request identifier",
        )

    def validate_session(
        *,
        connection,
        authenticated_user_id,
        authenticated_device_id,
    ):
        if (
            not isinstance(connection, sqlite3.Connection)
            or not connection.in_transaction
        ):
            raise service.CorroborationDependencyError(
                "Active session transaction required"
            )

        if (
            authenticated_user_id != identity.user_id
            or authenticated_device_id != identity.device_id
        ):
            return False

        circle_id = identity.circle_id

        if type(circle_id) is not str or not circle_id:
            return False

        try:
            refreshed = revalidate_authenticated_identity(
                identity=identity,
                circle_id=circle_id,
                connection=connection,
            )

        except accounts.AccountError as exc:
            if exc.status_code == 401:
                return False

            if exc.status_code == 403:
                raise service.CorroborationError(
                    "ACCESS_DENIED",
                    "Account verification access denied",
                ) from None

            raise service.CorroborationDependencyError(
                "Authoritative account validation unavailable"
            ) from exc

        if not connection.in_transaction:
            raise service.CorroborationDependencyError(
                "Account validation ended caller transaction"
            )

        if not isinstance(
            refreshed,
            AccountAuthenticatedIdentity,
        ):
            raise service.CorroborationDependencyError(
                "Invalid refreshed account identity"
            )

        session_valid = (
            refreshed.simulated is False
            and refreshed.user_id == identity.user_id
            and refreshed.device_id == identity.device_id
            and refreshed.member_id == identity.member_id
            and refreshed.circle_id == circle_id
            and refreshed.membership_status == "ACTIVE"
            and refreshed.device_status == "ACTIVE"
            and refreshed.circle_trust_status == "TRUSTED"
            and refreshed.verification_access_granted is True
            and refreshed._session_reference
                == identity._session_reference
        )

        if session_valid is not True:
            return False

        request = get_request(
            request_id,
            connection=connection,
        )

        if request is None:
            raise service.CorroborationError(
                "REQUEST_NOT_FOUND",
                "Request not found",
            )

        if isinstance(request, dict):
            circle_id = request.get("circleId")
        else:
            circle_id = getattr(request, "circleId", None)

        if (
            type(circle_id) is not str
            or not circle_id
        ):
            raise service.CorroborationDependencyError(
                "Authoritative request circle unavailable"
            )

        if circle_id != identity.circle_id:
            raise service.CorroborationError(
                "ACCESS_DENIED",
                "Request circle access denied",
            )

        return True

    return validate_session
