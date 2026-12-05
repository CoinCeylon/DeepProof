import re

from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    field_validator,
)


class SignedCorroborationPayload(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    version: int = Field(ge=1, le=1)

    requestId: str
    requestHash: str

    requesterId: str
    expectedSenderId: str
    corroboratorId: str
    deviceId: str

    decision: Literal["CORROBORATED"]

    response: Literal[
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    ]

    challengeId: str
    challengeCommitment: str

    policyVersion: int = Field(
        ge=1,
        le=9007199254740991,
    )

    expiresAt: str
    signedAt: str

    @field_validator("requestId")
    @classmethod
    def validate_request_id(cls, value):

        if not re.fullmatch(
            r"req_[0-9a-f]{8}-[0-9a-f]{4}-"
            r"[0-9a-f]{4}-[0-9a-f]{4}-"
            r"[0-9a-f]{12}",
            value,
        ):
            raise ValueError("Invalid request ID")

        return value

    @field_validator("challengeId")
    @classmethod
    def validate_challenge_id(cls, value):

        if not re.fullmatch(
            r"ch_[0-9a-f]{8}-[0-9a-f]{4}-"
            r"[0-9a-f]{4}-[0-9a-f]{4}-"
            r"[0-9a-f]{12}",
            value,
        ):
            raise ValueError("Invalid challenge ID")

        return value

    @field_validator(
        "requestHash",
        "challengeCommitment",
    )
    @classmethod
    def validate_hash(cls, value):

        if not re.fullmatch(
            r"[0-9a-f]{64}",
            value,
        ):
            raise ValueError(
                "Invalid SHA-256 hash"
            )

        return value

    @field_validator(
        "requesterId",
        "expectedSenderId",
        "corroboratorId",
        "deviceId",
    )
    @classmethod
    def validate_identifier(cls, value):

        if not value.strip():
            raise ValueError(
                "Identifier cannot be empty"
            )

        return value

    @field_validator(
        "expiresAt",
        "signedAt",
    )
    @classmethod
    def validate_timestamp(cls, value):

        return validate_utc_timestamp(value)


def validate_utc_timestamp(value: str) -> str:

    if not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
        r"T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
        value,
    ):
        raise ValueError(
            "Timestamp must use UTC seconds format"
        )

    datetime.strptime(
        value,
        "%Y-%m-%dT%H:%M:%SZ",
    )

    return value


class AcceptedCorroborationEvidence(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    signedPayload: SignedCorroborationPayload

    signature: str

    verified: StrictBool
    eligible: StrictBool

    receivedAt: str
    acceptedAt: str

    policyDecisionId: str

    @field_validator(
        "signature",
        "policyDecisionId",
    )
    @classmethod
    def validate_required_string(cls, value):

        if not value.strip():
            raise ValueError(
                "Required evidence field is empty"
            )

        return value

    @field_validator(
        "verified",
        "eligible",
    )
    @classmethod
    def validate_accepted_evidence(cls, value):

        if value is not True:
            raise ValueError(
                "Evidence must be verified and eligible"
            )

        return value

    @field_validator(
        "receivedAt",
        "acceptedAt",
    )
    @classmethod
    def validate_timestamp(cls, value):

        return validate_utc_timestamp(value)