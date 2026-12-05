import logging
import sqlite3

from app.device_signing import SigningUnavailable
from app.historical_trust_service import (
    HistoricalTrustNotGranted,
    HistoricalTrustError,
)
from app.account_service import AccountError
from fastapi import HTTPException
from app.device_registry import (
    DeviceRegistryError,
    UnknownDeviceError,
    TrustHistoryUnavailable,
)

from app.membership_service import (
    MembershipError,
    MembershipHistoryUnavailable,
)


logger = logging.getLogger(__name__)


ERROR_STATUS = {

    # 400 - Invalid request or evidence
    "INVALID_REQUEST": 400,
    "INVALID_SIGNATURE": 400,
    "REQUEST_HASH_MISMATCH": 400,
    "INVALID_RECEIVED_TIME": 400,
    "INVALID_TIMESTAMP_ORDER": 400,
    "INVALID_POLICY_VERSION": 400,
    "REQUEST_CONTEXT_MISMATCH": 400,
    "CHALLENGE_CONTEXT_MISMATCH": 400,
    "REQUEST_CHALLENGE_MISMATCH": 400,
    "INVALID_SUBMITTED_TIME": 400,
    "REQUEST_CHALLENGE_TIME_MISMATCH": 400,
    "INVALID_CHALLENGE_WINDOW": 400,
    "MEMBERSHIP_CONTEXT_MISMATCH": 403,
    "CHALLENGE_NOT_AVAILABLE": 409,
    "INVALID_REQUEST_STATUS": 409,
    "DEPENDENCY_UNAVAILABLE": 503,

    # 401 - Authentication
    "UNAUTHENTICATED": 401,

    # 403 - Access and eligibility
    "ACCESS_DENIED": 403,
    "UNAUTHORISED_SENDER": 403,
    "DEVICE_NOT_TRUSTED": 403,
    "DEVICE_SUSPENDED": 403,
    "NOT_EXPECTED_SENDER": 403,
    "NOT_A_MEMBER": 403,
    "WRONG_CIRCLE": 403,
    "MEMBER_NOT_ACTIVE": 403,
    "IS_REQUESTER": 403,
    "IS_EXPECTED_SENDER": 403,
    "NOT_DESIGNATED": 403,
    "NO_TRUSTED_DEVICE": 403,
    "MEMBERSHIP_NOT_FOUND": 403,
    "PROOF_INVALID": 403,
    "PROOF_WRONG_CONTEXT": 403,

    # 404 - Missing resources
    "REQUEST_NOT_FOUND": 404,
    "CHALLENGE_NOT_FOUND": 404,
    "DEVICE_NOT_FOUND": 404,

    # 409 - Lifecycle conflicts
    "REQUEST_CANCELLED": 409,
    "DECISION_ALREADY_RECORDED": 409,
    "DECISION_ALREADY_ACCEPTED": 409,
    "DECISION_ALREADY_EXISTS": 409,
    "CHALLENGE_ALREADY_USED": 409,
    "CHALLENGE_NOT_AVAILABLE": 409,
    "INVALID_REQUEST_STATUS": 409,
    "DUPLICATE_MEMBER": 409,
    "CORROBORATION_LOCKED": 409,

    # 410 - Expiry
    "CHALLENGE_EXPIRED": 410,
    "REQUEST_EXPIRED": 410,

    # 503 - Dependencies unavailable
    "DEPENDENCY_UNAVAILABLE": 503,
    "VERIFIER_UNAVAILABLE": 503,
    "INTEGRATION_PENDING": 503,
    "POLICY_NOT_FOUND": 503,
}


def convert_service_error(
    error: Exception,
) -> HTTPException:

    if isinstance(error, HTTPException):
        return error

    if isinstance(error, AccountError):
        headers = {"Cache-Control": "no-store"}
        if error.status_code == 401:
            headers["WWW-Authenticate"] = "Bearer"
        return HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": str(error)},
            headers=headers,
        )

    if isinstance(error, HistoricalTrustNotGranted):
        return HTTPException(
            status_code=403,
            detail={
                "code": "DEVICE_NOT_TRUSTED",
                "message": "Authoritative historical trust was not granted",
            },
        )

    if isinstance(error, HistoricalTrustError):
        return HTTPException(
            status_code=503,
            detail={
                "code": "DEPENDENCY_UNAVAILABLE",
                "message": "Authoritative historical trust is unavailable",
            },
        )

    if isinstance(error, SigningUnavailable):

        logger.error(
            "Authoritative signing service unavailable"
        )

        return HTTPException(
            status_code=503,
            detail={
                "code": "DEPENDENCY_UNAVAILABLE",
                "message": "Device signing is unavailable",
            },
        )

    # Unknown authoritative device.
    if isinstance(error, UnknownDeviceError):
        return HTTPException(
            status_code=404,
            detail={
                "code": "DEVICE_NOT_FOUND",
                "message": "Registered device not found",
            },
       )

    # Historical trust information is unavailable.
    if isinstance(error, TrustHistoryUnavailable):
        return HTTPException(
            status_code=503,
            detail={
                "code": "DEPENDENCY_UNAVAILABLE",
                "message": "Device trust history is unavailable",
            },
       )

    # Other authoritative device registry failures.
    if isinstance(error, DeviceRegistryError):
        logger.error("Authoritative device registry failure")

        return HTTPException(
            status_code=503,
            detail={
                "code": "DEPENDENCY_UNAVAILABLE",
                "message": "Device registry is unavailable",
            },
       )

    # Historical membership information is unavailable.
    if isinstance(error, MembershipHistoryUnavailable):
        return HTTPException(
            status_code=503,
            detail={
                "code": "DEPENDENCY_UNAVAILABLE",
                "message": "Membership history is unavailable",
            },
        )

    # Other authoritative membership service failures.
    if isinstance(error, MembershipError):
        logger.error("Authoritative membership service failure")

        return HTTPException(
            status_code=503,
            detail={
                "code": "DEPENDENCY_UNAVAILABLE",
                "message": "Membership service is unavailable",
            },
        )

    if isinstance(error, sqlite3.OperationalError):

        logger.error(
            "Database operation unavailable"
        )

        return HTTPException(
            status_code=503,
            detail={
                "code": "DEPENDENCY_UNAVAILABLE",
                "message": (
                    "A required service is unavailable"
                ),
            },
        )

    code = getattr(
        error,
        "reason_code",
        None,
    )

    if code is None:

        code = getattr(
            error,
            "code",
            None,
        )

    if hasattr(code, "value"):
        code = code.value

    if code is None and isinstance(
        error,
        ValueError,
    ):
        code = str(error)

    if (
        not isinstance(code, str)
        or code not in ERROR_STATUS
    ):

        logger.error(
            "Unhandled decision service failure"
        )

        return HTTPException(
            status_code=500,
            detail={
                "code": "INTERNAL_ERROR",
                "message": (
                    "Unable to process request"
                ),
            },
        )

    return HTTPException(
        status_code=ERROR_STATUS[code],
        detail={
            "code": code,
            "message": code.replace(
                "_", " "
            ).capitalize(),
        },
    )