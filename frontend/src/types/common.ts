
/**
 * DeepProof - Shared frontend types.
 * Reference: Integration Specification v5.4
 */

// 1. Shared identifiers and scalar types

export type RequestId = string
export type ChallengeId = string
export type SHA256Hex = string
export type UTCTimestamp = string

export type PolicyVersion = number
export type AmountMinor = number

// 2. Supported communication channels

export type RequestChannel =
  | 'voice'
  | 'video'
  | 'text'
  | 'email'

// 3. Request lifecycle states

export type RequestStatus =
  | 'created'
  | 'delivered'
  | 'confirmed'
  | 'rejected'
  | 'expired'
  | 'cancelled'

// 4. Challenge lifecycle states

export type ChallengeState =
  | 'issued'
  | 'used'
  | 'expired'
  | 'cancelled'

// 5. Verification outcomes
// Cancellation is not a verification outcome.

export type VerificationOutcome =
  | 'DIRECTLY_AUTHORISED'
  | 'REJECTED'
  | 'CORROBORATED_NOT_AUTHORISED'
  | 'UNVERIFIED'

// 6. Shared validation constants

export const MAX_SAFE_INTEGER = Number.MAX_SAFE_INTEGER

export const MAX_DESCRIPTION_LENGTH = 280

export const REQUEST_CHANNELS = [
  'voice',
  'video',
  'text',
  'email',
] as const satisfies readonly RequestChannel[]
