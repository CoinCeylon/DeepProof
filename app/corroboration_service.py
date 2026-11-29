
"""DeepProof corroboration acceptance service."""
import base64

from app.membership_service import get_membership_at

from app.device_registry import (
    DeviceRegistryError,
    get_device_public_key,
    is_device_trusted_at,
)

from shared.signatures import verify_signature
import re

from app.clock import now, format_timestamp
from app.device_signing import sign_as_device
import sqlite3

from datetime import datetime, timezone
from typing import Any, Protocol
from app.membership_service import get_circle_member

from app.device_registry import (
    device_belongs_to_user,
    is_device_trusted_now,
)

from app.corroboration_store import (
    has_accepted_corroboration,
)

TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class CorroborationError(Exception):
    """Base corroboration service error."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class CorroborationDependencyError(RuntimeError):
    """An authoritative dependency is unavailable or inconsistent."""


class LifecycleStatusProvider(Protocol):
    """Contract for Person 2's authoritative lifecycle service."""

    def __call__(
        self,
        *,
        request_id: str,
        connection: sqlite3.Connection,
    ) -> dict[str, Any]:
        ...


def parse_timestamp(value: str) -> datetime:
    """Validate the required UTC timestamp representation."""

    if not isinstance(value, str):
        raise ValueError("Timestamp must be a string")

    parsed = datetime.strptime(value, TIMESTAMP_FORMAT)

    if parsed.strftime(TIMESTAMP_FORMAT) != value:
        raise ValueError("Invalid UTC timestamp format")

    return parsed.replace(tzinfo=timezone.utc)


def require_corroboration_available(
    *,
    request_id: str,
    lifecycle_provider: LifecycleStatusProvider,
    connection: sqlite3.Connection,
) -> dict[str, Any]:
    """
    Require authoritative corroboration availability.

    Lifecycle calculations remain owned by Person 2.
    This function enforces the returned availability
    inside the caller's acceptance transaction.
    """

    if not connection.in_transaction:
        raise RuntimeError(
            "An active transaction is required"
        )

    status = lifecycle_provider(
        request_id=request_id,
        connection=connection,
    )

    required_fields = {
        "requestId",
        "requestStatus",
        "challengeState",
        "serverTime",
        "expiresAt",
        "corroborationAvailableAt",
        "corroborationAvailable",
        "earlyCorroborationRequestedAt",
        "policyVersion",
    }

    if (
        not isinstance(status, dict)
        or not required_fields.issubset(status)
    ):
        raise CorroborationDependencyError(
            "Incomplete authoritative lifecycle status"
        )

    if status["requestId"] != request_id:
        raise CorroborationDependencyError(
            "Lifecycle request identity mismatch"
        )

    if type(status["corroborationAvailable"]) is not bool:
        raise CorroborationDependencyError(
            "Invalid lifecycle availability value"
        )

    try:
        current_time = parse_timestamp(
            status["serverTime"]
        )

        expires_at = parse_timestamp(
            status["expiresAt"]
        )

        unlock_at = parse_timestamp(
            status["corroborationAvailableAt"]
        )

    except (ValueError, TypeError) as exc:
        raise CorroborationDependencyError(
            "Invalid authoritative lifecycle timestamps"
        ) from exc

    if unlock_at >= expires_at:
        raise CorroborationDependencyError(
            "Unlock time must precede expiry"
        )

    if current_time >= expires_at:
        raise CorroborationError(
            "REQUEST_EXPIRED",
            "The request deadline has been reached",
        )

    if (
        status["requestStatus"] != "delivered"
        or status["challengeState"] != "issued"
    ):
        raise CorroborationError(
            "REQUEST_NOT_ACTIVE",
            "The request or challenge is no longer active",
        )

    if current_time < unlock_at:
        raise CorroborationError(
            "CORROBORATION_LOCKED",
            "Corroboration is not available yet",
        )

    if not status["corroborationAvailable"]:
        raise CorroborationError(
            "CORROBORATION_UNAVAILABLE",
            "Authoritative lifecycle refused corroboration",
        )

    return status

