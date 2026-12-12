/**
 * DeepProof - Challenge contracts.
 * Owner: Person 2
 */

import type {
  AmountMinor,
  ChallengeId,
  ChallengeState,
  PolicyVersion,
  RequestChannel,
  RequestId,
  SHA256Hex,
  UTCTimestamp,
} from './common'

// Challenge issued during request creation

export interface CreatedChallengeResponse {
  challengeId: ChallengeId
  issuedAt: UTCTimestamp
  expiresAt: UTCTimestamp
  state: 'issued'
}

// Challenge summary

export interface ChallengeSummaryResponse {
  challengeId: ChallengeId
  issuedAt: UTCTimestamp
  expiresAt: UTCTimestamp
  state: ChallengeState
}

// Pending challenge inbox

export interface ChallengeInboxItem {
  requestId: RequestId
  challengeId: ChallengeId
  requesterId: string
  requesterName: string
  requestType: string
  amountMinor: AmountMinor | null
  currency: string | null
  issuedAt: UTCTimestamp
  expiresAt: UTCTimestamp
  state: 'issued'
  policyVersion: PolicyVersion
}

export interface ChallengeInboxResponse {
  challenges: ChallengeInboxItem[]
}

// Authorised challenge details

export interface ChallengeDetailsResponse {
  requestId: RequestId
  challengeId: ChallengeId
  requesterId: string
  requesterName: string
  expectedSenderId: string
  requestType: string
  channel: RequestChannel
  description: string
  amountMinor: AmountMinor | null
  currency: string | null
  recipientName: string | null
  destinationAccount: string | null
  requestHash: SHA256Hex
  issuedAt: UTCTimestamp
  expiresAt: UTCTimestamp
  state: 'issued'
  policyVersion: PolicyVersion
}