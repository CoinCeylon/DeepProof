
"""
DeepProof - Challenge Generation Service

Owner: Person 2
Reference: Integration Specification v5.4
"""

import hashlib
import secrets

from datetime import datetime, timedelta
from uuid import uuid4

from request_management.app.models.challenge import (
    Challenge,
    CHALLENGE_EXPIRY_MINUTES,
    TIMESTAMP_FORMAT,
)

from request_management.app.models.request import (
    LockedRequest,
)

from request_management.app.services.request_locking_service import (
    verify_request_integrity,
)


CHALLENGE_SCHEMA_VERSION = "1.0"

CHALLENGE_RANDOM_BYTES = 16

CHALLENGE_DOMAIN_PREFIX = (
    b"DeepProof:challenge:v1:"
)


def generate_challenge_id() -> str:

    return f"ch_{uuid4()}"


def calculate_challenge_commitment(
    challenge_code_bytes: bytes,
) -> str:
    """
    Calculate the agreed domain-separated commitment.

    Hash the original random bytes, not their
    hexadecimal or Base64 representation.
    """

    if not isinstance(challenge_code_bytes, bytes):

        raise TypeError(
            "Challenge code must be bytes."
        )

    if len(challenge_code_bytes) != CHALLENGE_RANDOM_BYTES:

        raise ValueError(
            "Challenge code must contain exactly "
            "16 bytes."
        )

    return hashlib.sha256(
        CHALLENGE_DOMAIN_PREFIX
        + challenge_code_bytes
    ).hexdigest()


def generate_challenge_commitment() -> str:
    """
    Generate a secure random commitment.

    Raw random bytes are not returned, logged
    or persisted.
    """

    return calculate_challenge_commitment(
        secrets.token_bytes(
            CHALLENGE_RANDOM_BYTES
        )
    )


def build_challenge(
    request: LockedRequest,
) -> Challenge:
    """
    Construct a challenge bound to a locked request.

    The authoritative request creation timestamp
    is reused as the challenge issuance timestamp.

    Persistence and lifecycle transitions are
    handled separately.
    """

    if not isinstance(request, LockedRequest):

        raise TypeError(
            "A locked request is required."
        )

    if not verify_request_integrity(request):

        raise ValueError(
            "Request integrity verification failed."
        )

    issued_at = datetime.strptime(
        request.createdAt,
        TIMESTAMP_FORMAT,
    )

    expires_at = issued_at + timedelta(
        minutes=CHALLENGE_EXPIRY_MINUTES
    )

    return Challenge(
        schemaVersion=CHALLENGE_SCHEMA_VERSION,
        challengeId=generate_challenge_id(),
        requestId=request.requestId,
        requestHash=request.requestHash,
        requesterId=request.requesterId,
        expectedSenderId=request.expectedSenderId,
        challengeCommitment=(
            generate_challenge_commitment()
        ),
        issuedAt=request.createdAt,
        expiresAt=expires_at.strftime(
            TIMESTAMP_FORMAT
        ),
        state="issued",
    )
