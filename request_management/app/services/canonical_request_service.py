"""
DeepProof - Canonical Request Construction Service

Owner: Person 2
Reference: Integration Specification v5.4

Constructs the immutable 14-field canonical request
from validated client input and backend-owned values.

Hashing, persistence, authentication and authoritative
policy eligibility are handled separately.
"""

from collections.abc import Collection
from uuid import uuid4

from request_management.app.models.request import (
    CanonicalRequest,
    CreateRequestInput,
)

from request_management.app.services.request_validation_service import (
    validate_request_business_rules,
)


# --------------------------------------------------
# 1. Canonical request schema version
# --------------------------------------------------

REQUEST_SCHEMA_VERSION = "1.1"


# --------------------------------------------------
# 2. Request identifier generation
# --------------------------------------------------

def generate_request_id() -> str:
    """
    Generate a backend-owned request identifier
    using the agreed req_<UUID> format.
    """

    return f"req_{uuid4()}"


# --------------------------------------------------
# 3. Canonical request construction
# --------------------------------------------------

def build_canonical_request(
    request: CreateRequestInput,
    *,
    requester_id: str,
    policy_version: int,
    created_at: str,
    allowed_request_types: Collection[str],
    supported_currencies: Collection[str],
    recipient_required_types: Collection[str],
) -> CanonicalRequest:
    """
    Construct the immutable canonical request.

    requester_id must originate from authoritative
    backend authentication.

    policy_version must originate from the
    applicable authoritative policy.

    created_at must originate from the shared
    backend clock and must also be used as the
    challenge issuedAt during atomic creation.

    This function does not establish authentication
    or authoritative policy eligibility.
    """

    # ----------------------------------------------
    # 3.1 Revalidate the client input
    # ----------------------------------------------

    validated_request = CreateRequestInput.model_validate(
        request.model_dump(mode="python")
    )

    # ----------------------------------------------
    # 3.2 Apply request business validation
    # ----------------------------------------------

    validate_request_business_rules(
        validated_request,
        requester_id=requester_id,
        allowed_request_types=allowed_request_types,
        supported_currencies=supported_currencies,
        recipient_required_types=recipient_required_types,
    )

    # ----------------------------------------------
    # 3.3 Generate the backend request identifier
    # ----------------------------------------------

    request_id = generate_request_id()

    # ----------------------------------------------
    # 3.4 Construct the immutable canonical request
    # ----------------------------------------------

    canonical_request = CanonicalRequest(
        schemaVersion=REQUEST_SCHEMA_VERSION,
        requestId=request_id,
        circleId=validated_request.circleId,
        requesterId=requester_id,
        expectedSenderId=validated_request.expectedSenderId,
        channel=validated_request.channel,
        requestType=validated_request.requestType,
        amountMinor=validated_request.amountMinor,
        currency=validated_request.currency,
        recipientName=validated_request.recipientName,
        destinationAccount=validated_request.destinationAccount,
        description=validated_request.description,
        policyVersion=policy_version,
        createdAt=created_at,
    )

    return canonical_request