def require_eligible_corroborator(
    *,
    request_context: dict[str, Any],
    authenticated_user_id: str,
    authenticated_device_id: str,
    connection: sqlite3.Connection,
) -> dict[str, Any]:
    """
    Validate preliminary corroborator eligibility using
    authoritative membership and device information.

    This does not replace Midnight policy verification.
    """

    if not connection.in_transaction:
        raise RuntimeError(
            "An active transaction is required"
        )

    required_fields = {
        "requestId",
        "circleId",
        "requesterId",
        "expectedSenderId",
    }

    if (
        not isinstance(request_context, dict)
        or not required_fields.issubset(request_context)
    ):
        raise CorroborationDependencyError(
            "Incomplete authoritative request context"
        )

    if any(
        not isinstance(request_context[field], str)
        or not request_context[field].strip()
        for field in required_fields
    ):
        raise CorroborationDependencyError(
            "Invalid authoritative request identifiers"
        )

    if (
        not isinstance(authenticated_user_id, str)
        or not authenticated_user_id.strip()
        or not isinstance(authenticated_device_id, str)
        or not authenticated_device_id.strip()
    ):
        raise CorroborationError(
            "AUTHENTICATION_REQUIRED",
            "Authenticated user and device are required",
        )

    # Requesters and expected senders cannot corroborate
    # their own verification request.

    if authenticated_user_id in (
        request_context["requesterId"],
        request_context["expectedSenderId"],
    ):
        raise CorroborationError(
            "CORROBORATOR_EXCLUDED",
            "Requester or expected sender cannot corroborate",
        )

    # Retrieve authoritative membership from Person 1.

    member = get_circle_member(
        circle_id=request_context["circleId"],
        user_id=authenticated_user_id,
        connection=connection,
    )

    if member is None:
        raise CorroborationError(
            "NOT_CIRCLE_MEMBER",
            "User is not a member of the request circle",
        )

    if (
        member["circleId"] != request_context["circleId"]
        or member["userId"] != authenticated_user_id
    ):
        raise CorroborationDependencyError(
            "Authoritative membership identity mismatch"
        )

    if member["status"] != "ACTIVE":
        raise CorroborationError(
            "MEMBERSHIP_NOT_ACTIVE",
            "Corroborator membership is not active",
        )

    if "CORROBORATOR" not in member["roles"]:
        raise CorroborationError(
            "CORROBORATOR_ROLE_REQUIRED",
            "The corroborator role is required",
        )

    if (
        "CORROBORATE_REQUEST"
        not in member["permissions"]
    ):
        raise CorroborationError(
            "CORROBORATION_PERMISSION_REQUIRED",
            "Corroboration permission is required",
        )

    # Validate authenticated device ownership.

    if not device_belongs_to_user(
        device_id=authenticated_device_id,
        user_id=authenticated_user_id,
        connection=connection,
    ):
        raise CorroborationError(
            "DEVICE_OWNERSHIP_MISMATCH",
            "Device does not belong to the authenticated user",
        )

    # Validate current device trust.

    if not is_device_trusted_now(
        device_id=authenticated_device_id,
        connection=connection,
    ):
        raise CorroborationError(
            "DEVICE_NOT_TRUSTED",
            "The authenticated device is not trusted",
        )

    # Prevent repeated responses by the same member,
    # including responses submitted from another device.

    if has_accepted_corroboration(
        request_id=request_context["requestId"],
        corroborator_member_id=member["memberId"],
        connection=connection,
    ):
        raise CorroborationError(
            "DUPLICATE_CORROBORATION",
            "Member has already corroborated this request",
        )

    return member



