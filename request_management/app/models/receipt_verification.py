"""
DeepProof - Receipt Verification Models

Owner: Person 2
Reference: Receipt Verification Implementation Plan v3

Defines the receipt input models used by the
combined receipt verification service.
"""
from datetime import datetime

from typing import Literal, Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
    field_validator,
    AfterValidator,
)

from request_management.app.models.request import (
    PolicyVersion,
)

# --------------------------------------------------
# 1. Shared field types
# --------------------------------------------------

SHA256Hex = Annotated[
    str,
    Field(pattern=r"^[0-9a-f]{64}$")
]

RequestId = Annotated[
    str,
    Field(
        pattern=r"^req_[0-9a-f]{8}-[0-9a-f]{4}-"
                r"[0-9a-f]{4}-[0-9a-f]{4}-"
                r"[0-9a-f]{12}$"
    )
]

ReceiptId = Annotated[
    str,
    Field(
        pattern=r"^rcpt_[0-9a-f]{8}-[0-9a-f]{4}-"
                r"[0-9a-f]{4}-[0-9a-f]{4}-"
                r"[0-9a-f]{12}$"
    )
]


def validate_utc_timestamp(value: str) -> str:
    """
    Validate that the timestamp represents a real
    calendar date and time in the agreed UTC format.

    Preserve the original string without modification.
    """

    try:
        datetime.strptime(
            value,
            "%Y-%m-%dT%H:%M:%SZ",
        )

    except ValueError as exc:
        raise ValueError(
            "Timestamp must represent a valid "
            "UTC calendar date and time."
        ) from exc

    return value


UTCTimestamp = Annotated[
    str,
    Field(
        pattern=(
            r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T"
            r"[0-9]{2}:[0-9]{2}:[0-9]{2}Z$"
        )
    ),
    AfterValidator(validate_utc_timestamp),
]



# --------------------------------------------------
# 2. Supported receipt outcomes
# --------------------------------------------------

ReceiptOutcome = Literal[
    "DIRECTLY_AUTHORISED",
    "REJECTED",
    "CORROBORATED_NOT_AUTHORISED",
    "UNVERIFIED"
]


# --------------------------------------------------
# 3. Base validation model
# --------------------------------------------------

class StrictReceiptModel(BaseModel):
    model_config = ConfigDict(
        strict=True,
        extra="forbid"
    )


# --------------------------------------------------
# 4. Signed evidence model
# --------------------------------------------------

class SignedEvidence(StrictReceiptModel):

    signedPayload: dict[str, Any] = Field(
        min_length=1
    )

    signature: str = Field(
        min_length=1
    )

    receivedAt: UTCTimestamp

    acceptedAt: UTCTimestamp

    policyDecisionId: str = Field(min_length=1)

# --------------------------------------------------
# 5. Receipt data model
# --------------------------------------------------

class ReceiptData(StrictReceiptModel):

    version: Literal[1]

    receiptId: ReceiptId

    requestId: RequestId

    requestHash: SHA256Hex

    outcome: ReceiptOutcome

    policyVersion: PolicyVersion

    reasonCode: str = Field(min_length=1)

    evidence: list[SignedEvidence]

    createdAt: UTCTimestamp

    @field_validator("version", mode="before")
    @classmethod
    def validate_receipt_version(cls, value):

        if type(value) is not int or value != 1:
            raise ValueError(
                "Receipt version must be integer 1."
            )

        return value

# --------------------------------------------------
# 6. Cardano receipt metadata model
# --------------------------------------------------

class CardanoReceiptMetadata(StrictReceiptModel):

    network: Literal["preprod"]

    metadataLabel: Literal[2026]

    commitment: SHA256Hex | None

    txHash: SHA256Hex | None

    status: str = Field(min_length=1)


# --------------------------------------------------
# 7. Complete receipt envelope
# --------------------------------------------------

class ReceiptEnvelope(StrictReceiptModel):

    receipt: ReceiptData

    salt: SHA256Hex

    cardano: CardanoReceiptMetadata


# --------------------------------------------------
# 8. Shared verification result type
# --------------------------------------------------

VerificationValue = bool | None


# --------------------------------------------------
# 9. Cardano verification statuses
# --------------------------------------------------

CardanoVerificationStatus = Literal[
    "VALID",
    "INVALID",
    "PENDING",
    "MISSING",
    "UNAVAILABLE"
]


# --------------------------------------------------
# 10. Cardano verification response
# --------------------------------------------------


class CardanoVerificationResult(StrictReceiptModel):

    cardanoCommitmentValid: VerificationValue

    status: CardanoVerificationStatus

    network: Literal["preprod"]

    metadataLabel: Literal[2026]

    txHash: SHA256Hex | None

    computedCommitment: SHA256Hex | None

    onChainCommitment: SHA256Hex | None

    errorCode: str | None

    @model_validator(mode="after")
    def validate_status_consistency(self):

        expected_values = {
            "VALID": True,
            "INVALID": False,
            "PENDING": None,
            "MISSING": None,
            "UNAVAILABLE": None,
        }

        expected_value = expected_values[self.status]

        if self.cardanoCommitmentValid is not expected_value:
            raise ValueError(
                "Cardano status and validity are inconsistent."
            )

        if self.status == "VALID":

            if self.txHash is None:
                raise ValueError(
                    "VALID response requires a transaction hash."
                )

            if self.computedCommitment is None:
                raise ValueError(
                    "VALID response requires a computed commitment."
                )

            if self.onChainCommitment is None:
                raise ValueError(
                    "VALID response requires an on-chain commitment."
                )

            if self.computedCommitment != self.onChainCommitment:
                raise ValueError(
                    "VALID response requires matching commitments."
                )

        return self

# --------------------------------------------------
# 11. Combined receipt verification response
# --------------------------------------------------

class ReceiptVerificationResult(StrictReceiptModel):

    signatureValid: VerificationValue

    requestBindingValid: VerificationValue

    validWhenSigned: VerificationValue

    historicalAcceptanceValid: VerificationValue

    outcomeConsistencyValid: VerificationValue

    trustedNow: VerificationValue

    cardanoCommitmentValid: VerificationValue

    cardanoVerification: CardanoVerificationResult

    # Historical accepted Midnight corroboration proof.
    # None means unavailable or not applicable.
    # Independent of current device trust.
    midnightHistoricalProofValid: VerificationValue = None

    # Authoritative historical receipt validity.
    # Current device trust is reported separately.
    # None means the required checks could not establish validity.
    overallReceiptValid: VerificationValue = None

    @model_validator(mode="after")
    def validate_cardano_consistency(self):

        if (
            self.cardanoCommitmentValid
            is not
            self.cardanoVerification.cardanoCommitmentValid
        ):
            raise ValueError(
                "Top-level and nested Cardano "
                "verification values must match."
            )

        return self