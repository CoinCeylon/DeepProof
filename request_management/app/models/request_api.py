"""DeepProof - Request API Response Models.

Owner: Person 2
Reference: Integration Specification v5.4
"""

from typing import Literal

from request_management.app.models.request import (
    StrictRequestModel,
    RequestId,
    SHA256Hex,
    PolicyVersion,
    UTCTimestamp,
)

from request_management.app.models.challenge import (
    ChallengeId,
)

from pydantic import model_validator


class CreatedChallengeResponse(StrictRequestModel):

    challengeId: ChallengeId

    issuedAt: UTCTimestamp

    expiresAt: UTCTimestamp

    state: Literal["issued"]


class CreateRequestResponse(StrictRequestModel):

    requestId: RequestId

    requestHash: SHA256Hex

    policyVersion: PolicyVersion

    status: Literal["delivered"]

    createdAt: UTCTimestamp

    challenge: CreatedChallengeResponse

# --------------------------------------------------
# Request and challenge retrieval response models
# --------------------------------------------------

from request_management.app.models.request import (
    StoredRequest,
    NonEmptyString,
    RequestStatus,
    RequestChannel,
    AmountMinor,
)

from request_management.app.models.challenge import (
    ChallengeState,
)


class RequestSummaryResponse(StrictRequestModel):

    requestId: RequestId

    requestHash: SHA256Hex

    circleId: NonEmptyString

    expectedSenderId: NonEmptyString

    requestType: NonEmptyString

    channel: RequestChannel

    amountMinor: AmountMinor | None

    currency: NonEmptyString | None

    createdAt: UTCTimestamp

    status: RequestStatus

    policyVersion: PolicyVersion


class MyRequestsResponse(StrictRequestModel):

    requests: list[RequestSummaryResponse]


class ChallengeSummaryResponse(StrictRequestModel):

    challengeId: ChallengeId

    issuedAt: UTCTimestamp

    expiresAt: UTCTimestamp

    state: ChallengeState


class RequestDetailsResponse(StrictRequestModel):

    request: StoredRequest

    challenge: ChallengeSummaryResponse


class ChallengeInboxItem(StrictRequestModel):

    requestId: RequestId

    challengeId: ChallengeId

    requesterId: NonEmptyString

    requesterName: NonEmptyString

    requestType: NonEmptyString

    amountMinor: AmountMinor | None

    currency: NonEmptyString | None

    issuedAt: UTCTimestamp

    expiresAt: UTCTimestamp

    state: Literal["issued"]

    policyVersion: PolicyVersion


class ChallengeInboxResponse(StrictRequestModel):

    challenges: list[ChallengeInboxItem]


class ChallengeDetailsResponse(StrictRequestModel):

    requestId: RequestId

    challengeId: ChallengeId

    requesterId: NonEmptyString

    requesterName: NonEmptyString

    expectedSenderId: NonEmptyString

    requestType: NonEmptyString

    channel: RequestChannel

    description: NonEmptyString

    amountMinor: AmountMinor | None

    currency: NonEmptyString | None

    recipientName: NonEmptyString | None

    destinationAccount: NonEmptyString | None

    requestHash: SHA256Hex

    issuedAt: UTCTimestamp

    expiresAt: UTCTimestamp

    state: Literal["issued"]

    policyVersion: PolicyVersion


# --------------------------------------------------
# Waiting status and early corroboration responses
# --------------------------------------------------

from typing import Annotated

from pydantic import Field


NonNegativeCount = Annotated[
    int,
    Field(ge=0),
]

PositiveCount = Annotated[
    int,
    Field(gt=0),
]

VerificationOutcome = Literal[
    "DIRECTLY_AUTHORISED",
    "REJECTED",
    "CORROBORATED_NOT_AUTHORISED",
    "UNVERIFIED",
]


class WaitingStatusResponse(StrictRequestModel):

    requestId: RequestId

    requestStatus: RequestStatus

    challengeState: ChallengeState

    serverTime: UTCTimestamp

    expiresAt: UTCTimestamp

    corroborationAvailableAt: UTCTimestamp

    corroborationAvailable: bool

    earlyCorroborationRequestedAt: UTCTimestamp | None

    corroborationCount: NonNegativeCount

    supportingCount: NonNegativeCount

    concernCount: NonNegativeCount

    requiredCorroborations: PositiveCount

    policyVersion: PolicyVersion

    outcome: VerificationOutcome | None

    reasonCode: NonEmptyString

    isFinal: bool


    # ----------------------------------------------
    # Validate terminal cancellation response
    # ----------------------------------------------

    @model_validator(mode="after")
    def validate_cancellation_status(self):

        if self.requestStatus == "cancelled":

            if (
                self.challengeState != "cancelled"
                or self.outcome is not None
                or self.reasonCode != "REQUEST_CANCELLED"
                or self.isFinal is not True
                or self.corroborationAvailable is not False
            ):

                raise ValueError(
                    "Invalid cancelled request status."
                )

        else:

            if (
                self.challengeState == "cancelled"
                or self.outcome is None
                or self.reasonCode == "REQUEST_CANCELLED"
            ):

                raise ValueError(
                    "Cancellation fields are not valid "
                    "for a non-cancelled request."
                )

        return self



class EarlyCorroborationResponse(StrictRequestModel):

    requestId: RequestId

    earlyCorroborationRequestedAt: UTCTimestamp

    corroborationAvailable: Literal[True]

    corroborationAvailableAt: UTCTimestamp

    expiresAt: UTCTimestamp
