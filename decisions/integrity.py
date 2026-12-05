import hmac
import re

from shared.canonical import sha256_hash
from shared.schemas import DecisionError
from decisions.validation import DecisionValidationException


# Exactly 14 immutable fields agreed with Person 2
# in the Request & Challenge Integration Specification v5.
#
# Request hash, lifecycle status, early corroboration
# timestamps and other mutable fields are excluded.
IMMUTABLE_REQUEST_FIELDS = (
    "schemaVersion",
    "requestId",
    "circleId",
    "requesterId",
    "expectedSenderId",
    "channel",
    "requestType",
    "amountMinor",
    "currency",
    "recipientName",
    "destinationAccount",
    "description",
    "policyVersion",
    "createdAt",
)


def build_canonical_request_payload(request: dict) -> dict:
    """
    Extract exactly the 14 immutable fields used
    for request hashing under schema version 1.1.

    Missing fields are rejected instead of silently omitted.
    Explicit null values are preserved.
    """

    # 1. Require all immutable request fields.
    missing = [
        field
        for field in IMMUTABLE_REQUEST_FIELDS
        if field not in request
    ]

    if missing:
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # 2. Require the agreed request schema version.
    if request["schemaVersion"] != "1.1":
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # 3. Validate the authoritative policy version.
    policy_version = request["policyVersion"]

    if (
        type(policy_version) is not int
        or policy_version < 1
        or policy_version > 9007199254740991
    ):
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # 4. Extract only the immutable canonical fields.
    return {
        field: request[field]
        for field in IMMUTABLE_REQUEST_FIELDS
    }


def verify_request_integrity(
    request: dict,
    stored_request_hash: str,
) -> bool:
    """
    Verify the immutable request details against
    the authoritative stored request hash.

    Hash = SHA256(RFC8785_JCS(immutable_request_fields))
    """

    # 1. Validate the stored request hash format.
    if not isinstance(stored_request_hash, str):
        raise DecisionValidationException(
            DecisionError.REQUEST_HASH_MISMATCH
        )

    if not re.fullmatch(r"[0-9a-f]{64}", stored_request_hash):
        raise DecisionValidationException(
            DecisionError.REQUEST_HASH_MISMATCH
        )

    # 2. Extract the immutable canonical request.
    canonical_payload = build_canonical_request_payload(request)

    # 3. Recalculate the request hash.
    calculated_hash = sha256_hash(canonical_payload)

    # 4. Perform constant-time hash comparison.
    if not hmac.compare_digest(
        calculated_hash,
        stored_request_hash,
    ):
        raise DecisionValidationException(
            DecisionError.REQUEST_HASH_MISMATCH
        )

    return True