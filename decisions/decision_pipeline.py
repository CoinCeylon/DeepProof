from datetime import datetime, timezone
import re
import sqlite3

from decisions.identity_service import IdentityService

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PublicKey,
)

from pydantic import ValidationError

from decisions.validation import DecisionValidationException
from decisions.integrity import verify_request_integrity
from decisions.challenge import verify_challenge_binding
from decisions.device_trust import verify_device_trust_at_signing

from shared.schemas import DecisionError, SignedDecisionPayload
from shared.signatures import verify_signature


def parse_utc_timestamp(value: str) -> datetime:
    """
    Parse a strict UTC timestamp:
    YYYY-MM-DDTHH:mm:ssZ
    """

    if not isinstance(value, str):
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    if not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T"
        r"[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
        value,
    ):
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    try:
        parsed = datetime.strptime(
            value,
            "%Y-%m-%dT%H:%M:%SZ",
        )

        return parsed.replace(tzinfo=timezone.utc)

    except ValueError:
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )


def validate_signed_decision(
    *,
    request: dict,
    challenge: dict,
    device: dict,
    request_details: dict,
    signed_payload: dict,
    signature_b64: str,
    public_key: Ed25519PublicKey,
    current_user_id: str,
    current_time: datetime,
    identity_service: IdentityService | None = None,
    connection: sqlite3.Connection | None = None,
) -> bool:
    """
    Validate a signed direct decision without saving it.

    Security assumptions:
    - Request, request details, challenge and device
      are retrieved from trusted backend storage.
    - The challenge commitment is obtained from the
      authoritative stored challenge.
    - current_user_id comes from authenticated identity.
    - public_key belongs to the registered device.
    - current_time comes from Person 1's shared clock.
    - policyVersion belongs to the original locked request.

    Independent raw challenge-code possession is not
    required under the agreed Phase 1 implementation.

    Policy eligibility, acceptance timestamps, atomic
    persistence and finalisation are handled separately.
    """

    # 1. Validate signed payload structure.
    if not isinstance(signed_payload, dict):
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    try:
        validated_payload = SignedDecisionPayload.model_validate(
            signed_payload
        )

    except ValidationError:
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # 2. Validate authenticated sender.
    if current_user_id != request.get("expectedSenderId"):
        raise DecisionValidationException(
            DecisionError.UNAUTHORISED_SENDER
        )

    if device.get("ownerId") != current_user_id:
        raise DecisionValidationException(
            DecisionError.UNAUTHORISED_SENDER
        )

    # 3. Validate device identity and current eligibility.
    if (
        validated_payload.deviceId != device.get("deviceId")
    ):
        raise DecisionValidationException(
            DecisionError.UNAUTHORISED_SENDER
        )

    if device.get("status") != "ACTIVE":
        raise DecisionValidationException(
            DecisionError.DEVICE_NOT_TRUSTED
        )

    # 4. Validate challenge state.
    challenge_state = challenge.get("state")

    if challenge_state == "used":
        raise DecisionValidationException(
            DecisionError.CHALLENGE_ALREADY_USED
        )

    if challenge_state == "expired":
        raise DecisionValidationException(
            DecisionError.CHALLENGE_EXPIRED
        )

    if challenge_state != "issued":
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # 5. Validate trusted server time.
    if (
        not isinstance(current_time, datetime)
        or current_time.tzinfo is None
        or current_time.utcoffset() is None
    ):
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    server_now = current_time.astimezone(timezone.utc)

    issued_at = parse_utc_timestamp(
        challenge.get("issuedAt")
    )

    expires_at = parse_utc_timestamp(
        challenge.get("expiresAt")
    )

    signed_at = parse_utc_timestamp(
        validated_payload.signedAt
    )

    if (
        expires_at <= issued_at
        or server_now >= expires_at
        or server_now < issued_at
        or signed_at < issued_at
        or signed_at >= expires_at
        or signed_at > server_now
    ):
        raise DecisionValidationException(
            DecisionError.CHALLENGE_EXPIRED
        )

    # 6. Reject an existing direct decision.
    if request.get("acceptedDecision") is not None:
        raise DecisionValidationException(
            DecisionError.DECISION_ALREADY_ACCEPTED
        )

    # 7. Verify immutable request integrity.
    verify_request_integrity(
        request_details,
        request.get("requestHash"),
    )

    # 8. Verify authoritative policy version binding.
    request_policy_version = request.get("policyVersion")

    canonical_policy_version = request_details.get(
        "policyVersion"
    )

    if (
        type(request_policy_version) is not int
        or request_policy_version < 1
        or request_policy_version > 9007199254740991
    ):
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # The request record must match the verified
    # canonical request's original policy version.
    if request_policy_version != canonical_policy_version:
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # The signed policy version must match the original
    # authoritative request policy version.
    if validated_payload.policyVersion != request_policy_version:
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # 9. Verify consistency between request metadata
    # and the verified immutable request details.
    for field in (
        "requestId",
        "requesterId",
        "expectedSenderId",
    ):
        if request.get(field) != request_details.get(field):
            raise DecisionValidationException(
                DecisionError.INVALID_REQUEST
            )

    # Validate circle binding when authoritative
    # request metadata includes the circle ID.
    if "circleId" in request:

        if request["circleId"] != request_details.get(
            "circleId"
        ):
            raise DecisionValidationException(
                DecisionError.INVALID_REQUEST
            )
    # 10. Verify request/challenge binding and commitment.
    # No original raw challenge code is required.
    verify_challenge_binding(
        request=request,
        challenge=challenge,
        signed_payload=signed_payload,
    )

    # 11. Verify historical device trust at signedAt.
    if identity_service is not None:

        if connection is None or not connection.in_transaction:
            raise RuntimeError(
                "An active shared transaction is required"
            )

        circle_id = request.get("circleId")

        if not isinstance(circle_id, str) or not circle_id.strip():
            raise DecisionValidationException(
                DecisionError.INVALID_REQUEST
            )

        if identity_service.is_circle_device_trusted_at(
            device_id=validated_payload.deviceId,
            circle_id=circle_id,
            checked_at=signed_at,
            connection=connection,
        ) is not True:

            raise DecisionValidationException(
                DecisionError.DEVICE_NOT_TRUSTED
            )
    else:
        # Provisional implementation for standalone tests only.
        verify_device_trust_at_signing(
            device,
            signed_at,
        )

    # 12. Verify Ed25519 signature over the original
    # signed payload's RFC 8785 canonical bytes.
    if not verify_signature(
        signed_payload,
        signature_b64,
        public_key,
    ):
        raise DecisionValidationException(
            DecisionError.INVALID_SIGNATURE
        )

    return True