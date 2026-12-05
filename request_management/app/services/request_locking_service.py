"""
DeepProof - Request Locking and Hashing Service

Owner: Person 2
Reference: Integration Specification v5.4

Calculates the SHA-256 hash of the original
14 canonical request fields using RFC 8785.

Constructs locked requests and verifies their
cryptographic consistency.

Database persistence, authentication and
authoritative policy eligibility are handled
separately.
"""

import hmac
from typing import Any

from request_management.app.models.request import (
    CanonicalRequest,
    LockedRequest,
)

from request_management.app.services.canonicalisation_service import (
    sha256_hash,
)


# --------------------------------------------------
# 1. Canonical request field names
# --------------------------------------------------

CANONICAL_REQUEST_FIELDS = frozenset(
    {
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
    }
)


# --------------------------------------------------
# 2. Extract and validate canonical payload
# --------------------------------------------------

def get_canonical_payload(
    request: CanonicalRequest,
) -> dict[str, Any]:
    """
    Extract exactly the original 14 canonical
    request fields.

    Explicit null values are preserved.

    requestHash and lifecycle fields are excluded.

    Revalidation protects against invalid model
    values introduced through unchecked updates.
    """

    if not isinstance(request, CanonicalRequest):

        raise TypeError(
            "A canonical request model is required."
        )

    payload = {
        field: getattr(request, field)
        for field in CANONICAL_REQUEST_FIELDS
    }

    validated_request = CanonicalRequest.model_validate(
        payload
    )

    return validated_request.model_dump(
        mode="json",
        exclude_none=False,
    )


# --------------------------------------------------
# 3. Calculate canonical request hash
# --------------------------------------------------

def calculate_request_hash(
    request: CanonicalRequest,
) -> str:
    """
    Calculate the SHA-256 hash of the original
    14 canonical request fields.

    Returns a 64-character lowercase hexadecimal
    string.
    """

    canonical_payload = get_canonical_payload(
        request
    )

    return sha256_hash(canonical_payload)


# --------------------------------------------------
# 4. Construct immutable locked request
# --------------------------------------------------

def lock_request(
    request: CanonicalRequest,
) -> LockedRequest:
    """
    Construct a locked request containing the
    original canonical fields and requestHash.

    An already locked request must not be
    silently re-locked.
    """

    if isinstance(request, LockedRequest):

        raise TypeError(
            "An already locked request cannot "
            "be locked again."
        )

    canonical_payload = get_canonical_payload(
        request
    )

    request_hash = sha256_hash(
        canonical_payload
    )

    return LockedRequest(
        **canonical_payload,
        requestHash=request_hash,
    )


# --------------------------------------------------
# 5. Verify locked request integrity
# --------------------------------------------------

def verify_request_integrity(
    request: LockedRequest,
) -> bool:
    """
    Verify that the stored requestHash matches
    the hash of the original canonical fields.

    Returns True when the hashes match.

    Returns False when the hashes differ.

    Invalid request structures raise validation
    errors rather than being silently accepted.
    """

    if not isinstance(request, LockedRequest):

        raise TypeError(
            "A locked request model is required."
        )

    canonical_payload = get_canonical_payload(
        request
    )

    validated_request = LockedRequest.model_validate(
        {
            **canonical_payload,
            "requestHash": request.requestHash,
        }
    )

    computed_hash = sha256_hash(
        canonical_payload
    )

    return hmac.compare_digest(
        computed_hash,
        validated_request.requestHash,
    )
