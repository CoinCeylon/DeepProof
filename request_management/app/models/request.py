"""
DeepProof - Request Models

Owner: Person 2
Reference: Integration Specification v5.4

Defines request creation inputs, canonical requests,
locked requests and persistent request records.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


# --------------------------------------------------
# 1. Shared request field types
# --------------------------------------------------

MAX_SAFE_INTEGER = 9_007_199_254_740_991

NonEmptyString = Annotated[
    str,
    Field(min_length=1),
]

RequestDescription = Annotated[
    str,
    Field(
        min_length=1,
        max_length=280,
    ),
]

AmountMinor = Annotated[
    int,
    Field(
        gt=0,
        le=MAX_SAFE_INTEGER,
    ),
]


# --------------------------------------------------
# 2. Supported request channels
# --------------------------------------------------

RequestChannel = Literal[
    "voice",
    "video",
    "text",
    "email",
]


# --------------------------------------------------
# 3. Base request validation model
# --------------------------------------------------

class StrictRequestModel(BaseModel):

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
    )


# --------------------------------------------------
# 4. Request creation input model
# --------------------------------------------------

class CreateRequestInput(StrictRequestModel):

    circleId: NonEmptyString

    expectedSenderId: NonEmptyString

    channel: RequestChannel

    # Final request type enum is pending confirmation.
    requestType: NonEmptyString

    description: RequestDescription

    amountMinor: AmountMinor | None = None

    currency: NonEmptyString | None = None

    recipientName: NonEmptyString | None = None

    destinationAccount: NonEmptyString | None = None

    @field_validator(
        "circleId",
        "expectedSenderId",
        "requestType",
        "description",
        "currency",
        "recipientName",
        "destinationAccount",
    )
    @classmethod
    def validate_non_blank_fields(cls, value):

        if value is not None and not value.strip():
            raise ValueError(
                "Field must not contain only whitespace."
            )

        return value


# --------------------------------------------------
# 5. Canonical request field types
# --------------------------------------------------

RequestSchemaVersion = Literal["1.1"]

RequestId = Annotated[
    str,
    Field(
        pattern=(
            r"^req_[0-9a-f]{8}-"
            r"[0-9a-f]{4}-"
            r"[0-9a-f]{4}-"
            r"[0-9a-f]{4}-"
            r"[0-9a-f]{12}$"
        ),
    ),
]

PolicyVersion = Annotated[
    int,
    Field(
        ge=1,
        le=MAX_SAFE_INTEGER,
    ),
]

UTCTimestamp = Annotated[
    str,
    Field(
        pattern=(
            r"^[0-9]{4}-[0-9]{2}-[0-9]{2}"
            r"T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$"
        ),
    ),
]


# --------------------------------------------------
# 5.1 SHA-256 hash field type
# --------------------------------------------------

SHA256Hex = Annotated[
    str,
    Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    ),
]


# --------------------------------------------------
# 5.2 Request lifecycle status
# --------------------------------------------------

RequestStatus = Literal[
    "created",
    "delivered",
    "confirmed",
    "rejected",
    "expired",
    "cancelled",
]


# --------------------------------------------------
# 6. Immutable canonical request model
# --------------------------------------------------

class CanonicalRequest(StrictRequestModel):
    """
    Represents the original 14 immutable request
    fields included in the canonical request hash.

    This model does not perform authentication,
    policy eligibility checks or hash calculation.

    All backend-owned values must originate from
    authoritative backend services.
    """

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
    )

    schemaVersion: RequestSchemaVersion

    requestId: RequestId

    circleId: NonEmptyString

    requesterId: NonEmptyString

    expectedSenderId: NonEmptyString

    channel: RequestChannel

    # Final request type enum is pending confirmation.
    requestType: NonEmptyString

    # These fields are required in the canonical
    # payload, even when their values are null.

    amountMinor: AmountMinor | None

    currency: NonEmptyString | None

    recipientName: NonEmptyString | None

    destinationAccount: NonEmptyString | None

    description: RequestDescription

    policyVersion: PolicyVersion

    createdAt: UTCTimestamp

    # ----------------------------------------------
    # 6.1 Validate non-blank string fields
    # ----------------------------------------------

    @field_validator(
        "circleId",
        "requesterId",
        "expectedSenderId",
        "requestType",
        "description",
        "currency",
        "recipientName",
        "destinationAccount",
    )
    @classmethod
    def validate_non_blank_fields(cls, value):

        if value is not None and not value.strip():
            raise ValueError(
                "Field must not contain only whitespace."
            )

        return value

    # ----------------------------------------------
    # 6.2 Validate UTC calendar timestamp
    # ----------------------------------------------

    @field_validator("createdAt")
    @classmethod
    def validate_created_at(cls, value):

        try:
            datetime.strptime(
                value,
                "%Y-%m-%dT%H:%M:%SZ",
            )

        except ValueError as exc:
            raise ValueError(
                "createdAt must be a valid UTC "
                "calendar timestamp."
            ) from exc

        return value


# --------------------------------------------------
# 7. Immutable locked request model
# --------------------------------------------------

class LockedRequest(CanonicalRequest):
    """
    Represents the original 14 canonical request
    fields together with their SHA-256 request hash.

    The requestHash field is not included in the
    canonical payload used to calculate the hash.

    This model validates the request structure and
    hash format only. Cryptographic consistency
    must be checked by the request locking and
    hashing service.

    Mutable lifecycle fields are stored separately.
    """

    requestHash: SHA256Hex


# --------------------------------------------------
# 8. Persistent request record
# --------------------------------------------------

class StoredRequest(LockedRequest):
    """
    Represents the complete 17-field request record.

    The original 14 canonical fields and requestHash
    remain immutable.

    Lifecycle fields are excluded from request hashing.

    This model represents a frozen snapshot of the
    database record. Lifecycle changes must be made
    through authorised persistence operations.

    This model does not enforce lifecycle transitions,
    policy eligibility or cryptographic consistency.
    """

    status: RequestStatus

    earlyCorroborationRequestedAt: UTCTimestamp | None

    # ----------------------------------------------
    # 8.1 Validate early corroboration timestamp
    # ----------------------------------------------

    @field_validator("earlyCorroborationRequestedAt")
    @classmethod
    def validate_early_corroboration_timestamp(
        cls,
        value,
    ):

        if value is None:
            return value

        try:
            datetime.strptime(
                value,
                "%Y-%m-%dT%H:%M:%SZ",
            )

        except ValueError as exc:
            raise ValueError(
                "earlyCorroborationRequestedAt must "
                "be a valid UTC calendar timestamp."
            ) from exc

        return value

# --------------------------------------------------
# 9. Request cancellation metadata
# --------------------------------------------------

class RequestCancellation(StrictRequestModel):
    """
    Immutable metadata for an accepted cancellation.
    """

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
    )

    requestId: RequestId

    cancelledAt: UTCTimestamp

    cancelledBy: NonEmptyString

    cancellationPolicyDecisionId: NonEmptyString

    @field_validator(
        "cancelledBy",
        "cancellationPolicyDecisionId",
    )
    @classmethod
    def validate_non_blank_fields(cls, value):

        if not value.strip():
            raise ValueError(
                "Field must not contain only whitespace."
            )

        return value

    @field_validator("cancelledAt")
    @classmethod
    def validate_cancelled_at(cls, value):

        try:
            datetime.strptime(
                value,
                "%Y-%m-%dT%H:%M:%SZ",
            )

        except ValueError as exc:
            raise ValueError(
                "cancelledAt must be a valid UTC "
                "calendar timestamp."
            ) from exc

        return value
