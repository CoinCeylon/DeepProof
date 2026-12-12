"""Strict public request evidence response contract."""

from typing import Literal, Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    StringConstraints,
    model_validator,
)

VerificationState = Literal[
    "VERIFIED",
    "FAILED",
    "UNAVAILABLE",
    "PENDING",
    "NOT_APPLICABLE",
    "NOT_REQUIRED",
]

ReceiptState = Literal[
    "NOT_AVAILABLE",
    "AVAILABLE",
    "PENDING",
    "FAILED",
    "UNAVAILABLE",
    "NOT_APPLICABLE",
]

RegistrationState = Literal[
    "CONFIRMED",
    "PENDING",
    "FAILED",
    "UNAVAILABLE",
    "NOT_APPLICABLE",
]

MetadataText = Annotated[
    str,
    StringConstraints(
        min_length=1,
        max_length=128,
    ),
]

TransactionHash = Annotated[
    str,
    StringConstraints(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    ),
]


class RequestEvidenceResponse(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    requestId: MetadataText
    digitalSignature: VerificationState
    requestIntegrity: VerificationState
    deviceTrustAtSigning: VerificationState
    deviceTrustAtAcceptance: VerificationState
    currentDeviceTrust: VerificationState
    midnightDirect: Literal["NOT_REQUIRED"]
    midnightCorroboration: VerificationState
    proofVerificationMode: MetadataText | None
    receiptAvailability: ReceiptState
    receiptId: MetadataText | None
    cardanoRegistration: RegistrationState
    cardanoNetwork: Literal["preprod"] | None
    cardanoTransactionHash: TransactionHash | None

    @model_validator(mode="after")
    def validate_metadata(self):

        for value in (
            self.requestId,
            self.receiptId,
            self.proofVerificationMode,
        ):
            if value is not None and (
                value.strip() != value
                or any(
                    ord(c) < 32 or ord(c) == 127
                    for c in value
                )
            ):
                raise ValueError("Invalid evidence metadata")

        if self.receiptAvailability == "AVAILABLE":

            if self.receiptId is None:
                raise ValueError("Receipt identifier required")

            if self.cardanoNetwork != "preprod":
                raise ValueError("Receipt network required")

            if self.cardanoRegistration == "NOT_APPLICABLE":
                raise ValueError("Invalid registration state")

        else:

            if any(
                value is not None
                for value in (
                    self.receiptId,
                    self.cardanoNetwork,
                    self.cardanoTransactionHash,
                )
            ):
                raise ValueError("Unexpected receipt metadata")

            if self.cardanoRegistration == "CONFIRMED":
                raise ValueError("Receipt required")

        if (
            self.cardanoRegistration == "CONFIRMED"
            and self.cardanoTransactionHash is None
        ):
            raise ValueError("Transaction hash required")

        return self
