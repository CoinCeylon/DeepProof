import sqlite3

from decisions.identity_service import IdentityService
from decisions.identity_verification import (
    verify_authoritative_device,
)
from decisions.validation import DecisionValidationException

from shared.schemas import (
    DecisionError,
    SignedDecisionPayload,
)


def sign_sender_decision(
    *,
    identity_service: IdentityService,
    authenticated_user_id: str,
    device_id: str,
    circle_id: str,
    signed_payload: dict,
    connection: sqlite3.Connection,
) -> str:
    """
    Sign a server-constructed direct sender decision
    using Person 1's authoritative signing service.

    The caller must establish request ownership,
    challenge binding and policy eligibility. The circle_id must
    come from the validated authoritative request.
    """

    if not connection.in_transaction:
        raise RuntimeError(
            "An active shared transaction is required"
        )

    SignedDecisionPayload.model_validate(
        signed_payload
    )

    # Require an authenticated identity.
    if (
        not isinstance(authenticated_user_id, str)
        or not authenticated_user_id.strip()
    ):
        raise DecisionValidationException(
            DecisionError.UNAUTHENTICATED
        )

    # Only the expected sender may directly respond.
    if (
        authenticated_user_id
        != signed_payload["expectedSenderId"]
    ):
        raise DecisionValidationException(
            DecisionError.UNAUTHORISED_SENDER
        )

    # Ensure the signing device matches the payload.
    if device_id != signed_payload["deviceId"]:
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # Check current authoritative device trust.
    if identity_service.is_circle_device_trusted_now(
        device_id=device_id,
        circle_id=circle_id,
        connection=connection,
    ) is not True:

        raise DecisionValidationException(
            DecisionError.DEVICE_NOT_TRUSTED
        )

    # Delegate private key operations to Person 1.
    try:

        signature = identity_service.sign_as_device(
            authenticated_user_id=authenticated_user_id,
            device_id=device_id,
            circle_id=circle_id,
            payload=signed_payload,
            connection=connection,
        )

    except PermissionError as error:

        raise ValueError("ACCESS_DENIED") from error

    # Reject invalid signing service responses.
    if not isinstance(signature, str) or not signature:
        raise DecisionValidationException(
            DecisionError.INVALID_SIGNATURE
        )

    # Independently verify the returned signature.
    verify_authoritative_device(
        identity_service=identity_service,
        signed_payload=signed_payload,
        signature_b64=signature,
        circle_id=circle_id,
        connection=connection,
    )

    return signature
