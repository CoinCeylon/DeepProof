

"""DeepProof corroboration acceptance service."""

from copy import deepcopy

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

from typing import Any, Protocol, TYPE_CHECKING

from uuid import UUID



if TYPE_CHECKING:

    from policy.models.proof import MidnightProofSubmission

from app.membership_service import get_circle_member



from app.device_registry import (

    device_belongs_to_user,

    is_device_trusted_now,

)



from app.corroboration_store import (

    has_accepted_corroboration,

    save_accepted_corroboration,

    get_corroboration_by_policy_decision_id,

    DuplicateCorroborationError,

)

from decisions.decision_store import (

    has_accepted_sender_decision,

)

from app import database



from request_management.app.repositories.request_repository import (

    get_request,

    RequestIntegrityError,

)



from request_management.app.repositories.challenge_repository import (

    get_challenge_for_request,

    ChallengeBindingError,

)



from request_management.app.services.request_lifecycle_service import (

    get_waiting_timing_status,

    LifecycleIntegrityError,

    LifecycleDependencyError,

    LifecycleNotFoundError,

)



TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"





class CorroborationError(Exception):

    """Base corroboration service error."""



    def __init__(self, code: str, message: str):

        self.code = code

        super().__init__(message)





class CorroborationDependencyError(RuntimeError):

    """An authoritative dependency is unavailable or inconsistent."""



    code = "DEPENDENCY_UNAVAILABLE"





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

    # Cancellation is a terminal lifecycle state.

    if (

        status["requestStatus"] == "cancelled"

        or status["challengeState"] == "cancelled"

    ):

        if (

            status["requestStatus"] != "cancelled"

            or status["challengeState"] != "cancelled"

            or status["corroborationAvailable"]

        ):

            raise CorroborationDependencyError(

                "Inconsistent authoritative cancellation state"

            )



        raise CorroborationError(

            "REQUEST_CANCELLED",

            "The request has been cancelled",

        )



    # An accepted direct sender decision takes precedence

    # over any new corroboration submission.

    sender_decision_accepted = has_accepted_sender_decision(

        request_id=request_id,

        connection=connection,

    )



    if type(sender_decision_accepted) is not bool:

        raise CorroborationDependencyError(

            "Invalid authoritative sender decision status"

        )



    if sender_decision_accepted:

        raise CorroborationError(

            "DECISION_ALREADY_ACCEPTED",

            "A direct sender decision has already been accepted",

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

            "INVALID_REQUEST_STATUS",

            "The request or challenge is no longer active",

        )



    if current_time < unlock_at:

        raise CorroborationError(

            "CORROBORATION_LOCKED",

            "Corroboration is not available yet",

        )



    if not status["corroborationAvailable"]:

        raise CorroborationError(

            "ACCESS_DENIED",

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

            "UNAUTHENTICATED",

            "Authenticated user and device are required",

        )



    # Requesters and expected senders cannot corroborate

    # their own verification request.



    if authenticated_user_id in (

        request_context["requesterId"],

        request_context["expectedSenderId"],

    ):

        raise CorroborationError(

            "ACCESS_DENIED",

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

            "NOT_A_MEMBER",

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

            "MEMBER_NOT_ACTIVE",

            "Corroborator membership is not active",

        )



    if "MEMBER" not in member["roles"]:

        raise CorroborationError(

            "ACCESS_DENIED",

            "The member role is required",

        )



    if (

        "CORROBORATE_REQUEST"

        not in member["permissions"]

    ):

        raise CorroborationError(

            "ACCESS_DENIED",

            "Corroboration permission is required",

        )



    # Validate authenticated device ownership.



    if not device_belongs_to_user(

        device_id=authenticated_device_id,

        user_id=authenticated_user_id,

        connection=connection,

    ):

        raise CorroborationError(

            "ACCESS_DENIED",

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

            "DUPLICATE_MEMBER",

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
    historical_references: dict | None = None,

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



    if historical_references is None:
        signed_at = format_timestamp(now())
    else:
        from app.historical_trust_service import (
            capture_historical_trust_reference,
        )
        from app.corroboration_historical_timestamps import (
            require_precise_observation,
        )

        if (
            not isinstance(historical_references, dict)
            or historical_references
        ):
            raise CorroborationDependencyError(
                "Invalid historical signing reference collector"
            )

        signing_reference = capture_historical_trust_reference(
            user_id=authenticated_user_id,
            member_id=member["memberId"],
            circle_id=request_context["circleId"],
            device_id=authenticated_device_id,
            connection=connection,
        )

        signed_at = format_timestamp(
            require_precise_observation(signing_reference)
        )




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



    if historical_references is not None:
        historical_references["signingReference"] = deepcopy(
            signing_reference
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

        or "MEMBER"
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

def validate_corroboration_submission_inputs(

    *,

    submission_id: str,

    received_at: datetime,

    authenticated_user_id: str,

    authenticated_device_id: str,

    request_id: str,

    response: str,

) -> None:

    """

    Validate the original HTTP submission context.



    The submission identity and received_at must remain

    unchanged throughout internal acceptance retries.



    This validation does not establish eligibility,

    proof validity or successful acceptance.

    """



    if not isinstance(submission_id, str):

        raise CorroborationError(

            "INVALID_REQUEST",

            "Invalid submission identifier",

        )



    try:

        if not submission_id.startswith("sub_"):

            raise ValueError("Invalid submission prefix")



        parsed_id = UUID(submission_id[4:])



        if (

            parsed_id.version != 4

            or submission_id != f"sub_{parsed_id}"

        ):

            raise ValueError("Invalid submission UUID")



    except (ValueError, TypeError) as exc:

        raise CorroborationError(

            "INVALID_REQUEST",

            "Submission ID must use sub_<uuid4>",

        ) from exc



    if (

        not isinstance(received_at, datetime)

        or received_at.tzinfo is None

        or received_at.utcoffset()

        != timezone.utc.utcoffset(received_at)

    ):

        raise CorroborationError(

            "INVALID_SUBMITTED_TIME",

            "Submission time must be a UTC datetime",

        )



    if received_at.microsecond != 0:

        raise CorroborationError(

            "INVALID_SUBMITTED_TIME",

            "Submission time must use second precision",

        )



    for value in (

        authenticated_user_id,

        authenticated_device_id,

    ):

        if (

            not isinstance(value, str)

            or not value.strip()

        ):

            raise CorroborationError(

                "UNAUTHENTICATED",

                "Authenticated user and device are required",

            )



    if (

        not isinstance(request_id, str)

        or not request_id.strip()

    ):

        raise CorroborationError(

            "INVALID_REQUEST",

            "Request identifier is required",

        )



    if response not in (

        "SUPPORTS_REQUEST",

        "RAISES_CONCERN",

    ):

        raise CorroborationError(

            "INVALID_REQUEST",

            "Invalid corroboration response",

        )



# --------------------------------------------------

# 67E.3B: Authoritative corroboration context

# --------------------------------------------------



def _load_corroboration_context(

    *,

    request_id: str,

    connection: sqlite3.Connection,

) -> tuple[dict[str, Any], dict[str, Any]]:

    """Load authoritative request and challenge records."""



    if not connection.in_transaction:

        raise RuntimeError("An active transaction is required")



    try:

        request = get_request(

            request_id=request_id,

            connection=connection,

        )



        if request is None:

            raise CorroborationError(

                "REQUEST_NOT_FOUND",

                "The request does not exist",

            )



        challenge = get_challenge_for_request(

            request_id=request_id,

            connection=connection,

        )



    except (RequestIntegrityError, ChallengeBindingError, ValueError) as exc:

        raise CorroborationDependencyError(

            "Invalid authoritative request or challenge record"

        ) from exc



    if challenge is None:

        raise CorroborationError(

            "CHALLENGE_NOT_FOUND",

            "The associated challenge does not exist",

        )



    request_fields = {

        "requestId",

        "circleId",

        "requestHash",

        "requesterId",

        "expectedSenderId",

        "policyVersion",

        "createdAt",

        "status",

        "earlyCorroborationRequestedAt",

    }



    challenge_fields = {

        "challengeId",

        "requestId",

        "requestHash",

        "requesterId",

        "expectedSenderId",

        "challengeCommitment",

        "issuedAt",

        "expiresAt",

        "state",

    }



    if (

        not isinstance(request, dict)

        or not request_fields.issubset(request)

        or not isinstance(challenge, dict)

        or not challenge_fields.issubset(challenge)

    ):

        raise CorroborationDependencyError(

            "Incomplete authoritative request or challenge context"

        )



    if request["requestId"] != request_id:

        raise CorroborationDependencyError(

            "Authoritative request identity mismatch"

        )



    for field in (

        "requestId",

        "requestHash",

        "requesterId",

        "expectedSenderId",

    ):

        if request[field] != challenge[field]:

            raise CorroborationDependencyError(

                f"Request and challenge mismatch: {field}"

            )



    try:

        created_at = parse_timestamp(request["createdAt"])

        issued_at = parse_timestamp(challenge["issuedAt"])

        expires_at = parse_timestamp(challenge["expiresAt"])

    except (ValueError, TypeError) as exc:

        raise CorroborationDependencyError(

            "Invalid authoritative context timestamps"

        ) from exc



    if created_at != issued_at or issued_at >= expires_at:

        raise CorroborationDependencyError(

            "Invalid authoritative challenge window"

        )



    return request, challenge





# --------------------------------------------------

# 67E.3D: Preliminary proof context binding

# --------------------------------------------------



def _validate_corroboration_proof_context(

    *,

    proof: "MidnightProofSubmission",

    request_context: dict[str, Any],

    challenge_context: dict[str, Any],

    expected_response: str,

) -> None:

    """

    Validate submitted proof context against authoritative records.



    This does not verify the cryptographic Midnight proof.

    """



    if proof is None:

        raise CorroborationError(

            "PROOF_INVALID",

            "A Midnight proof is required",

        )



    string_fields = (

        "proof",

        "circle_id",

        "action",

        "request_id",

        "request_hash",

        "challenge_id",

        "challenge_commitment",

        "response",

    )



    for field in string_fields:

        value = getattr(proof, field, None)



        if not isinstance(value, str) or not value.strip():

            raise CorroborationError(

                "PROOF_INVALID",

                f"Invalid proof field: {field}",

            )



    for field in ("request_hash", "challenge_commitment"):

        if not re.fullmatch(

            r"[0-9a-f]{64}",

            getattr(proof, field),

        ):

            raise CorroborationError(

                "PROOF_INVALID",

                f"Invalid proof hash: {field}",

            )



    policy_version = getattr(proof, "policy_version", None)



    if type(policy_version) is not int or policy_version < 1:

        raise CorroborationError(

            "PROOF_INVALID",

            "Invalid proof policy version",

        )



    if proof.response not in (

        "SUPPORTS_REQUEST",

        "RAISES_CONCERN",

    ):

        raise CorroborationError(

            "PROOF_INVALID",

            "Invalid proof response",

        )



    expected_context = {

        "response": expected_response,

        "circle_id": request_context["circleId"],

        "action": "CORROBORATE",

        "request_id": request_context["requestId"],

        "request_hash": request_context["requestHash"],

        "challenge_id": challenge_context["challengeId"],

        "challenge_commitment":

            challenge_context["challengeCommitment"],

        "policy_version": request_context["policyVersion"],

    }



    for field, expected in expected_context.items():

        if getattr(proof, field) != expected:

            raise CorroborationError(

                "PROOF_WRONG_CONTEXT",

                f"Proof context mismatch: {field}",

            )





# --------------------------------------------------

# 67E.3C: Read-only preliminary validation

# --------------------------------------------------



def _prepare_corroboration_stage_one(

    *,

    submission_id: str,

    received_at: datetime,

    authenticated_user_id: str,

    authenticated_device_id: str,

    request_id: str,

    response: str,

    proof: "MidnightProofSubmission",

) -> dict[str, Any]:

    """

    Prepare a new corroboration submission for policy verification.



    The caller must resolve accepted-submission retries first.



    No signing, proof verification, policy acceptance or

    corroboration persistence occurs in this read transaction.

    """



    validate_corroboration_submission_inputs(

        submission_id=submission_id,

        received_at=received_at,

        authenticated_user_id=authenticated_user_id,

        authenticated_device_id=authenticated_device_id,

        request_id=request_id,

        response=response,

    )



    if proof is None:

        raise CorroborationError(

            "PROOF_INVALID",

            "A Midnight proof is required",

        )



    connection = database.get_connection()



    try:

        connection.execute("PRAGMA query_only = ON")

        connection.execute("BEGIN")



        request, challenge = _load_corroboration_context(

            request_id=request_id,

            connection=connection,

        )



        try:

            lifecycle = require_corroboration_available(

                request_id=request_id,

                lifecycle_provider=get_waiting_timing_status,

                connection=connection,

            )



        except (

            LifecycleIntegrityError,

            LifecycleDependencyError,

            LifecycleNotFoundError,

        ) as exc:

            raise CorroborationDependencyError(

                "Authoritative lifecycle validation failed"

            ) from exc



        if (

            lifecycle["policyVersion"] != request["policyVersion"]

            or lifecycle["expiresAt"] != challenge["expiresAt"]

            or lifecycle["requestStatus"] != request["status"]

            or lifecycle["challengeState"] != challenge["state"]

            or lifecycle["earlyCorroborationRequestedAt"]

                != request["earlyCorroborationRequestedAt"]

        ):

            raise CorroborationDependencyError(

                "Lifecycle and authoritative context mismatch"

            )



        member = require_eligible_corroborator(

            request_context=request,

            authenticated_user_id=authenticated_user_id,

            authenticated_device_id=authenticated_device_id,

            connection=connection,

        )



        member_id = member.get("memberId")



        if not isinstance(member_id, str) or not member_id.strip():

            raise CorroborationDependencyError(

                "Invalid authoritative member identifier"

            )



        _validate_corroboration_proof_context(

            proof=proof,

            request_context=request,

            challenge_context=challenge,

            expected_response=response,

        )



        return {

            "submission_id": submission_id,

            "received_at": received_at,

            "authenticated_user_id": authenticated_user_id,

            "authenticated_device_id": authenticated_device_id,

            "request_context": deepcopy(request),

            "challenge_context": deepcopy(challenge),

            "lifecycle": deepcopy(lifecycle),

            "member": deepcopy(member),

            "response": response,

        }



    finally:

        try:

            if connection.in_transaction:

                connection.rollback()

        finally:

            connection.close()





# --------------------------------------------------

# 67E.4B: Transactional context revalidation

# --------------------------------------------------



def _revalidate_corroboration_stage_two(

    *,

    prepared: dict[str, Any],

    proof: "MidnightProofSubmission",

    connection: sqlite3.Connection,

) -> dict[str, Any]:

    """

    Reload authoritative context inside the acceptance transaction.



    Preliminary Stage 1 validation is not sufficient for acceptance.

    The caller must own a BEGIN IMMEDIATE write transaction.

    """



    if not connection.in_transaction:

        raise RuntimeError(

            "An active acceptance transaction is required"

        )



    if connection.execute(

        "PRAGMA query_only"

    ).fetchone()[0]:

        raise RuntimeError(

            "Acceptance requires a writable connection"

        )



    original_request = prepared["request_context"]

    original_challenge = prepared["challenge_context"]



    request, challenge = _load_corroboration_context(

        request_id=original_request["requestId"],

        connection=connection,

    )



    try:

        lifecycle = require_corroboration_available(

            request_id=request["requestId"],

            lifecycle_provider=get_waiting_timing_status,

            connection=connection,

        )



    except (

        LifecycleIntegrityError,

        LifecycleDependencyError,

        LifecycleNotFoundError,

    ) as exc:

        raise CorroborationDependencyError(

            "Transactional lifecycle validation failed"

        ) from exc



    for field in (

        "requestId",

        "circleId",

        "requestHash",

        "requesterId",

        "expectedSenderId",

        "policyVersion",

        "createdAt",

    ):

        if request[field] != original_request[field]:

            raise CorroborationDependencyError(

                f"Immutable request context changed: {field}"

            )



    for field in (

        "challengeId",

        "requestId",

        "requestHash",

        "requesterId",

        "expectedSenderId",

        "challengeCommitment",

        "issuedAt",

        "expiresAt",

    ):

        if challenge[field] != original_challenge[field]:

            raise CorroborationDependencyError(

                f"Immutable challenge context changed: {field}"

            )



    if (

        lifecycle["policyVersion"] != request["policyVersion"]

        or lifecycle["expiresAt"] != challenge["expiresAt"]

        or lifecycle["requestStatus"] != request["status"]

        or lifecycle["challengeState"] != challenge["state"]

        or lifecycle["earlyCorroborationRequestedAt"]

            != request["earlyCorroborationRequestedAt"]

    ):

        raise CorroborationDependencyError(

            "Transactional lifecycle context mismatch"

        )



    member = require_eligible_corroborator(

        request_context=request,

        authenticated_user_id=prepared["authenticated_user_id"],

        authenticated_device_id=prepared["authenticated_device_id"],

        connection=connection,

    )



    if (

        member.get("memberId")

        != prepared["member"]["memberId"]

    ):

        raise CorroborationDependencyError(

            "Canonical corroborator membership changed"

        )



    _validate_corroboration_proof_context(

        proof=proof,

        request_context=request,

        challenge_context=challenge,

        expected_response=prepared["response"],

    )



    result = deepcopy(prepared)



    result.update({

        "request_context": deepcopy(request),

        "challenge_context": deepcopy(challenge),

        "lifecycle": deepcopy(lifecycle),

        "member": deepcopy(member),

    })



    return result





# --------------------------------------------------

# 67E.4C: Transactional acceptance deadline

# --------------------------------------------------



def _require_corroboration_acceptance_deadline(

    *,

    expires_at: str,

    connection: sqlite3.Connection,

) -> str:

    """

    Capture the current authoritative acceptance time.



    The original HTTP received_at cannot override expiry.

    """



    if not connection.in_transaction:

        raise RuntimeError(

            "An active acceptance transaction is required"

        )



    try:

        current_timestamp = format_timestamp(now())

        current_time = parse_timestamp(current_timestamp)

        expiry_time = parse_timestamp(expires_at)



    except (ValueError, TypeError) as exc:

        raise CorroborationDependencyError(

            "Invalid acceptance deadline timestamps"

        ) from exc



    if current_time >= expiry_time:

        raise CorroborationError(

            "REQUEST_EXPIRED",

            "The transactional acceptance deadline has been reached",

        )



    return current_timestamp





# --------------------------------------------------

# 67E.4D: Transactional signing and verification

# --------------------------------------------------



def _sign_and_verify_corroboration_stage_two(

    *,

    context: dict[str, Any],

    connection: sqlite3.Connection,
    historical_references: dict | None = None,

) -> dict[str, Any]:

    """

    Generate and verify evidence inside the caller's transaction.



    The caller must first complete authoritative Stage 2

    policy eligibility validation using the stored proof.



    This helper does not persist or accept evidence.

    """



    if not connection.in_transaction:

        raise RuntimeError(

            "An active acceptance transaction is required"

        )



    if connection.execute(

        "PRAGMA query_only"

    ).fetchone()[0]:

        raise RuntimeError(

            "Signing requires a writable acceptance connection"

        )



    request = context["request_context"]

    challenge = context["challenge_context"]



    _require_corroboration_acceptance_deadline(

        expires_at=challenge["expiresAt"],

        connection=connection,

    )



    signing_options = {}

    if historical_references is not None:
        signing_options["historical_references"] = (
            historical_references
        )

    signed = sign_validated_corroboration(request_context=request, challenge_context=challenge, authenticated_user_id=context['authenticated_user_id'], authenticated_device_id=context['authenticated_device_id'], response=context['response'], lifecycle_provider=get_waiting_timing_status, connection=connection, **signing_options)



    # Evidence receipt time is separate from HTTP received_at.

    evidence_received_at = format_timestamp(now())



    verified = verify_corroboration_submission(

        signed_payload=signed["signedPayload"],

        signature=signed["signature"],

        request_context=request,

        challenge_context=challenge,

        authenticated_user_id=context["authenticated_user_id"],

        authenticated_device_id=context["authenticated_device_id"],

        received_at=evidence_received_at,

        lifecycle_provider=get_waiting_timing_status,

        connection=connection,

    )



    if (

        verified.get("verified") is not True

        or verified.get("corroboratorMemberId")

            != context["member"]["memberId"]

        or verified.get("signedPayload")

            != signed["signedPayload"]

        or verified.get("signature")

            != signed["signature"]

        or verified.get("receivedAt")

            != evidence_received_at

        or signed["signedPayload"].get("response")

            != context["response"]

    ):

        raise CorroborationDependencyError(

            "Verified corroboration evidence mismatch"

        )



    _require_corroboration_acceptance_deadline(

        expires_at=challenge["expiresAt"],

        connection=connection,

    )



    return deepcopy(verified)





# --------------------------------------------------

# 67E.4E.1: Accepted corroboration evidence persistence

# --------------------------------------------------



def _persist_accepted_corroboration_stage_two(

    *,

    context: dict[str, Any],

    verified_evidence: dict[str, Any],

    policy_decision_id: str,

    accepted_at: str,

    connection: sqlite3.Connection,

) -> dict[str, Any]:

    """

    Persist verified corroboration evidence within the

    caller-owned acceptance transaction.



    The caller must have already completed authoritative

    policy eligibility validation and persisted the accepted

    policy decision using this same connection.



    This helper does not establish policy eligibility,

    commit the transaction or return a public response.

    """



    if not connection.in_transaction:

        raise RuntimeError(

            "An active acceptance transaction is required"

        )



    if connection.execute(

        "PRAGMA query_only"

    ).fetchone()[0]:

        raise RuntimeError(

            "Evidence persistence requires a writable connection"

        )



    if (

        not isinstance(policy_decision_id, str)

        or not policy_decision_id.strip()

    ):

        raise CorroborationDependencyError(

            "Missing accepted policy decision identifier"

        )



    required_fields = {

        "signedPayload",

        "signature",

        "corroboratorMemberId",

        "receivedAt",

        "verified",

    }



    if (

        not isinstance(verified_evidence, dict)

        or set(verified_evidence) != required_fields

        or verified_evidence["verified"] is not True

    ):

        raise CorroborationDependencyError(

            "Invalid verified corroboration evidence"

        )



    request = context["request_context"]

    challenge = context["challenge_context"]

    member_id = context["member"]["memberId"]



    payload = verified_evidence["signedPayload"]



    if not isinstance(payload, dict):

        raise CorroborationDependencyError(

            "Invalid verified corroboration payload"

        )



    expected_payload = {

        "version": 1,

        "requestId": request["requestId"],

        "requestHash": request["requestHash"],

        "requesterId": request["requesterId"],

        "expectedSenderId": request["expectedSenderId"],

        "corroboratorId": member_id,

        "deviceId": context["authenticated_device_id"],

        "decision": "CORROBORATED",

        "response": context["response"],

        "challengeId": challenge["challengeId"],

        "challengeCommitment": challenge["challengeCommitment"],

        "policyVersion": request["policyVersion"],

        "expiresAt": challenge["expiresAt"],

    }



    if set(payload) != set(expected_payload) | {"signedAt"}:

        raise CorroborationDependencyError(

            "Unexpected verified payload structure"

        )



    for field, expected in expected_payload.items():

        if (

            type(payload[field]) is not type(expected)

            or payload[field] != expected

        ):

            raise CorroborationDependencyError(

                f"Verified evidence context mismatch: {field}"

            )



    if verified_evidence["corroboratorMemberId"] != member_id:

        raise CorroborationDependencyError(

            "Verified evidence member identity mismatch"

        )



    signature = verified_evidence["signature"]



    try:

        if not isinstance(signature, str):

            raise ValueError("Signature must be a string")



        decoded_signature = base64.b64decode(

            signature,

            validate=True,

        )



        if (

            len(decoded_signature) != 64

            or base64.b64encode(

                decoded_signature

            ).decode("ascii") != signature

        ):

            raise ValueError("Invalid Ed25519 signature encoding")



    except (ValueError, TypeError) as exc:

        raise CorroborationDependencyError(

            "Invalid verified signature encoding"

        ) from exc



    try:

        signed_time = parse_timestamp(payload["signedAt"])



        evidence_received_time = parse_timestamp(

            verified_evidence["receivedAt"]

        )



        acceptance_time = parse_timestamp(accepted_at)



        expiry_time = parse_timestamp(

            challenge["expiresAt"]

        )



        unlock_time = parse_timestamp(

            context["lifecycle"]["corroborationAvailableAt"]

        )



        original_received_time = context["received_at"]



    except (KeyError, ValueError, TypeError) as exc:

        raise CorroborationDependencyError(

            "Invalid corroboration acceptance timestamps"

        ) from exc



    current_timestamp = (

        _require_corroboration_acceptance_deadline(

            expires_at=challenge["expiresAt"],

            connection=connection,

        )

    )



    current_time = parse_timestamp(current_timestamp)



    if acceptance_time >= expiry_time:

        raise CorroborationError(

            "REQUEST_EXPIRED",

            "Acceptance timestamp reached the request deadline",

        )



    if not (

        isinstance(original_received_time, datetime)

        and original_received_time.tzinfo is not None

        and original_received_time.utcoffset()

            == timezone.utc.utcoffset(original_received_time)

        and original_received_time.microsecond == 0

    ):

        raise CorroborationDependencyError(

            "Invalid original submission timestamp"

        )



    if not (

        original_received_time <= signed_time

        and unlock_time <= signed_time

        <= evidence_received_time

        <= acceptance_time

        <= current_time

        < expiry_time

    ):

        raise CorroborationDependencyError(

            "Invalid corroboration acceptance timestamp ordering"

        )



    accepted_evidence = {

        "signedPayload": deepcopy(payload),

        "signature": signature,

        "verified": True,

        "eligible": True,

        "receivedAt": verified_evidence["receivedAt"],

        "acceptedAt": accepted_at,

        "policyDecisionId": policy_decision_id,

    }



    # Validate the final response structure before persistence.

    # Do not return this as public success before commit.

    _build_corroboration_acceptance_result(

        submission_id=context["submission_id"],

        accepted_evidence=accepted_evidence,

    )



    try:

        save_accepted_corroboration(

            corroborator_member_id=member_id,

            signed_payload=payload,

            signature=signature,

            received_at=verified_evidence["receivedAt"],

            accepted_at=accepted_at,

            policy_decision_id=policy_decision_id,

            connection=connection,

        )



    except DuplicateCorroborationError as exc:

        raise CorroborationError(

            "DUPLICATE_MEMBER",

            "Member has already corroborated this request",

        ) from exc



    except (sqlite3.Error, ValueError) as exc:

        raise CorroborationDependencyError(

            "Accepted corroboration persistence failed"

        ) from exc



    if not connection.in_transaction:

        raise CorroborationDependencyError(

            "Evidence persistence lost the acceptance transaction"

        )



    # Refuse if persistence crossed the authoritative deadline.

    # The caller must roll back the entire acceptance transaction.

    _require_corroboration_acceptance_deadline(

        expires_at=challenge["expiresAt"],

        connection=connection,

    )



    return deepcopy(accepted_evidence)





# --------------------------------------------------

# 67E.5C-E: Original accepted evidence validation

# --------------------------------------------------





# 67H: Historical retry integrity hardening



def _validate_original_retry_context(

    *,

    request_context: dict,

    challenge_context: dict,

) -> None:

    """Validate immutable historical context without current eligibility."""



    request_fields = (

        "requestId",

        "circleId",

        "requestHash",

        "requesterId",

        "expectedSenderId",

        "createdAt",

    )



    challenge_fields = (

        "challengeId",

        "requestId",

        "requestHash",

        "requesterId",

        "expectedSenderId",

        "challengeCommitment",

        "issuedAt",

        "expiresAt",

    )



    try:

        for record, fields in (

            (request_context, request_fields),

            (challenge_context, challenge_fields),

        ):

            if not isinstance(record, dict):

                raise ValueError("Invalid historical record")



            for field in fields:

                value = record.get(field)



                if not isinstance(value, str) or not value.strip():

                    raise ValueError(

                        f"Invalid historical field: {field}"

                    )



        version = request_context.get("policyVersion")



        if (

            type(version) is not int

            or not 1 <= version <= 9007199254740991

        ):

            raise ValueError("Invalid historical policy version")



        for digest in (

            request_context["requestHash"],

            challenge_context["challengeCommitment"],

        ):

            if re.fullmatch(r"[0-9a-f]{64}", digest) is None:

                raise ValueError("Invalid historical digest")



        for field in (

            "requestId",

            "requestHash",

            "requesterId",

            "expectedSenderId",

        ):

            if request_context[field] != challenge_context[field]:

                raise ValueError(

                    f"Historical challenge binding mismatch: {field}"

                )



        created = parse_timestamp(

            request_context["createdAt"]

        )



        issued = parse_timestamp(

            challenge_context["issuedAt"]

        )



        expires = parse_timestamp(

            challenge_context["expiresAt"]

        )



        if not created == issued < expires:

            raise ValueError(

                "Invalid historical challenge lifetime"

            )



    except (KeyError, TypeError, ValueError) as exc:

        raise CorroborationDependencyError(

            "Invalid original request or challenge context"

        ) from exc





def _validate_original_retry_evidence_shape(

    evidence: dict,

) -> None:

    """Reject malformed evidence before accessing its fields."""



    required = {

        "signedPayload",

        "signature",

        "verified",

        "eligible",

        "receivedAt",

        "acceptedAt",

        "policyDecisionId",

    }



    if (

        not isinstance(evidence, dict)

        or set(evidence) != required

        or not isinstance(evidence["signedPayload"], dict)

        or evidence["verified"] is not True

        or evidence["eligible"] is not True

    ):

        raise CorroborationDependencyError(

            "Invalid original corroboration evidence structure"

        )



    for field in (

        "signature",

        "receivedAt",

        "acceptedAt",

        "policyDecisionId",

    ):

        value = evidence[field]



        if not isinstance(value, str) or not value.strip():

            raise CorroborationDependencyError(

                f"Invalid original evidence field: {field}"

            )







# 77.14E-F: Historical acceptance integrity



def _verify_original_corroboration_signature(

    *,

    payload,

    signature,

    device_id,

    connection,

):

    """Verify original evidence without current eligibility checks."""



    if not connection.in_transaction:

        raise RuntimeError(

            "An active historical verification transaction is required"

        )



    try:

        public_key = get_device_public_key(

            device_id=device_id,

            connection=connection,

        )



        if public_key is None:

            raise ValueError(

                "Original device public key unavailable"

            )



        if verify_signature(

            payload=payload,

            signature_b64=signature,

            public_key=public_key,

        ) is not True:

            raise ValueError(

                "Original Ed25519 signature verification failed"

            )



    except (

        DeviceRegistryError,

        sqlite3.Error,

        ValueError,

        TypeError,

    ) as exc:

        raise CorroborationDependencyError(

            "Original corroboration signature could not be verified"

        ) from exc









def _require_consistent_historical_evidence(

    *,

    request_id,

    submission_id,

    connection,

):

    """Refuse new acceptance when existing evidence is inconsistent."""



    if not connection.in_transaction:

        raise RuntimeError(

            "An active historical retry transaction is required"

        )



    try:

        inconsistent = connection.execute(

            """

            SELECT c.policy_decision_id

            FROM corroborations AS c

            LEFT JOIN policy_decisions AS p

                ON p.policy_decision_id = c.policy_decision_id

            WHERE c.request_id = ?

              AND (

                  p.policy_decision_id IS NULL

                  OR p.request_id IS NOT c.request_id

                  OR p.member_id IS NOT c.corroborator_member_id

                  OR p.device_id IS NOT c.device_id

                  OR p.action IS NOT 'CORROBORATE'

                  OR p.eligible IS NOT 1

                  OR p.accepted_at IS NOT c.accepted_at

                  OR p.submission_id = ?

              )

            LIMIT 1

            """,

            (request_id, submission_id),

        ).fetchone()



    except sqlite3.Error as exc:

        raise CorroborationDependencyError(

            "Historical evidence consistency lookup failed"

        ) from exc



    if inconsistent is not None:

        raise CorroborationDependencyError(

            "Existing corroboration evidence has inconsistent "

            "authoritative policy acceptance"

        )





def _resolve_authoritative_accepted_corroboration_retry(

    *,

    dependencies,

    submission_id,

    received_at,

    authenticated_user_id,

    authenticated_device_id,

    request_id,

    response,

    proof,

    connection,

):

    """Resolve historical acceptance within one uninterrupted transaction."""



    from uuid import uuid4



    if not connection.in_transaction:

        raise RuntimeError(

            "An active historical retry transaction is required"

        )



    marker = "historical_retry_" + uuid4().hex



    connection.execute("SAVEPOINT " + marker)



    try:

        result = (

            _resolve_authoritative_accepted_corroboration_retry_in_transaction(

                dependencies=dependencies,

                submission_id=submission_id,

                received_at=received_at,

                authenticated_user_id=authenticated_user_id,

                authenticated_device_id=authenticated_device_id,

                request_id=request_id,

                response=response,

                proof=proof,

                connection=connection,

            )

        )



    except BaseException:

        try:

            connection.execute("ROLLBACK TO SAVEPOINT " + marker)

            connection.execute("RELEASE SAVEPOINT " + marker)



        except sqlite3.Error as exc:

            raise CorroborationDependencyError(

                "Historical caller transaction was interrupted"

            ) from exc



        raise



    try:

        connection.execute("RELEASE SAVEPOINT " + marker)



    except sqlite3.Error as exc:

        raise CorroborationDependencyError(

            "Historical caller transaction was interrupted"

        ) from exc



    if not connection.in_transaction:

        raise CorroborationDependencyError(

            "Historical caller transaction was interrupted"

        )



    return result





def _resolve_authoritative_accepted_corroboration_retry_in_transaction(

    *,

    dependencies,

    submission_id,

    received_at,

    authenticated_user_id,

    authenticated_device_id,

    request_id,

    response,

    proof,

    connection,

):

    """Resolve an existing acceptance without creating a new one.



    This function owns neither the transaction nor its connection.

    Current lifecycle and current eligibility are not reapplied.

    """



    from policy.models.policy_models import PolicyDecisionRecord



    if not connection.in_transaction:

        raise RuntimeError(

            "An active historical retry transaction is required"

        )



    validate_corroboration_submission_inputs(

        submission_id=submission_id,

        received_at=received_at,

        authenticated_user_id=authenticated_user_id,

        authenticated_device_id=authenticated_device_id,

        request_id=request_id,

        response=response,

    )



    try:

        decision = dependencies[

            "get_accepted_policy_decision_by_submission_id"

        ](

            submission_id,

            connection=connection,

        )



    except (sqlite3.Error, ValueError, TypeError) as exc:

        raise CorroborationDependencyError(

            "Historical policy decision retrieval failed"

        ) from exc



    if not connection.in_transaction:

        raise CorroborationDependencyError(

            "Historical policy lookup ended caller transaction"

        )



    if decision is None:

        _require_consistent_historical_evidence(

            request_id=request_id,

            submission_id=submission_id,

            connection=connection,

        )

        return None



    if type(decision) is not PolicyDecisionRecord:

        raise CorroborationDependencyError(

            "Invalid authoritative historical policy record type"

        )



    try:

        PolicyDecisionRecord.__post_init__(decision)



    except (ValueError, TypeError, AttributeError) as exc:

        raise CorroborationDependencyError(

            "Invalid authoritative historical policy record"

        ) from exc



    if (

        decision.submission_id != submission_id

        or decision.action != "CORROBORATE"

        or decision.eligible is not True

        or decision.reason_code != "ELIGIBLE_CORROBORATOR"

        or decision.proof_status != "VERIFIED"

        or not isinstance(decision.verification_mode, str)

        or not decision.verification_mode.strip()

        or not isinstance(decision.proof_ref, str)

        or not decision.proof_ref.strip()

    ):

        raise CorroborationDependencyError(

            "Invalid historical corroboration policy identity"

        )



    if decision.device_id != authenticated_device_id:

        raise CorroborationError(

            "ACCESS_DENIED",

            "Device does not match original acceptance",

        )



    if (

        decision.request_id != request_id

        or decision.received_at != received_at

        or decision.response != response

    ):

        raise CorroborationError(

            "INVALID_REQUEST",

            "Conflicting reuse of accepted submission identity",

        )



    try:

        stored = dependencies["get_proof_by_submission_id"](

            submission_id,

            connection=connection,

        )



        referenced = dependencies["get_proof_by_ref"](

            decision.proof_ref,

            connection=connection,

        )



    except (sqlite3.Error, ValueError, TypeError) as exc:

        raise CorroborationDependencyError(

            "Historical durable proof retrieval failed"

        ) from exc



    if not connection.in_transaction:

        raise CorroborationDependencyError(

            "Historical proof lookup ended caller transaction"

        )



    for record in (stored, referenced):

        _validate_stored_corroboration_proof(

            stored_proof=record,

            submission_id=submission_id,

            received_at=received_at,

            submitted_proof=proof,

        )



    if _durable_proof_identity(stored) != (

        _durable_proof_identity(referenced)

    ):

        raise CorroborationDependencyError(

            "Historical durable proof lookups disagree"

        )



    if (

        stored.proof_ref != decision.proof_ref

        or stored.proof_digest != decision.proof_digest

        or stored.verification_mode != decision.verification_mode

        or stored.verification_status != decision.proof_status

        or stored.received_at != decision.received_at

    ):

        raise CorroborationDependencyError(

            "Historical proof and policy metadata disagree"

        )



    binding = stored.context_binding



    if binding.context_version not in (0, 1):

        raise CorroborationDependencyError(

            "Unsupported historical proof context version"

        )



    if binding.context_version == 1:

        if decision.verification_mode != "REAL_MIDNIGHT":

            raise CorroborationDependencyError(

                "Invalid native historical verification mode"

            )



    expected_binding = {

        "circle_id": decision.circle_id,

        "request_id": decision.request_id,

        "request_hash": decision.request_hash,

        "member_id": decision.member_id,

        "device_id": decision.device_id,

        "action": decision.action,

        "response": decision.response,

        "policy_version": decision.policy_version,

    }



    for field, expected in expected_binding.items():

        actual = getattr(binding, field, None)



        if type(actual) is not type(expected) or actual != expected:

            raise CorroborationDependencyError(

                f"Historical policy binding mismatch: {field}"

            )



    request, challenge = _load_corroboration_context(

        request_id=decision.request_id,

        connection=connection,

    )



    _validate_original_retry_context(

        request_context=request,

        challenge_context=challenge,

    )



    expected_request = {

        "requestId": binding.request_id,

        "circleId": binding.circle_id,

        "requestHash": binding.request_hash,

        "policyVersion": binding.policy_version,

    }



    if binding.context_version == 1:

        expected_request.update({

            "requesterId": binding.requester_id,

            "expectedSenderId": binding.expected_sender_id,

        })



    for field, expected in expected_request.items():

        actual = request.get(field)



        if type(actual) is not type(expected) or actual != expected:

            raise CorroborationDependencyError(

                f"Historical request binding mismatch: {field}"

            )



    if (

        challenge["challengeId"] != binding.challenge_id

        or challenge["challengeCommitment"]

            != binding.challenge_commitment

        or (

            binding.context_version == 1

            and challenge["expiresAt"] != binding.expires_at

        )

    ):

        raise CorroborationDependencyError(

            "Historical challenge binding mismatch"

        )



    evidence = get_corroboration_by_policy_decision_id(

        decision.policy_decision_id,

        connection=connection,

    )



    if evidence is None:

        raise CorroborationDependencyError(

            "Accepted policy decision has no corroboration evidence"

        )



    _validate_original_retry_evidence_shape(evidence)

    historical_signing_at = None
    historical_accepted_at = decision.accepted_at

    if binding.context_version == 1:
        from app.corroboration_history_store import (
            get_corroboration_history,
            validate_corroboration_history,
        )

        from app.corroboration_historical_timestamps import (
            require_precise_observation,
        )

        try:
            history = get_corroboration_history(
                policy_decision_id=decision.policy_decision_id,
                connection=connection,
            )

            if history is None:
                raise ValueError(
                    "Native acceptance historical references missing"
                )

            if set(history) != {
                "signingReference",
                "acceptanceReference",
                "credentialReference",
            }:
                raise ValueError(
                    "Invalid historical reference structure"
                )

            history_valid = validate_corroboration_history(
                policy_decision_id=decision.policy_decision_id,
                signing_reference=history["signingReference"],
                acceptance_reference=history["acceptanceReference"],
                credential_reference=history["credentialReference"],
                connection=connection,
            )

            if history_valid is not True:
                raise ValueError(
                    "Original acceptance history validation failed"
                )

            signing_reference = history["signingReference"]
            acceptance_reference = history["acceptanceReference"]

            for reference in (
                signing_reference,
                acceptance_reference,
            ):
                if (
                    reference["memberId"] != decision.member_id
                    or reference["circleId"] != decision.circle_id
                    or reference["deviceId"] != decision.device_id
                ):
                    raise ValueError(
                        "Original historical identity mismatch"
                    )

            if (
                signing_reference["userId"]
                != acceptance_reference["userId"]
            ):
                raise ValueError(
                    "Inconsistent historical user identity"
                )

            if (
                signing_reference["userId"]
                != authenticated_user_id
            ):
                raise CorroborationError(
                    "ACCESS_DENIED",
                    "User does not match original acceptance",
                )

            historical_signing_at = require_precise_observation(
                signing_reference
            )

            historical_accepted_at = require_precise_observation(
                acceptance_reference
            )

            if (
                format_timestamp(historical_signing_at)
                != evidence["signedPayload"]["signedAt"]
                or format_timestamp(historical_accepted_at)
                != evidence["acceptedAt"]
            ):
                raise ValueError(
                    "Historical retry timestamp binding mismatch"
                )

            if not connection.in_transaction:
                raise RuntimeError(
                    "Historical validation interrupted transaction"
                )

        except CorroborationError:
            raise

        except Exception as exc:
            raise CorroborationDependencyError(
                "Original acceptance history cannot be established"
            ) from exc




    try:

        signed_at = parse_timestamp(

            evidence["signedPayload"]["signedAt"]

        )



        if not (

            decision.received_at

            <= stored.verified_at

            <= decision.evaluated_at

            <= historical_accepted_at

        ):

            raise ValueError(

                "Historical proof timestamp ordering mismatch"

            )



    except (ValueError, TypeError, KeyError) as exc:

        raise CorroborationDependencyError(

            "Invalid historical acceptance timestamps"

        ) from exc



    # Establish original membership identity from historical

    # records, rather than trusting the retry's user identity.



    historical_member = get_membership_at(

        circle_id=decision.circle_id,

        user_id=authenticated_user_id,

        checked_at=(
            historical_signing_at
            if historical_signing_at is not None
            else signed_at
        ),

        connection=connection,

    )



    if (

        historical_member is None

        or historical_member.get("memberId") != decision.member_id

        or historical_member.get("userId") != authenticated_user_id

        or historical_member.get("circleId") != decision.circle_id

    ):

        raise CorroborationError(

            "ACCESS_DENIED",

            "User does not match original corroborator membership",

        )




    # Validate the original credential reference without
    # reapplying current credential eligibility.
    from .corroboration_historical_credential import (
        HistoricalCredentialUnavailable,
        require_historical_credential,
    )

    try:
        require_historical_credential(
            binding=binding,
            verified_at=stored.verified_at,
            accepted_at=historical_accepted_at,
            connection=connection,
        )
    except HistoricalCredentialUnavailable as exc:
        raise CorroborationDependencyError(
            "Original credential history cannot be established"
        ) from exc

    result = _build_corroboration_retry_result(

        submission_id=submission_id,

        received_at=received_at,

        authenticated_user_id=authenticated_user_id,

        authenticated_device_id=authenticated_device_id,

        request_id=request_id,

        response=response,

        proof=proof,

        policy_decision_id=decision.policy_decision_id,

        original_received_at=decision.received_at,

        original_accepted_at=format_timestamp(

            decision.accepted_at

        ),

        original_member_id=decision.member_id,

        original_user_id=historical_member["userId"],

        original_device_id=decision.device_id,

        original_response=decision.response,

        original_request_context=request,

        original_challenge_context=challenge,

        connection=connection,

    )



    if not connection.in_transaction:

        raise CorroborationDependencyError(

            "Historical resolver ended caller transaction"

        )



    return result





def _build_corroboration_retry_result(

    *,

    submission_id: str,

    received_at: datetime,

    authenticated_user_id: str,

    authenticated_device_id: str,

    request_id: str,

    response: str,

    proof: "MidnightProofSubmission",

    policy_decision_id: str,

    original_received_at: datetime,

    original_accepted_at: str,

    original_member_id: str,

    original_user_id: str,

    original_device_id: str,

    original_response: str,

    original_request_context: dict,

    original_challenge_context: dict,

    connection: sqlite3.Connection,

) -> dict[str, Any]:

    """

    Reconstruct the original accepted corroboration response.



    Internal preconditions:

    - The caller has retrieved an authoritative accepted policy

      decision using this exact submission_id.

    - The caller has validated the stored proof identity,

      original proof content and accepted policy context.

    - All supplied original_* values originate from validated

      authoritative records, never from the retry request.

    - The caller owns an active transaction.



    This helper does not independently establish policy acceptance,

    verify Midnight proofs, sign evidence or write records.

    """



    if not connection.in_transaction:

        raise RuntimeError(

            "An active retry transaction is required"

        )



    validate_corroboration_submission_inputs(

        submission_id=submission_id,

        received_at=received_at,

        authenticated_user_id=authenticated_user_id,

        authenticated_device_id=authenticated_device_id,

        request_id=request_id,

        response=response,

    )



    if (

        not isinstance(policy_decision_id, str)

        or not policy_decision_id.strip()

        or not isinstance(original_member_id, str)

        or not original_member_id.strip()

    ):

        raise CorroborationDependencyError(

            "Invalid original acceptance identity"

        )



    if (

        not isinstance(original_received_at, datetime)

        or original_received_at.tzinfo is None

        or original_received_at.utcoffset()

            != timezone.utc.utcoffset(original_received_at)

        or original_received_at.microsecond != 0

    ):

        raise CorroborationDependencyError(

            "Invalid original submission timestamp"

        )



    if (

        original_response not in (

            "SUPPORTS_REQUEST",

            "RAISES_CONCERN",

        )

        or not isinstance(original_user_id, str)

        or not original_user_id.strip()

        or not isinstance(original_device_id, str)

        or not original_device_id.strip()

    ):

        raise CorroborationDependencyError(

            "Invalid original acceptance context"

        )



    if (

        authenticated_user_id != original_user_id

        or authenticated_device_id != original_device_id

    ):

        raise CorroborationError(

            "ACCESS_DENIED",

            "Submission identity does not match original acceptance",

        )



    _validate_original_retry_context(

        request_context=original_request_context,

        challenge_context=original_challenge_context,

    )



    if (

        received_at != original_received_at

        or request_id != original_request_context.get("requestId")

        or response != original_response

    ):

        raise CorroborationError(

            "INVALID_REQUEST",

            "Conflicting reuse of accepted submission identity",

        )



    _validate_corroboration_proof_context(

        proof=proof,

        request_context=original_request_context,

        challenge_context=original_challenge_context,

        expected_response=original_response,

    )



    try:

        evidence = get_corroboration_by_policy_decision_id(

            policy_decision_id,

            connection=connection,

        )



    except (sqlite3.Error, ValueError, TypeError) as exc:

        raise CorroborationDependencyError(

            "Original corroboration retrieval failed"

        ) from exc



    if evidence is None:

        raise CorroborationDependencyError(

            "Accepted policy decision has no corroboration evidence"

        )



    _validate_original_retry_evidence_shape(evidence)



    payload = evidence["signedPayload"]



    expected_payload = {

        "version": 1,

        "requestId": request_id,

        "requestHash": original_request_context["requestHash"],

        "requesterId": original_request_context["requesterId"],

        "expectedSenderId": original_request_context["expectedSenderId"],

        "corroboratorId": original_member_id,

        "deviceId": original_device_id,

        "decision": "CORROBORATED",

        "response": original_response,

        "challengeId": original_challenge_context["challengeId"],

        "challengeCommitment": (

            original_challenge_context["challengeCommitment"]

        ),

        "policyVersion": original_request_context["policyVersion"],

        "expiresAt": original_challenge_context["expiresAt"],

    }



    if set(payload) != set(expected_payload) | {"signedAt"}:

        raise CorroborationDependencyError(

            "Invalid original corroboration payload structure"

        )



    for field, expected in expected_payload.items():



        if (

            type(payload[field]) is not type(expected)

            or payload[field] != expected

        ):

            raise CorroborationDependencyError(

                f"Original corroboration context mismatch: {field}"

            )



    if (

        evidence["policyDecisionId"] != policy_decision_id

        or evidence["acceptedAt"] != original_accepted_at

    ):

        raise CorroborationDependencyError(

            "Original policy and evidence acceptance mismatch"

        )



    try:

        signature = evidence["signature"]



        if not isinstance(signature, str):

            raise ValueError("Invalid stored signature")



        decoded = base64.b64decode(

            signature,

            validate=True,

        )



        if (

            len(decoded) != 64

            or base64.b64encode(decoded).decode("ascii")

                != signature

        ):

            raise ValueError("Invalid stored signature encoding")



        signed_time = parse_timestamp(payload["signedAt"])

        issued_time = parse_timestamp(

            original_challenge_context["issuedAt"]

        )



        evidence_received_time = parse_timestamp(

            evidence["receivedAt"]

        )



        accepted_time = parse_timestamp(

            evidence["acceptedAt"]

        )



        expires_time = parse_timestamp(

            original_challenge_context["expiresAt"]

        )



        if not (

            issued_time

            <= original_received_at

            <= signed_time

            <= evidence_received_time

            <= accepted_time

            < expires_time

        ):

            raise ValueError(

                "Invalid original acceptance timestamp ordering"

            )



    except (KeyError, ValueError, TypeError) as exc:

        raise CorroborationDependencyError(

            "Invalid original corroboration evidence"

        ) from exc



    # Do not rerun current eligibility or current expiry checks.

    # This is historical retrieval, not a new acceptance.



    _verify_original_corroboration_signature(

        payload=payload,

        signature=signature,

        device_id=original_device_id,

        connection=connection,

    )



    return _build_corroboration_acceptance_result(

        submission_id=submission_id,

        accepted_evidence=evidence,

    )







# 77.12A: Authoritative policy integration boundary



def _load_corroboration_policy_dependencies():

    """Resolve Person 5 services without creating substitute policy logic."""



    try:

        from policy.services import eligibility_service as eligibility

        from policy.repositories import policy_repository as repository



    except ImportError as exc:

        raise CorroborationDependencyError(

            "Authoritative policy services are unavailable"

        ) from exc



    try:

        from policy.repositories import policy_repository as proof_reference_repository

    except ImportError as exc:

        raise CorroborationDependencyError(

            'Authoritative proof-reference repository unavailable'

        ) from exc

    proof_reference_lookup = getattr(

        proof_reference_repository,

        'get_proof_by_ref',

        None,

    )

    if not callable(proof_reference_lookup):

        raise CorroborationDependencyError(

            'Authoritative get_proof_by_ref unavailable'

        )



    required = {

        "check_eligibility":

            getattr(eligibility, "check_eligibility", None),

        "get_proof_by_submission_id":

            getattr(repository, "get_proof_by_submission_id", None),

        "save_proof_record":

            getattr(eligibility, "save_proof_record", None),

        "record_accepted_policy_decision":

            getattr(eligibility, "record_accepted_policy_decision", None),

        "get_accepted_policy_decision_by_submission_id":

            getattr(

                repository,

                "get_accepted_policy_decision_by_submission_id",

                None,

            ),

        "get_proof_by_ref": proof_reference_lookup,

    }



    missing = [

        name for name, dependency in required.items()

        if not callable(dependency)

    ]



    if missing:

        raise CorroborationDependencyError(

            "Required policy dependencies are unavailable: "

            + ", ".join(missing)

        )



    return required







# 77.12A.2: Stored proof identity validation



def _load_authoritative_bound_proof_digest():

    """Resolve the authoritative version-aware proof digest helper."""

    try:

        from policy.models.proof import bound_proof_digest

    except ImportError as exc:

        raise CorroborationDependencyError(

            "Authoritative bound_proof_digest unavailable"

        ) from exc



    if not callable(bound_proof_digest):

        raise CorroborationDependencyError(

            "Authoritative bound_proof_digest is not callable"

        )



    return bound_proof_digest







def _require_authoritative_stored_proof_type(record):

    """Revalidate the actual Person 5 durable record contract."""

    try:

        from policy.models.policy_models import StoredProofRecord

    except ImportError as exc:

        raise CorroborationDependencyError(

            "Authoritative stored proof model unavailable"

        ) from exc



    if type(record) is not StoredProofRecord:

        raise CorroborationDependencyError(

            "Unexpected authoritative stored proof type"

        )



    try:

        StoredProofRecord.__post_init__(record)

    except (TypeError, ValueError, AttributeError, ImportError) as exc:

        raise CorroborationDependencyError(

            "Authoritative stored proof validation failed"

        ) from exc



    return record





def _extract_authoritative_stage_one_verification(result):

    """Retain the exact verification object returned by Person 5."""

    try:

        from policy.models.policy_models import EligibilityResult

        from policy.models.proof import ProofVerificationResult

    except ImportError as exc:

        raise CorroborationDependencyError(

            "Authoritative verification models unavailable"

        ) from exc



    if type(result) is not EligibilityResult:

        raise CorroborationDependencyError(

            "Unexpected Stage one eligibility result type"

        )



    if result.eligible is not True:

        raise CorroborationDependencyError(

            "Stage one eligibility was not established"

        )



    verification = result.verification



    if type(verification) is not ProofVerificationResult:

        raise CorroborationDependencyError(

            "Authoritative live verification unavailable"

        )



    _require_successful_stage_one_verification(verification)



    if (

        verification.verification_mode != "REAL_MIDNIGHT"

        or verification.context_binding.context_version != 1

    ):

        raise CorroborationDependencyError(

            "Genuine native Midnight verification required"

        )



    return verification





def _authoritative_corroboration_policy_arguments(*, context, submitted_proof):

    """Translate Person 4 context into Person 5 policy arguments."""

    request_context = context['request_context']

    if 'request_id' in context and context['request_id'] != request_context['requestId']:

        raise CorroborationDependencyError('Prepared corroboration request identity is inconsistent')

    request = context['request_context']

    policy_version = request['policyVersion']

    if type(policy_version) is not int or policy_version < 1:

        raise CorroborationDependencyError('Invalid authoritative request policy version')

    if submitted_proof.policy_version != policy_version:

        raise CorroborationError('INVALID_REQUEST', 'Submitted proof policy version mismatch')

    return {'circle_id': request['circleId'], 'member_id': context['member']['memberId'], 'action': 'CORROBORATE', 'requester_id': request['requesterId'], 'request_id': request['requestId'], 'expected_sender_id': request['expectedSenderId'], 'device_id': context['authenticated_device_id'], 'proof': submitted_proof, 'received_at': context['received_at'], 'submission_id': context['submission_id'], 'response': context['response']}







def _require_authoritative_corroboration_eligibility(

    result,

    *,

    context,

):

    """Preserve domain refusals and reject inconsistent policy context."""



    try:

        from policy.models.policy_models import EligibilityResult

    except ImportError as exc:

        raise CorroborationDependencyError(

            "Authoritative eligibility model unavailable"

        ) from exc



    if type(result) is not EligibilityResult:

        raise CorroborationDependencyError(

            "Unexpected authoritative eligibility result"

        )



    if result.eligible is not True:

        reason = result.reason_code



        if not isinstance(reason, str) or not reason.strip():

            raise CorroborationDependencyError(

                "Authoritative eligibility refusal missing reason"

            )



        if reason == "DEPENDENCY_UNAVAILABLE":

            raise CorroborationDependencyError(

                "Authoritative eligibility dependency unavailable"

            )



        # Preserve recognised lifecycle refusal semantics.

        if reason in {

            "REQUEST_CANCELLED",

            "REQUEST_EXPIRED",

            "DUPLICATE_MEMBER",

            "ACCESS_DENIED",

        }:

            raise CorroborationError(

                reason,

                "Authoritative eligibility refused corroboration",

            )



        # Unknown policy refusal codes remain fail closed.

        raise CorroborationError(

            (reason if reason in ('CORROBORATION_LOCKED', 'DECISION_ALREADY_ACCEPTED', 'POLICY_NOT_FOUND', 'PROOF_INVALID', 'PROOF_WRONG_CONTEXT', 'REQUEST_NOT_FOUND', 'VERIFIER_UNAVAILABLE') else "ACCESS_DENIED"),

            "Authoritative policy refused corroboration: " + reason,

        )



    request = context["request_context"]



    expected = {

        "submission_id": context["submission_id"],

        "received_at": context["received_at"],

        "request_id": request["requestId"],

        "circle_id": request["circleId"],

        "member_id": context["member"]["memberId"],

        "device_id": context["authenticated_device_id"],

        "requester_id": request["requesterId"],

        "expected_sender_id": request["expectedSenderId"],

        "request_hash": request["requestHash"],

        "policy_version": request["policyVersion"],

        "action": "CORROBORATE",

        "response": context["response"],

    }



    for field, value in expected.items():

        actual = getattr(result, field, None)



        if type(actual) is not type(value) or actual != value:

            raise CorroborationDependencyError(

                "Authoritative eligibility context mismatch: " + field

            )



    return result





def _authoritative_corroboration_stage_one(

    *,

    dependencies,

    prepared,

    submitted_proof,

):

    """Call the authoritative eligibility and proof service."""

    arguments = _authoritative_corroboration_policy_arguments(

        context=prepared,

        submitted_proof=submitted_proof,

    )



    try:

        result = dependencies["check_eligibility"](**arguments)

    except RuntimeError as exc:

        if str(exc) != (

            "policy service is not configured; call configure() first"

        ):

            raise

        raise CorroborationDependencyError(

            "Authoritative policy service is not configured"

        ) from exc



    _require_authoritative_corroboration_eligibility(

        result,

        context=prepared,

    )



    return _extract_authoritative_stage_one_verification(result)





def _authoritative_corroboration_proof_persistence(

    *,

    dependencies,

    submission_id,

    received_at,

    submitted_proof,

    verification_result,

    prepared,

):

    """Persist through Person 5 without replacing live provenance."""

    return dependencies["save_proof_record"](

        submission_id=submission_id,

        received_at=received_at,

        proof=submitted_proof,

        verification=verification_result,

        connection=None,

    )






def _validate_authoritative_stored_corroboration_context(
    *,
    stored_proof,
    prepared,
):
    """Validate durable identity against authoritative preparation.

    This establishes context consistency only. Current credential
    validity and live verifier provenance require independent
    authoritative verification.
    """
    _require_authoritative_stored_proof_type(stored_proof)

    try:
        request = prepared["request_context"]
        challenge = prepared["challenge_context"]
        member = prepared["member"]
        binding = stored_proof.context_binding

        expected = {
            "circle_id": request["circleId"],
            "action": "CORROBORATE",
            "request_id": request["requestId"],
            "request_hash": request["requestHash"],
            "member_id": member["memberId"],
            "device_id": prepared["authenticated_device_id"],
            "challenge_id": challenge["challengeId"],
            "challenge_commitment": challenge["challengeCommitment"],
            "policy_version": request["policyVersion"],
            "response": prepared["response"],
        }

        if (
            stored_proof.submission_id != prepared["submission_id"]
            or stored_proof.received_at != prepared["received_at"]
        ):
            raise CorroborationError(
                "INVALID_REQUEST",
                "Stored corroboration submission identity mismatch",
            )

        if (
            member["userId"] != prepared["authenticated_user_id"]
            or member["circleId"] != request["circleId"]
        ):
            raise CorroborationDependencyError(
                "Prepared membership identity is inconsistent"
            )

        if (
            challenge["requestId"] != request["requestId"]
            or challenge["requestHash"] != request["requestHash"]
            or challenge["requesterId"] != request["requesterId"]
            or challenge["expectedSenderId"]
                != request["expectedSenderId"]
        ):
            raise CorroborationDependencyError(
                "Prepared challenge identity is inconsistent"
            )

        if (
            "request_id" in prepared
            and prepared["request_id"] != request["requestId"]
        ):
            raise CorroborationDependencyError(
                "Prepared request identity is inconsistent"
            )

        if binding.context_version == 1:
            expected.update({
                "requester_id": request["requesterId"],
                "expected_sender_id": request["expectedSenderId"],
                "expires_at": challenge["expiresAt"],
            })

            if stored_proof.verification_mode != "REAL_MIDNIGHT":
                raise CorroborationDependencyError(
                    "Native stored proof mode is invalid"
                )

            from policy.midnight.context import context_digest
            from policy.midnight.proof_engine import (
                VERIFIER_KEY_SHA256,
            )

            if (
                stored_proof.context_digest
                    != context_digest(binding.as_context())
                or stored_proof.verifier_key_sha256
                    != VERIFIER_KEY_SHA256
            ):
                raise CorroborationDependencyError(
                    "Native stored proof metadata is inconsistent"
                )

        elif binding.context_version == 0:
            if (
                stored_proof.context_digest is not None
                or stored_proof.verifier_key_sha256 is not None
            ):
                raise CorroborationDependencyError(
                    "Legacy stored proof metadata is inconsistent"
                )

        else:
            raise CorroborationDependencyError(
                "Unsupported stored proof context version"
            )

        for field, value in expected.items():
            actual = getattr(binding, field)

            if type(actual) is not type(value) or actual != value:
                raise CorroborationError(
                    "INVALID_REQUEST",
                    "Stored corroboration context mismatch: " + field,
                )

    except (KeyError, AttributeError, TypeError, ValueError) as exc:
        raise CorroborationDependencyError(
            "Incomplete authoritative stored corroboration context"
        ) from exc

    return True




from contextvars import ContextVar as _CorroborationContextVar

_corroboration_transaction_guards = _CorroborationContextVar(
    "corroboration_transaction_guards", default=()
)


def _call_with_corroboration_transaction_prevention(
    *,
    connection,
    operation,
):
    """Prevent accidental transaction control across nested operations."""
    if not connection.in_transaction:
        raise CorroborationDependencyError(
            "Active acceptance transaction required"
        )

    active = _corroboration_transaction_guards.get()

    def invoke(denied):
        try:
            result = operation()

        except Exception as exc:
            if denied:
                raise CorroborationDependencyError(
                    "Acceptance transaction was interrupted: "
                    "unauthorized transaction control prevented"
                ) from exc

            raise

        if denied:
            raise CorroborationDependencyError(
                "Acceptance transaction was interrupted: "
                "unauthorized transaction control prevented"
            )

        if not connection.in_transaction:
            raise CorroborationDependencyError(
                "Acceptance transaction was interrupted"
            )

        return result

    for guarded_connection, denied in active:
        if guarded_connection is connection:
            # Never replace or remove an existing outer authorizer.
            return invoke(denied)

    denied = []

    def authorize(action, arg1, arg2, database, trigger):
        if action == sqlite3.SQLITE_TRANSACTION:
            denied.append(arg1)
            return sqlite3.SQLITE_DENY

        return sqlite3.SQLITE_OK

    token = _corroboration_transaction_guards.set(
        active + ((connection, denied),)
    )

    try:
        connection.set_authorizer(authorize)

        try:
            return invoke(denied)

        finally:
            connection.set_authorizer(None)

    finally:
        _corroboration_transaction_guards.reset(token)


def _call_in_uninterrupted_corroboration_transaction(
    *,
    connection,
    operation,
):
    """Detect loss of the caller's original transaction.

    The operation must never commit, roll back or replace the
    caller-owned transaction.
    """
    from uuid import uuid4

    if not connection.in_transaction:
        raise CorroborationDependencyError(
            "Active acceptance transaction required"
        )

    marker = "corroboration_guard_" + uuid4().hex

    connection.execute("SAVEPOINT " + marker)

    try:
        result = _call_with_corroboration_transaction_prevention(connection=connection, operation=operation)

    except BaseException:
        try:
            connection.execute(
                "ROLLBACK TO SAVEPOINT " + marker
            )
            connection.execute(
                "RELEASE SAVEPOINT " + marker
            )

        except sqlite3.Error as exc:
            raise CorroborationDependencyError(
                "Acceptance caller transaction was interrupted"
            ) from exc

        raise

    try:
        connection.execute(
            "RELEASE SAVEPOINT " + marker
        )

    except sqlite3.Error as exc:
        raise CorroborationDependencyError(
            "Acceptance caller transaction was interrupted"
        ) from exc

    if not connection.in_transaction:
        raise CorroborationDependencyError(
            "Acceptance caller transaction was interrupted"
        )

    return result


def _authoritative_corroboration_stage_two(

    *,

    dependencies,

    context,

    submitted_proof,

    stored_proof,

    live_verification,

    require_preverified_proof,

    connection,

):

    """Revalidate through Person 5 using the exact live result."""

    try:

        from policy.models.policy_models import EligibilityResult

        from policy.models.proof import ProofVerificationResult

    except ImportError as exc:

        raise CorroborationDependencyError(

            "Authoritative Stage two models unavailable"

        ) from exc



    if require_preverified_proof is not True:

        raise CorroborationDependencyError(

            "Preverified proof is mandatory"

        )



    if not connection.in_transaction:

        raise CorroborationDependencyError(

            "Active acceptance transaction required"

        )



    if type(live_verification) is not ProofVerificationResult:

        raise CorroborationDependencyError(

            "Unexpected live verification type"

        )



    if (

        live_verification.verification_mode != "REAL_MIDNIGHT"

        or live_verification.context_binding.context_version != 1

    ):

        raise CorroborationDependencyError(

            "Genuine native Midnight verification required"

        )



    _require_authoritative_stored_proof_type(stored_proof)



    _require_live_durable_consistency(

        live_verification=live_verification,

        stored_proof=stored_proof,

    )



    arguments = _authoritative_corroboration_policy_arguments(

        context=context,

        submitted_proof=submitted_proof,

    )



    result = _call_in_uninterrupted_corroboration_transaction(
        connection=connection,
        operation=lambda: dependencies["check_eligibility"](
            **arguments,
            verified_proof=live_verification,
            require_preverified_proof=True,
            connection=connection,
        ),
    )



    if type(result) is not EligibilityResult:

        raise CorroborationDependencyError(

            "Unexpected Stage two eligibility result type"

        )



    _require_authoritative_corroboration_eligibility(

        result,

        context=context,

    )



    _require_successful_stage_two_eligibility(result)



    if result.verification is not live_verification:

        raise CorroborationDependencyError(

            "Stage two verification identity changed"

        )



    if not connection.in_transaction:

        raise CorroborationDependencyError(

            "Stage two ended acceptance transaction"

        )



    return result





def _validate_stored_corroboration_proof(

    *,

    stored_proof,

    submission_id,

    received_at,

    submitted_proof,

):

    """Validate durable metadata, not live verifier provenance."""



    _require_authoritative_stored_proof_type(stored_proof)



    fields = (

        "submission_id",

        "proof_ref",

        "received_at",

        "proof",

        "proof_digest",

        "verification_status",

        "verification_mode",

        "verified_at",

        "context_binding",

        "context_digest",

        "verifier_key_sha256",

    )



    if stored_proof is None or any(

        not hasattr(stored_proof, field)

        for field in fields

    ):

        raise CorroborationDependencyError(

            "Incomplete authoritative stored proof"

        )



    if stored_proof.submission_id != submission_id:

        raise CorroborationDependencyError(

            "Stored proof submission identity mismatch"

        )



    if stored_proof.received_at != received_at:

        raise CorroborationError(

            "INVALID_REQUEST",

            "Submission timestamp conflicts with stored proof",

        )



    if stored_proof.proof != submitted_proof.proof:

        raise CorroborationError(

            "INVALID_REQUEST",

            "Submitted proof conflicts with stored proof",

        )



    binding = stored_proof.context_binding



    if binding is None:

        raise CorroborationDependencyError(

            "Stored proof context unavailable"

        )



    for field in (

        "circle_id",

        "action",

        "request_id",

        "request_hash",

        "challenge_id",

        "challenge_commitment",

        "policy_version",

        "response",

    ):

        expected = getattr(submitted_proof, field, None)

        actual = getattr(binding, field, None)



        if type(actual) is not type(expected) or actual != expected:

            raise CorroborationError(

                "INVALID_REQUEST",

                f"Stored proof context conflicts: {field}",

            )



    if (

        not isinstance(stored_proof.proof_ref, str)

        or not stored_proof.proof_ref.strip()

        or stored_proof.verification_status != "VERIFIED"

        or not isinstance(stored_proof.verification_mode, str)

        or not stored_proof.verification_mode.strip()

    ):

        raise CorroborationDependencyError(

            "Invalid stored verification metadata"

        )



    for value in (

        stored_proof.received_at,

        stored_proof.verified_at,

    ):

        if (

            not isinstance(value, datetime)

            or value.tzinfo is None

            or value.utcoffset() != timezone.utc.utcoffset(value)

            or value.microsecond != 0

        ):

            raise CorroborationDependencyError(

                "Invalid durable proof timestamp"

            )



    if stored_proof.verified_at < stored_proof.received_at:

        raise CorroborationDependencyError(

            "Invalid durable proof timestamp ordering"

        )



    try:

        digest = _load_authoritative_bound_proof_digest()(

            stored_proof.proof,

            binding,

        )

    except (TypeError, ValueError) as exc:

        raise CorroborationDependencyError(

            "Authoritative proof digest validation failed"

        ) from exc



    if (

        not isinstance(digest, str)

        or re.fullmatch(r"[0-9a-f]{64}", digest) is None

        or stored_proof.proof_digest != digest

    ):

        raise CorroborationDependencyError(

            "Stored proof digest mismatch"

        )



    return stored_proof





def _retrieve_existing_corroboration_proof(

    *,

    dependencies,

    submission_id,

    received_at,

    submitted_proof,

):

    """Retrieve an existing proof without accepting evidence."""



    stored_proof = dependencies[

        "get_proof_by_submission_id"

    ](submission_id)



    if stored_proof is None:

        return None



    return _validate_stored_corroboration_proof(

        stored_proof=stored_proof,

        submission_id=submission_id,

        received_at=received_at,

        submitted_proof=submitted_proof,

    )







# 77.12A.3: Durable proof preparation





# 77.14A-C: Acceptance integrity safeguards



def _require_successful_stage_one_verification(result):

    """Enforce the internal trusted verification adapter contract."""



    if result is None:

        raise CorroborationDependencyError(

            "Stage one returned no verified proof"

        )



    if isinstance(result, dict):

        if "verified" in result:

            successful = result["verified"] is True

        else:

            successful = result.get("status") == "VERIFIED"

    else:

        status = getattr(result, "status", None)

        status = getattr(status, "value", status)

        successful = status == "VERIFIED"



    if not successful:

        raise CorroborationDependencyError(

            "Stage one did not establish successful proof verification"

        )





def _require_successful_stage_two_eligibility(result):

    """Require explicit eligibility before acceptance."""



    if result is None:

        raise CorroborationDependencyError(

            "Stage two returned no eligibility result"

        )



    if isinstance(result, dict):

        eligible = result.get("eligible")

    else:

        eligible = getattr(result, "eligible", None)



    if eligible is not True:

        raise CorroborationDependencyError(

            "Stage two did not establish successful eligibility"

        )





def _durable_proof_identity(record):

    """Snapshot immutable durable metadata, including original time."""

    return deepcopy(tuple(

        getattr(record, field)

        for field in (

            "submission_id",

            "proof_ref",

            "received_at",

            "proof",

            "proof_digest",

            "verification_status",

            "verification_mode",

            "verified_at",

            "context_binding",

            "context_digest",

            "verifier_key_sha256",

        )

    ))





def _live_verification_metadata(result):

    """Snapshot metadata without copying the service-issued object."""

    _require_successful_stage_one_verification(result)



    fields = (

        "status",

        "reason_code",

        "proof_ref",

        "proof_digest",

        "verification_mode",

        "verified_at",

        "context_binding",

    )



    if any(not hasattr(result, field) for field in fields):

        raise CorroborationDependencyError(

            "Incomplete live verification result"

        )



    return deepcopy(tuple(

        getattr(result, field) for field in fields

    ))





def _require_live_durable_consistency(

    *,

    live_verification,

    stored_proof,

):

    """Check consistency; this does not establish cryptographic provenance."""



    _require_successful_stage_one_verification(

        live_verification

    )



    for field in (

        "proof_ref",

        "proof_digest",

        "verification_mode",

        "context_binding",

    ):

        if getattr(live_verification, field, None) != getattr(

            stored_proof, field

        ):

            raise CorroborationDependencyError(

                f"Live and durable proof mismatch: {field}"

            )



    if live_verification.reason_code is not None:

        raise CorroborationDependencyError(

            "Unexpected successful verification reason"

        )



    timestamp = live_verification.verified_at



    if (

        not isinstance(timestamp, datetime)

        or timestamp.tzinfo is None

        or timestamp.utcoffset() != timezone.utc.utcoffset(timestamp)

        or timestamp.microsecond != 0

        or timestamp < stored_proof.received_at

    ):

        raise CorroborationDependencyError(

            "Invalid live verification timestamp"

        )



def _prepare_durable_corroboration_proof(

    *,

    dependencies,

    prepared,

    submitted_proof,

    verify_stage_one,

    persist_verified_proof,

    validate_stored_context,

):

    """Prepare durable proof and separate live verification provenance."""



    submission_id = prepared["submission_id"]

    received_at = prepared["received_at"]



    identity = {

        "submission_id": submission_id,

        "received_at": received_at,

        "submitted_proof": submitted_proof,

    }



    existing = _retrieve_existing_corroboration_proof(

        dependencies=dependencies,

        **identity,

    )



    original_identity = None



    if existing is not None:

        if validate_stored_context(

            stored_proof=existing,

            prepared=prepared,

        ) is not True:

            raise CorroborationDependencyError(

                "Stored proof context validation failed"

            )



        original_identity = _durable_proof_identity(existing)



    # Existing durable metadata never substitutes for live verification.

    verified = verify_stage_one(

        prepared=prepared,

        submitted_proof=submitted_proof,

    )



    live_snapshot = _live_verification_metadata(verified)



    if existing is not None:

        _require_live_durable_consistency(

            live_verification=verified,

            stored_proof=existing,

        )



    stored = persist_verified_proof(

        submission_id=submission_id,

        received_at=received_at,

        submitted_proof=submitted_proof,

        verification_result=verified,

        prepared=prepared,

    )



    stored = _validate_stored_corroboration_proof(

        stored_proof=stored,

        **identity,

    )



    if _live_verification_metadata(verified) != live_snapshot:

        raise CorroborationDependencyError(

            "Live verification mutated during persistence"

        )



    _require_live_durable_consistency(

        live_verification=verified,

        stored_proof=stored,

    )



    stored_identity = _durable_proof_identity(stored)



    if (

        original_identity is not None

        and stored_identity != original_identity

    ):

        raise CorroborationDependencyError(

            "Original durable proof identity changed"

        )



    if validate_stored_context(

        stored_proof=stored,

        prepared=prepared,

    ) is not True:

        raise CorroborationDependencyError(

            "Persisted proof context validation failed"

        )



    durable = _retrieve_existing_corroboration_proof(

        dependencies=dependencies,

        **identity,

    )



    if durable is None:

        raise CorroborationDependencyError(

            "Persisted proof is not independently retrievable"

        )



    if _durable_proof_identity(durable) != stored_identity:

        raise CorroborationDependencyError(

            "Persisted proof identity is inconsistent"

        )



    if validate_stored_context(

        stored_proof=durable,

        prepared=prepared,

    ) is not True:

        raise CorroborationDependencyError(

            "Durable proof context validation failed"

        )



    if (

        _live_verification_metadata(verified) != live_snapshot

        or _durable_proof_identity(durable) != stored_identity

    ):

        raise CorroborationDependencyError(

            "Verification or durable metadata mutated"

        )



    _require_live_durable_consistency(

        live_verification=verified,

        stored_proof=durable,

    )



    return durable, verified







# 77.12B-C: Acceptance transaction orchestration



def _execute_corroboration_acceptance(

    *,

    submission_id,

    received_at,

    authenticated_user_id,

    authenticated_device_id,

    request_id,

    response,

    proof,

    dependencies,

    verify_stage_one,

    persist_verified_proof,

    validate_stored_context,

    verify_stage_two,

    persist_policy_acceptance,

    resolve_accepted_retry,
    require_historical_references=False,
    validate_acceptance_session=None,

):

    """Coordinate proof preparation and atomic acceptance.



    Policy adapters must consume authoritative Person 5

    services and reject invalid or inconsistent results.

    """



    validate_corroboration_submission_inputs(

        submission_id=submission_id,

        received_at=received_at,

        authenticated_user_id=authenticated_user_id,

        authenticated_device_id=authenticated_device_id,

        request_id=request_id,

        response=response,

    )



    if proof is None:

        raise CorroborationError(

            "PROOF_INVALID",

            "A Midnight proof is required",

        )



    retry_inputs = {

        "submission_id": submission_id,

        "received_at": received_at,

        "authenticated_user_id": authenticated_user_id,

        "authenticated_device_id": authenticated_device_id,

        "request_id": request_id,

        "response": response,

        "proof": proof,

    }



    # Check accepted submissions before applying current

    # lifecycle or eligibility restrictions.

    connection = database.get_connection()



    try:

        connection.execute("PRAGMA query_only = ON")

        connection.execute("BEGIN")



        existing = resolve_accepted_retry(

            **retry_inputs,

            connection=connection,

        )



        if existing is not None:

            return deepcopy(existing)



    finally:

        try:

            if connection.in_transaction:

                connection.rollback()

        finally:

            connection.close()



    # 77.14D: Concurrent accepted retry protection

    try:

        prepared = _prepare_corroboration_stage_one(

            **retry_inputs,

        )



    except CorroborationError:

        # Another execution may have committed this exact

        # submission after our initial accepted retry lookup.

        retry_connection = database.get_connection()



        try:

            retry_connection.execute("PRAGMA query_only = ON")

            retry_connection.execute("BEGIN")



            existing = resolve_accepted_retry(

                **retry_inputs,

                connection=retry_connection,

            )



            if existing is not None:

                return deepcopy(existing)



        finally:

            try:

                if retry_connection.in_transaction:

                    retry_connection.rollback()

            finally:

                retry_connection.close()



        # No accepted retry exists. Preserve the original refusal.

        raise



    # Proof persistence must finish before BEGIN IMMEDIATE.

    stored_proof, live_verification = _prepare_durable_corroboration_proof(

        dependencies=dependencies,

        prepared=prepared,

        submitted_proof=proof,

        verify_stage_one=verify_stage_one,

        persist_verified_proof=persist_verified_proof,

        validate_stored_context=validate_stored_context,

    )



    with database.transaction() as connection:

        def acceptance_operation():


            # Prevent concurrent submissions from creating

            # duplicate accepted policy decisions or evidence.

            existing = resolve_accepted_retry(

                **retry_inputs,

                connection=connection,

            )



            if existing is not None:

                result = deepcopy(existing)



            else:

                context = _revalidate_corroboration_stage_two(

                    prepared=prepared,

                    proof=proof,

                    connection=connection,

                )



                eligibility = verify_stage_two(

                    context=context,

                    stored_proof=stored_proof,

                    live_verification=live_verification,

                    require_preverified_proof=True,

                    connection=connection,

                )



                _require_successful_stage_two_eligibility(

                    eligibility

                )



                if not connection.in_transaction:

                    raise CorroborationDependencyError(

                        "Stage two ended acceptance transaction"

                    )



                history = None
                signing_options = {}

                if require_historical_references:
                    from app.corroboration_acceptance_history import (
                        capture_acceptance_history,
                        persist_acceptance_history,
                    )

                    signing_options["historical_references"] = {}


                if validate_acceptance_session is not None:
                    validate_acceptance_session(
                        connection=connection,
                    )

                verified_evidence = (
                    _sign_and_verify_corroboration_stage_two(
                        context=context,
                        connection=connection,
                        **signing_options,
                    )
                )



                expires_at = context[

                    "challenge_context"

                ]["expiresAt"]



                accepted_at = (
                    _require_corroboration_acceptance_deadline(
                        expires_at=expires_at,
                        connection=connection,
                    )
                )

                policy_accepted_at = accepted_at

                if require_historical_references:
                    try:
                        history = capture_acceptance_history(
                            context=context,
                            stored_proof=stored_proof,
                            verified_evidence=verified_evidence,
                            historical_references=signing_options[
                                "historical_references"
                            ],
                            connection=connection,
                        )
                    except CorroborationError:
                        raise
                    except Exception as exc:
                        raise CorroborationDependencyError(
                            "Historical acceptance capture failed"
                        ) from exc

                    policy_accepted_at = history["acceptedAt"]

                    accepted_at = format_timestamp(
                        policy_accepted_at
                    )

                    _require_corroboration_acceptance_deadline(
                        expires_at=expires_at,
                        connection=connection,
                    )




                if validate_acceptance_session is not None:
                    validate_acceptance_session(
                        connection=connection,
                    )

                policy_decision_id = persist_policy_acceptance(context=context, eligibility=eligibility, stored_proof=stored_proof, accepted_at=policy_accepted_at, connection=connection)



                if (

                    not isinstance(policy_decision_id, str)

                    or not policy_decision_id.strip()

                ):

                    raise CorroborationDependencyError(

                        "Invalid accepted policy decision identity"

                    )



                if not connection.in_transaction:

                    raise CorroborationDependencyError(

                        "Policy adapter ended acceptance transaction"

                    )



                evidence = (

                    _persist_accepted_corroboration_stage_two(

                        context=context,

                        verified_evidence=verified_evidence,

                        policy_decision_id=policy_decision_id,

                        accepted_at=accepted_at,

                        connection=connection,

                    )

                )

                if require_historical_references:
                    if history is None:
                        raise CorroborationDependencyError(
                            "Historical acceptance references unavailable"
                        )

                    try:
                        persist_acceptance_history(
                            policy_decision_id=policy_decision_id,
                            history=history,
                            connection=connection,
                        )
                    except CorroborationError:
                        raise
                    except Exception as exc:
                        raise CorroborationDependencyError(
                            "Historical acceptance persistence failed"
                        ) from exc

                    if not connection.in_transaction:
                        raise CorroborationDependencyError(
                            "Historical persistence ended acceptance transaction"
                        )



                result = _build_corroboration_acceptance_result(

                    submission_id=submission_id,

                    accepted_evidence=evidence,

                )



                _require_corroboration_acceptance_deadline(

                    expires_at=expires_at,

                    connection=connection,

                )

            return result

        result = _call_in_uninterrupted_corroboration_transaction(
            connection=connection,
            operation=acceptance_operation,
        )


    # The transaction context has committed successfully.

    return deepcopy(result)







def _authoritative_corroboration_policy_persistence(

    *,

    dependencies,

    context,

    eligibility,

    stored_proof,

    accepted_at,

    connection,

):

    """Record authoritative policy acceptance in the caller's transaction."""



    try:

        from policy.models.policy_models import (

            EligibilityResult,

            PolicyDecisionRecord,

        )

    except ImportError as exc:

        raise CorroborationDependencyError(

            "Authoritative policy decision models unavailable"

        ) from exc



    if not connection.in_transaction:

        raise CorroborationDependencyError(

            "Active acceptance transaction required"

        )



    if type(eligibility) is not EligibilityResult:

        raise CorroborationDependencyError(

            "Unexpected authoritative eligibility result"

        )



    _require_successful_stage_two_eligibility(eligibility)



    _require_authoritative_stored_proof_type(stored_proof)



    if (

        eligibility.submission_id != context["submission_id"]

        or eligibility.proof_ref != stored_proof.proof_ref

        or eligibility.proof_digest != stored_proof.proof_digest

        or eligibility.received_at != context["received_at"]

    ):

        raise CorroborationDependencyError(

            "Policy acceptance identity mismatch"

        )



    if isinstance(accepted_at, str):

        accepted_time = parse_timestamp(accepted_at)

    else:

        accepted_time = accepted_at



    if (

        not isinstance(accepted_time, datetime)

        or accepted_time.tzinfo is None

        or accepted_time.utcoffset() != timezone.utc.utcoffset(

            accepted_time

        )


    ):

        raise CorroborationDependencyError(

            "Invalid policy acceptance timestamp"

        )



    record = _call_in_uninterrupted_corroboration_transaction(
        connection=connection,
        operation=lambda: dependencies[
            "record_accepted_policy_decision"
        ](
            connection=connection,
            result=eligibility,
            received_at=context["received_at"],
            accepted_at=accepted_time,
        ),
    )



    if type(record) is not PolicyDecisionRecord:

        raise CorroborationDependencyError(

            "Unexpected authoritative policy decision record"

        )



    if not connection.in_transaction:

        raise CorroborationDependencyError(

            "Policy persistence ended acceptance transaction"

        )



    decision_id = record.policy_decision_id



    if not isinstance(decision_id, str) or not decision_id.strip():

        raise CorroborationDependencyError(

            "Invalid authoritative policy decision identity"

        )



    return decision_id






def _execute_authoritative_corroboration_acceptance(
    *,
    submission_id,
    received_at,
    authenticated_user_id,
    authenticated_device_id,
    request_id,
    response,
    proof,
):
    """Compose authoritative acceptance dependencies internally.

    This remains an internal integration entry point.
    It does not activate public acceptance.
    """
    from functools import partial

    dependencies = _load_corroboration_policy_dependencies()

    return _execute_corroboration_acceptance(submission_id=submission_id, received_at=received_at, authenticated_user_id=authenticated_user_id, authenticated_device_id=authenticated_device_id, request_id=request_id, response=response, proof=proof, dependencies=dependencies, verify_stage_one=partial(_authoritative_corroboration_stage_one, dependencies=dependencies), persist_verified_proof=partial(_authoritative_corroboration_proof_persistence, dependencies=dependencies), validate_stored_context=_validate_authoritative_stored_corroboration_context, verify_stage_two=partial(_authoritative_corroboration_stage_two, dependencies=dependencies, submitted_proof=proof), persist_policy_acceptance=partial(_authoritative_corroboration_policy_persistence, dependencies=dependencies), resolve_accepted_retry=partial(_resolve_authoritative_accepted_corroboration_retry, dependencies=dependencies), require_historical_references=True)




def accept_corroboration(

    *,

    submission_id: str,

    received_at: datetime,

    authenticated_user_id: str,

    authenticated_device_id: str,

    request_id: str,

    response: str,

    proof: "MidnightProofSubmission",

) -> dict[str, Any]:

    """

    Accept a corroboration using authoritative dependencies.



    Preserve the original HTTP submission identity and time

    throughout internal retries.



    Successful acceptance requires committed policy and

    corroboration evidence records.

    """



    validate_corroboration_submission_inputs(

        submission_id=submission_id,

        received_at=received_at,

        authenticated_user_id=authenticated_user_id,

        authenticated_device_id=authenticated_device_id,

        request_id=request_id,

        response=response,

    )



    if proof is None:

        raise CorroborationError(

            "PROOF_INVALID",

            "A Midnight proof is required",

        )



    # Fail closed until the authoritative acceptance

    # workflow is connected.



    raise CorroborationError(

        "INTEGRATION_PENDING",

        "Corroboration acceptance integration is pending",

    )



def _build_corroboration_acceptance_result(

    *,

    submission_id: str,

    accepted_evidence: dict[str, Any],

) -> dict[str, Any]:

    """

    Format an already accepted corroboration record.



    The acceptance workflow must only expose this result

    after the authoritative transaction has committed.



    This helper does not verify proofs, persist evidence

    or establish acceptance independently.

    """



    required_fields = {

        "signedPayload",

        "signature",

        "verified",

        "eligible",

        "receivedAt",

        "acceptedAt",

        "policyDecisionId",

    }



    if (

        not isinstance(accepted_evidence, dict)

        or set(accepted_evidence) != required_fields

    ):

        raise CorroborationDependencyError(

            "Invalid accepted evidence structure"

        )



    if (

        accepted_evidence["verified"] is not True

        or accepted_evidence["eligible"] is not True

    ):

        raise CorroborationDependencyError(

            "Evidence is not verified and eligible"

        )



    payload = accepted_evidence["signedPayload"]



    if (

        not isinstance(payload, dict)

        or payload.get("decision") != "CORROBORATED"

        or payload.get("response") not in (

            "SUPPORTS_REQUEST",

            "RAISES_CONCERN",

        )

    ):

        raise CorroborationDependencyError(

            "Invalid accepted corroboration payload"

        )



    request_id = payload.get("requestId")



    if (

        not isinstance(request_id, str)

        or not request_id.strip()

    ):

        raise CorroborationDependencyError(

            "Missing accepted request identifier"

        )



    for field in (

        "signature",

        "policyDecisionId",

    ):

        value = accepted_evidence[field]



        if (

            not isinstance(value, str)

            or not value.strip()

        ):

            raise CorroborationDependencyError(

                f"Missing accepted evidence field: {field}"

            )



    try:

        signed_at = parse_timestamp(

            payload["signedAt"]

        )

        received_at = parse_timestamp(

            accepted_evidence["receivedAt"]

        )

        accepted_at = parse_timestamp(

            accepted_evidence["acceptedAt"]

        )

        expires_at = parse_timestamp(

            payload["expiresAt"]

        )



    except (KeyError, ValueError, TypeError) as exc:

        raise CorroborationDependencyError(

            "Invalid accepted evidence timestamps"

        ) from exc



    if not (

        signed_at

        <= received_at

        <= accepted_at

        < expires_at

    ):

        raise CorroborationDependencyError(

            "Invalid acceptance timestamp ordering"

        )



    return {

        "success": True,

        "submissionId": submission_id,

        "requestId": request_id,

        "decision": "CORROBORATED",

        "response": payload["response"],

        "evidence": deepcopy(accepted_evidence),

    }


def _execute_session_bound_corroboration_acceptance(
    *,
    validate_session,
    **arguments,
):
    """Controlled session-bound acceptance entry point.

    The validator must be bound to the actual authenticated
    session by the authoritative authentication provider.
    """

    from .corroboration_session_boundary import (
        require_transactional_session,
    )

    if not callable(validate_session):
        raise CorroborationDependencyError(
            "Authoritative session validator unavailable"
        )

    original_resolver = arguments.get("resolve_accepted_retry")

    if not callable(original_resolver):
        raise CorroborationDependencyError(
            "Historical acceptance resolver unavailable"
        )

    user_id = arguments.get("authenticated_user_id")
    device_id = arguments.get("authenticated_device_id")

    def authenticated_resolver(**retry_arguments):
        connection = retry_arguments["connection"]

        if (
            retry_arguments.get("authenticated_user_id") != user_id
            or retry_arguments.get("authenticated_device_id") != device_id
        ):
            raise CorroborationDependencyError(
                "Session-bound acceptance identity changed"
            )

        require_transactional_session(
            connection=connection,
            validate_session=validate_session,
            authenticated_user_id=user_id,
            authenticated_device_id=device_id,
        )

        return original_resolver(**retry_arguments)


    def validate_acceptance_session(*, connection):
        require_transactional_session(
            connection=connection,
            validate_session=validate_session,
            authenticated_user_id=user_id,
            authenticated_device_id=device_id,
        )

    bound_arguments = dict(arguments)

    bound_arguments["validate_acceptance_session"] = (
        validate_acceptance_session
    )


    bound_arguments["resolve_accepted_retry"] = (
        authenticated_resolver
    )

    return _execute_corroboration_acceptance(
        **bound_arguments
    )


def _execute_session_bound_authoritative_corroboration_acceptance(*, validate_session, submission_id, received_at, authenticated_user_id, authenticated_device_id, request_id, response, proof):
    """Internal session-bound authoritative acceptance. Requires a trusted session-specific validator. Does not activate public acceptance."""
    if not callable(validate_session):
        raise CorroborationDependencyError('Authoritative session validator unavailable')
    from functools import partial
    dependencies = _load_corroboration_policy_dependencies()
    return _execute_session_bound_corroboration_acceptance(validate_session=validate_session, submission_id=submission_id, received_at=received_at, authenticated_user_id=authenticated_user_id, authenticated_device_id=authenticated_device_id, request_id=request_id, response=response, proof=proof, dependencies=dependencies, verify_stage_one=partial(_authoritative_corroboration_stage_one, dependencies=dependencies), persist_verified_proof=partial(_authoritative_corroboration_proof_persistence, dependencies=dependencies), validate_stored_context=_validate_authoritative_stored_corroboration_context, verify_stage_two=partial(_authoritative_corroboration_stage_two, dependencies=dependencies, submitted_proof=proof), persist_policy_acceptance=partial(_authoritative_corroboration_policy_persistence, dependencies=dependencies), resolve_accepted_retry=partial(_resolve_authoritative_accepted_corroboration_retry, dependencies=dependencies), require_historical_references=True)
