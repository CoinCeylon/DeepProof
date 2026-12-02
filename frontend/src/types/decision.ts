import type { CanonicalRequest } from './request'

export type DirectDecision = 'CONFIRMED' | 'REJECTED'

export type LockedRequest = CanonicalRequest

export interface DirectReview {
  requestId: string
  requestDetails: LockedRequest
  requestHash: string
  challengeId: string
  challengeState: string
  expiresAt: string
  requestStatus: string
  policyVersion: number
  isExpectedSender: boolean
}

export interface DecisionResponse {
  success: true
  requestId: string
  decision: DirectDecision
  status: 'confirmed' | 'rejected'
  signedAt: string
  signature: string
  deviceId: string
}

