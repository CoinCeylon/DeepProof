import re

from enum import Enum
from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    field_validator,
    model_validator,
)


class DecisionType(str, Enum):
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"


class OutcomeType(str, Enum):
    DIRECTLY_AUTHORISED = "DIRECTLY_AUTHORISED"
    REJECTED = "REJECTED"
    CORROBORATED_NOT_AUTHORISED = "CORROBORATED_NOT_AUTHORISED"
    UNVERIFIED = "UNVERIFIED"

class OutcomeReasonCode(str, Enum):
    SENDER_CONFIRMED = "SENDER_CONFIRMED"
    SENDER_REJECTED = "SENDER_REJECTED"
    THRESHOLD_MET = "THRESHOLD_MET"
    CORROBORATION_CONFLICT = "CORROBORATION_CONFLICT"
    CORROBORATION_CONCERN = "CORROBORATION_CONCERN"
    THRESHOLD_NOT_MET = "THRESHOLD_NOT_MET"
    NO_CORROBORATION = "NO_CORROBORATION"
    AWAITING_RESPONSES = "AWAITING_RESPONSES"


class RequestStatus(str, Enum):
    CREATED = "created"
    DELIVERED = "delivered"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class ChallengeState(str, Enum):
    ISSUED = "issued"
    USED = "used"
    EXPIRED = "expired"


class DecisionError(str, Enum):
    INVALID_REQUEST = "INVALID_REQUEST"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    UNAUTHORISED_SENDER = "UNAUTHORISED_SENDER"
    DEVICE_NOT_TRUSTED = "DEVICE_NOT_TRUSTED"
    REQUEST_NOT_FOUND = "REQUEST_NOT_FOUND"
    CHALLENGE_NOT_FOUND = "CHALLENGE_NOT_FOUND"
    DECISION_ALREADY_ACCEPTED = "DECISION_ALREADY_ACCEPTED"
    CHALLENGE_ALREADY_USED = "CHALLENGE_ALREADY_USED"
    CHALLENGE_EXPIRED = "CHALLENGE_EXPIRED"
    INVALID_SIGNATURE = "INVALID_SIGNATURE"
    REQUEST_HASH_MISMATCH = "REQUEST_HASH_MISMATCH"

    # Temporary compatibility codes.
    DEVICE_SUSPENDED = "DEVICE_SUSPENDED"
    CHALLENGE_INVALID = "CHALLENGE_INVALID"
    REQUEST_INTEGRITY_FAILED = "REQUEST_INTEGRITY_FAILED"
    DECISION_ALREADY_EXISTS = "DECISION_ALREADY_EXISTS"


class DecisionInput(BaseModel):
    decision: DecisionType


# Canonical lowercase UUID representation.
UUID_PATTERN = (
    r"[0-9a-f]{8}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{12}"
)

UTC_TIMESTAMP_PATTERN = (
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
    r"T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"
)


class SignedDecisionPayload(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    # Required integer 1, without a default.
    version: int = Field(ge=1, le=1)

    requestId: str

    requestHash: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )

    requesterId: str = Field(min_length=1)
    expectedSenderId: str = Field(min_length=1)
    deviceId: str = Field(min_length=1)

    decision: DecisionType

    challengeId: str

    challengeCommitment: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )

    # Version of the immutable family policy.
    policyVersion: int = Field(
        ge=1,
        le=9007199254740991,
    )

    expiresAt: str
    signedAt: str

    @field_validator("version", mode="before")
    @classmethod
    def validate_version(cls, value):
        """Require an actual integer with value 1."""

        if type(value) is not int or value != 1:
            raise ValueError(
                "Version must be integer 1"
            )

        return value
    @field_validator("policyVersion", mode="before")
    @classmethod
    def validate_policy_version(cls, value):
        """Require a positive integer policy version."""

        if type(value) is not int or value < 1:
            raise ValueError(
                "Policy version must be a positive integer"
            )

        return value
    @field_validator("requestId")
    @classmethod
    def validate_request_id(cls, value: str) -> str:
        """Require the agreed req_<UUID> format."""

        if not re.fullmatch(
            r"req_" + UUID_PATTERN,
            value,
        ):
            raise ValueError(
                "Request ID must use req_<UUID>"
            )

        return value

    @field_validator("challengeId")
    @classmethod
    def validate_challenge_id(cls, value: str) -> str:
        """Require the agreed ch_<UUID> format."""

        if not re.fullmatch(
            r"ch_" + UUID_PATTERN,
            value,
        ):
            raise ValueError(
                "Challenge ID must use ch_<UUID>"
            )

        return value

    @field_validator("decision", mode="before")
    @classmethod
    def validate_decision_value(cls, value):
        """
        Accept only the exact signed JSON decision
        strings and represent them using DecisionType.
        """

        if type(value) is not str:
            raise ValueError(
                "Decision must be a string"
            )

        if value not in ("CONFIRMED", "REJECTED"):
            raise ValueError(
                "Invalid decision value"
            )

        return DecisionType(value)

    @field_validator("expiresAt", "signedAt")
    @classmethod
    def validate_utc_timestamp(cls, value: str) -> str:
        """Require exact UTC formatting and a valid date."""

        if not re.fullmatch(
            UTC_TIMESTAMP_PATTERN,
            value,
        ):
            raise ValueError(
                "Timestamp must use YYYY-MM-DDTHH:mm:ssZ"
            )

        try:
            datetime.strptime(
                value,
                "%Y-%m-%dT%H:%M:%SZ",
            )

        except ValueError as exc:
            raise ValueError(
                "Invalid UTC timestamp"
            ) from exc

        return value


class DecisionResponse(BaseModel):
    success: bool
    requestId: str
    decision: DecisionType
    status: RequestStatus
    signedAt: str
    signature: str
    deviceId: str


class OutcomeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requestId: str = Field(min_length=1)
    outcome: OutcomeType
    reason: str = Field(min_length=1)
    reasonCode: OutcomeReasonCode

    policyVersion: int = Field(
        strict=True,
        ge=1,
        le=9007199254740991,
    )

    isFinal: StrictBool

    @model_validator(mode="after")
    def validate_outcome_consistency(self):
        """Enforce consistent outcome, reason and finality."""

        expected = {
            OutcomeReasonCode.SENDER_CONFIRMED: (
                OutcomeType.DIRECTLY_AUTHORISED,
                True,
            ),
            OutcomeReasonCode.SENDER_REJECTED: (
                OutcomeType.REJECTED,
                True,
            ),
            OutcomeReasonCode.THRESHOLD_MET: (
                OutcomeType.CORROBORATED_NOT_AUTHORISED,
                True,
            ),
            OutcomeReasonCode.CORROBORATION_CONFLICT: (
                OutcomeType.UNVERIFIED,
                True,
            ),
            OutcomeReasonCode.CORROBORATION_CONCERN: (
                OutcomeType.UNVERIFIED,
                True,
            ),
            OutcomeReasonCode.THRESHOLD_NOT_MET: (
                OutcomeType.UNVERIFIED,
                True,
            ),
            OutcomeReasonCode.NO_CORROBORATION: (
                OutcomeType.UNVERIFIED,
                True,
            ),
            OutcomeReasonCode.AWAITING_RESPONSES: (
                OutcomeType.UNVERIFIED,
                False,
            ),
        }

        expected_outcome, expected_finality = expected[
            self.reasonCode
        ]

        if self.outcome != expected_outcome:
            raise ValueError(
                "Outcome does not match reasonCode"
            )

        if self.isFinal is not expected_finality:
            raise ValueError(
                "Finality does not match reasonCode"
            )

        return self