
/**
 * DeepProof - Request contracts.
 * Owner: Person 2
 */

import type {
  AmountMinor,
  ChallengeState,
  PolicyVersion,
  RequestChannel,
  RequestId,
  RequestStatus,
  SHA256Hex,
  UTCTimestamp,
  VerificationOutcome,
} from './common'

import type {
  CreatedChallengeResponse,
  ChallengeSummaryResponse,
} from './challenge'

// 1. Request creation input

export interface CreateRequestInput {
  circleId: string
  expectedSenderId: string
  channel: RequestChannel
  requestType: string
  description: string
  amountMinor?: AmountMinor | null
  currency?: string | null
  recipientName?: string | null
  destinationAccount?: string | null
}

// 2. Original 14 immutable canonical fields

export interface CanonicalRequest {
  readonly schemaVersion: '1.1'
  readonly requestId: RequestId
  readonly circleId: string
  readonly requesterId: string
  readonly expectedSenderId: string
  readonly channel: RequestChannel
  readonly requestType: string
  readonly amountMinor: AmountMinor | null
  readonly currency: string | null
  readonly recipientName: string | null
  readonly destinationAccount: string | null
  readonly description: string
  readonly policyVersion: PolicyVersion
  readonly createdAt: UTCTimestamp
}

// 3. Locked and stored requests

export interface LockedRequest extends CanonicalRequest {
  readonly requestHash: SHA256Hex
}

export interface StoredRequest extends LockedRequest {
  readonly status: RequestStatus
  readonly earlyCorroborationRequestedAt: UTCTimestamp | null
}

// 4. Request creation response

export interface CreateRequestResponse {
  requestId: RequestId
  requestHash: SHA256Hex
  policyVersion: PolicyVersion
  status: 'delivered'
  createdAt: UTCTimestamp
  challenge: CreatedChallengeResponse
}

// 5. My Requests

export interface RequestSummaryResponse {
  requestId: RequestId
  requestHash: SHA256Hex
  circleId: string
  expectedSenderId: string
  requestType: string
  channel: RequestChannel
  amountMinor: AmountMinor | null
  currency: string | null
  createdAt: UTCTimestamp
  status: RequestStatus
  policyVersion: PolicyVersion
}

export interface MyRequestsResponse {
  requests: RequestSummaryResponse[]
}

// 6. Request details

export interface RequestDetailsResponse {
  request: StoredRequest
  challenge: ChallengeSummaryResponse
  cancellation?: RequestCancellationResponse | null
}

// 7. Authoritative waiting status
// A cancelled request has no verification outcome.

export interface WaitingStatusResponse {
  cancellation?: RequestCancellationResponse | null
  requestId: RequestId
  requestStatus: RequestStatus
  challengeState: ChallengeState
  serverTime: UTCTimestamp
  expiresAt: UTCTimestamp
  corroborationAvailableAt: UTCTimestamp
  corroborationAvailable: boolean
  earlyCorroborationRequestedAt: UTCTimestamp | null
  corroborationCount: number
  supportingCount: number
  concernCount: number
  requiredCorroborations: number
  policyVersion: PolicyVersion
  outcome: VerificationOutcome | null
  reasonCode: string
  isFinal: boolean

  // Backend-owned advisory action permissions.
  // Missing permissions never authorise an action.
  canCancel?: boolean
  canRequestEarlyCorroboration?: boolean
}

// 8. Early corroboration

export interface EarlyCorroborationResponse {
  requestId: RequestId
  earlyCorroborationRequestedAt: UTCTimestamp
  corroborationAvailable: true
  corroborationAvailableAt: UTCTimestamp
  expiresAt: UTCTimestamp
}

// 9. Immutable cancellation response
// All fields originate from the backend.

export interface RequestCancellationResponse {
  readonly requestId: RequestId
  readonly cancelledAt: UTCTimestamp
  readonly cancelledBy: string
  readonly cancellationPolicyDecisionId: string
}

// 10. Frontend-only form state

export interface RequestFormValues {
  circleId: string
  expectedSenderId: string
  channel: RequestChannel | ''
  requestType: string
  description: string
  amount: string
  currency: string
  recipientName: string
  destinationAccount: string
}

export type RequestFormField = keyof RequestFormValues

export type RequestFormErrors = Partial<
  Record<RequestFormField, string>
>