def build_corroboration_payload(
    *,
    request_context: dict[str, Any],
    challenge_context: dict[str, Any],
    corroborator_member_id: str,
    device_id: str,
    response: str,
    signed_at: str,
) -> dict[str, Any]:
    """Construct the exact signed corroboration payload."""

    if response not in (
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    ):
        raise CorroborationError(
            "INVALID_CORROBORATION_RESPONSE",
            "Unsupported corroboration response",
        )

    request_fields = {
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
        "policyVersion",
    }

    challenge_fields = {
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
        "challengeId",
        "challengeCommitment",
        "expiresAt",
    }

    if (
        not isinstance(request_context, dict)
        or not request_fields.issubset(request_context)
        or not isinstance(challenge_context, dict)
        or not challenge_fields.issubset(challenge_context)
    ):
        raise CorroborationDependencyError(
            "Incomplete request or challenge context"
        )

    # Ensure the challenge belongs to this exact request.

    for field in (
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
    ):
        if request_context[field] != challenge_context[field]:
            raise CorroborationDependencyError(
                f"Request and challenge mismatch: {field}"
            )

    payload = {
        "version": 1,
        "requestId": request_context["requestId"],
        "requestHash": request_context["requestHash"],
        "requesterId": request_context["requesterId"],
        "expectedSenderId": request_context["expectedSenderId"],
        "corroboratorId": corroborator_member_id,
        "deviceId": device_id,
        "decision": "CORROBORATED",
        "response": response,
        "challengeId": challenge_context["challengeId"],
        "challengeCommitment":
            challenge_context["challengeCommitment"],
        "policyVersion": request_context["policyVersion"],
        "expiresAt": challenge_context["expiresAt"],
        "signedAt": signed_at,
    }

    # Validate required identifiers.

    for field in (
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
        "corroboratorId",
        "deviceId",
        "challengeId",
        "challengeCommitment",
        "expiresAt",
        "signedAt",
    ):
        value = payload[field]

        if not isinstance(value, str) or not value.strip():
            raise CorroborationDependencyError(
                f"Invalid payload field: {field}"
            )

    uuid_pattern = (
        r"[0-9a-f]{8}-[0-9a-f]{4}-"
        r"[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    )

    if not re.fullmatch(
        r"req_" + uuid_pattern,
        payload["requestId"],
    ):
        raise CorroborationDependencyError(
            "Invalid request identifier"
        )

    if not re.fullmatch(
        r"ch_" + uuid_pattern,
        payload["challengeId"],
    ):
        raise CorroborationDependencyError(
            "Invalid challenge identifier"
        )

    for field in (
        "requestHash",
        "challengeCommitment",
    ):
        if not re.fullmatch(
            r"[0-9a-f]{64}",
            payload[field],
        ):
            raise CorroborationDependencyError(
                f"Invalid SHA-256 value: {field}"
            )

    policy_version = payload["policyVersion"]

    if (
        type(policy_version) is not int
        or not 1 <= policy_version <= 9007199254740991
    ):
        raise CorroborationDependencyError(
            "Invalid policy version"
        )

    try:
        signed_time = parse_timestamp(payload["signedAt"])
        expiry_time = parse_timestamp(payload["expiresAt"])
    except ValueError as exc:
        raise CorroborationDependencyError(
            "Invalid payload timestamps"
        ) from exc

    if signed_time >= expiry_time:
        raise CorroborationError(
            "REQUEST_EXPIRED",
            "Cannot sign an expired corroboration",
        )

    return payload

def sign_validated_corroboration(
    *,
    request_context: dict[str, Any],
    challenge_context: dict[str, Any],
    authenticated_user_id: str,
    authenticated_device_id: str,
    response: str,
    lifecycle_provider: LifecycleStatusProvider,
    connection: sqlite3.Connection,
) -> dict[str, Any]:
    """
    Internal Phase 1 simulated signing helper.

    The calling workflow must resolve the trusted session,
    load authoritative request and challenge records,
    and perform required action and policy validation.

    Signing alone does not constitute evidence acceptance.
    Never expose this as a generic signing endpoint.
    """

    if not connection.in_transaction:
        raise RuntimeError(
            "An active transaction is required"
        )

    lifecycle = require_corroboration_available(
        request_id=request_context["requestId"],
        lifecycle_provider=lifecycle_provider,
        connection=connection,
    )

    member = require_eligible_corroborator(
        request_context=request_context,
        authenticated_user_id=authenticated_user_id,
        authenticated_device_id=authenticated_device_id,
        connection=connection,
    )

    if (
        lifecycle["policyVersion"]
        != request_context["policyVersion"]
        or lifecycle["expiresAt"]
        != challenge_context["expiresAt"]
    ):
        raise CorroborationDependencyError(
            "Lifecycle and request context mismatch"
        )

    signed_at = format_timestamp(now())

    if parse_timestamp(signed_at) < parse_timestamp(
        lifecycle["corroborationAvailableAt"]
    ):
        raise CorroborationError(
            "CORROBORATION_LOCKED",
            "Corroboration is not available yet",
        )

    payload = build_corroboration_payload(
        request_context=request_context,
        challenge_context=challenge_context,
        corroborator_member_id=member["memberId"],
        device_id=authenticated_device_id,
        response=response,
        signed_at=signed_at,
    )

    signature = sign_as_device(
        authenticated_user_id=authenticated_user_id,
        device_id=authenticated_device_id,
        circle_id=request_context["circleId"],
        payload=payload,
        connection=connection,
    )

    return {
        "signedPayload": payload,
        "signature": signature,
    }



def verify_corroboration_submission(
    *,
    signed_payload: dict[str, Any],
    signature: str,
    request_context: dict[str, Any],
    challenge_context: dict[str, Any],
    authenticated_user_id: str,
    authenticated_device_id: str,
    received_at: str,
    lifecycle_provider: LifecycleStatusProvider,
    connection: sqlite3.Connection,
) -> dict[str, Any]:
    """
    Verify signed corroboration evidence against authoritative
    request, challenge, identity and lifecycle information.

    Successful verification does not constitute acceptance.
    Midnight policy verification is still required.
    """

    if not connection.in_transaction:
        raise RuntimeError(
            "An active transaction is required"
        )

    required_fields = {
        "version",
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
        "corroboratorId",
        "deviceId",
        "decision",
        "response",
        "challengeId",
        "challengeCommitment",
        "policyVersion",
        "expiresAt",
        "signedAt",
    }

    if (
        not isinstance(signed_payload, dict)
        or set(signed_payload) != required_fields
    ):
        raise CorroborationError(
            "INVALID_SIGNED_PAYLOAD",
            "Incorrect signed corroboration fields",
        )

    if (
        type(signed_payload["version"]) is not int
        or signed_payload["version"] != 1
        or type(signed_payload["policyVersion"]) is not int
    ):
        raise CorroborationError(
            "INVALID_SIGNED_PAYLOAD",
            "Invalid protocol or policy version",
        )

    for field in required_fields - {
        "version", "policyVersion"
    }:
        if (
            not isinstance(signed_payload[field], str)
            or not signed_payload[field].strip()
        ):
            raise CorroborationError(
                "INVALID_SIGNED_PAYLOAD",
                f"Invalid signed field: {field}",
            )

    # Revalidate authoritative lifecycle availability.

    lifecycle = require_corroboration_available(
        request_id=request_context["requestId"],
        lifecycle_provider=lifecycle_provider,
        connection=connection,
    )

    # Resolve the authenticated circle membership.

    member = require_eligible_corroborator(
        request_context=request_context,
        authenticated_user_id=authenticated_user_id,
        authenticated_device_id=authenticated_device_id,
        connection=connection,
    )

    if (
        lifecycle["policyVersion"]
        != request_context["policyVersion"]
        or lifecycle["expiresAt"]
        != challenge_context["expiresAt"]
    ):
        raise CorroborationDependencyError(
            "Lifecycle and request context mismatch"
        )

    # Validate signed and backend-recorded timestamps.

    try:
        signed_time = parse_timestamp(
            signed_payload["signedAt"]
        )

        received_time = parse_timestamp(received_at)

        current_time = parse_timestamp(
            lifecycle["serverTime"]
        )

        unlock_time = parse_timestamp(
            lifecycle["corroborationAvailableAt"]
        )

        expiry_time = parse_timestamp(
            lifecycle["expiresAt"]
        )

    except (ValueError, TypeError) as exc:
        raise CorroborationError(
            "INVALID_CORROBORATION_TIMESTAMP",
            "Invalid corroboration timestamps",
        ) from exc

    if not (
        unlock_time
        <= signed_time
        <= received_time
        <= current_time
        < expiry_time
    ):
        raise CorroborationError(
            "INVALID_CORROBORATION_TIMESTAMP",
            "Invalid corroboration timestamp ordering",
        )

    # Reconstruct the expected payload using authoritative data.

    expected_payload = build_corroboration_payload(
        request_context=request_context,
        challenge_context=challenge_context,
        corroborator_member_id=member["memberId"],
        device_id=authenticated_device_id,
        response=signed_payload["response"],
        signed_at=signed_payload["signedAt"],
    )

    # Reject changes to any signed field.

    if signed_payload != expected_payload:
        raise CorroborationError(
            "CORROBORATION_BINDING_MISMATCH",
            "Signed payload does not match authoritative context",
        )

    # Require canonical Base64 encoding of a 64-byte signature.

    if not isinstance(signature, str):
        raise CorroborationError(
            "INVALID_SIGNATURE",
            "Signature must be a Base64 string",
        )

    try:
        signature_bytes = base64.b64decode(
            signature,
            validate=True,
        )

    except (ValueError, TypeError) as exc:
        raise CorroborationError(
            "INVALID_SIGNATURE",
            "Invalid Base64 signature",
        ) from exc

    if (
        len(signature_bytes) != 64
        or base64.b64encode(
            signature_bytes
        ).decode("ascii") != signature
    ):
        raise CorroborationError(
            "INVALID_SIGNATURE",
            "Invalid Ed25519 signature representation",
        )


    # Retrieve the authoritative registered public key.

    try:
        public_key = get_device_public_key(
            device_id=authenticated_device_id,
            connection=connection,
        )

    except (DeviceRegistryError, ValueError) as exc:
        raise CorroborationError(
            "DEVICE_PUBLIC_KEY_UNAVAILABLE",
            "Registered device public key is unavailable or invalid",
        ) from exc

    if public_key is None:
        raise CorroborationError(
            "DEVICE_PUBLIC_KEY_UNAVAILABLE",
            "Registered device public key was not found",
        )


    # Verify the original signed payload.

    if not verify_signature(
        payload=signed_payload,
        signature_b64=signature,
        public_key=public_key,
    ):
        raise CorroborationError(
            "INVALID_SIGNATURE",
            "Ed25519 signature verification failed",
        )

    # Check historical device trust at signing time.

    if not is_device_trusted_at(
        device_id=authenticated_device_id,
        checked_at=signed_time,
        connection=connection,
    ):
        raise CorroborationError(
            "DEVICE_NOT_TRUSTED_WHEN_SIGNED",
            "Device was not trusted at signing time",
        )

    # Check historical circle membership at signing time.

    historical_member = get_membership_at(
        circle_id=request_context["circleId"],
        user_id=authenticated_user_id,
        checked_at=signed_time,
        connection=connection,
    )

    if (
        historical_member is None
        or historical_member["memberId"]
        != member["memberId"]
        or historical_member["status"] != "ACTIVE"
        or "CORROBORATOR"
        not in historical_member["roles"]
        or "CORROBORATE_REQUEST"
        not in historical_member["permissions"]
    ):
        raise CorroborationError(
            "MEMBERSHIP_NOT_ELIGIBLE_WHEN_SIGNED",
            "Historical membership eligibility check failed",
        )

    return {
        "signedPayload": dict(signed_payload),
        "signature": signature,
        "corroboratorMemberId": member["memberId"],
        "receivedAt": received_at,
        "verified": True,
    }
