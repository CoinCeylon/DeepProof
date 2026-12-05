"""
DeepProof - Challenge Models

Owner: Person 2
Reference: Integration Specification v5.4
"""

from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import (
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from request_management.app.models.request import (
    StrictRequestModel,
    NonEmptyString,
    RequestId,
    SHA256Hex,
    UTCTimestamp,
)


ChallengeSchemaVersion = Literal["1.0"]

ChallengeId = Annotated[
    str,
    Field(
        pattern=(
            r"^ch_[0-9a-f]{8}-"
            r"[0-9a-f]{4}-"
            r"[0-9a-f]{4}-"
            r"[0-9a-f]{4}-"
            r"[0-9a-f]{12}$"
        ),
    ),
]

ChallengeState = Literal[
    "issued",
    "used",
    "expired",
    "cancelled",
]

CHALLENGE_EXPIRY_MINUTES = 10

TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class Challenge(StrictRequestModel):
    """
    Frozen snapshot of a stored challenge.

    State transitions must be performed through
    authorised persistence operations.
    """

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
    )

    schemaVersion: ChallengeSchemaVersion
    challengeId: ChallengeId
    requestId: RequestId
    requestHash: SHA256Hex
    requesterId: NonEmptyString
    expectedSenderId: NonEmptyString
    challengeCommitment: SHA256Hex
    issuedAt: UTCTimestamp
    expiresAt: UTCTimestamp
    state: ChallengeState

    @field_validator(
        "requesterId",
        "expectedSenderId",
    )
    @classmethod
    def validate_non_blank_identity(cls, value):

        if not value.strip():
            raise ValueError(
                "Identity must not be blank."
            )

        return value

    @field_validator("issuedAt", "expiresAt")
    @classmethod
    def validate_timestamp(cls, value):

        try:

            datetime.strptime(
                value,
                TIMESTAMP_FORMAT,
            )

        except ValueError as exc:

            raise ValueError(
                "A valid UTC calendar timestamp "
                "is required."
            ) from exc

        return value

    @model_validator(mode="after")
    def validate_challenge_context(self):

        issued_at = datetime.strptime(
            self.issuedAt,
            TIMESTAMP_FORMAT,
        )

        expires_at = datetime.strptime(
            self.expiresAt,
            TIMESTAMP_FORMAT,
        )

        if expires_at - issued_at != timedelta(
            minutes=CHALLENGE_EXPIRY_MINUTES
        ):

            raise ValueError(
                "Challenge expiry must be exactly "
                "10 minutes after issuance."
            )

        if self.requesterId == self.expectedSenderId:

            raise ValueError(
                "Requester and expected sender "
                "must be different."
            )

        return self
