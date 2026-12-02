import { validateRequestId, validateChallengeId } from '../utils/responseValidators'
import { parseUtcTimestamp } from '../utils/time'
import { REQUEST_CHANNELS } from '../types/common'
import type { RequestChannel } from '../types/common'

function decodeSchemaVersion(value: unknown): '1.1' {
  if (value !== '1.1') {
    throw new Error('Unsupported request schema version.')
  }
  return value
}

function decodeRequestChannel(value: unknown): RequestChannel {
  const channel = REQUEST_CHANNELS.find(
    allowed => allowed === value,
  )

  if (channel === undefined) {
    throw new Error('Invalid request channel.')
  }

  return channel
}

import type { ApiClient } from './apiClient'
import { createChallengeService } from './challengeService'
import type {
  DirectDecision,
  DirectReview,
  LockedRequest,
  DecisionResponse,
} from '../types/decision'

function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error('Invalid decision API response.')
  }
  return value as Record<string, unknown>
}

function str(value: unknown): string {
  if (typeof value !== 'string' || !value.trim()) {
    throw new Error('Invalid response field.')
  }
  return value
}

function nullable(value: unknown): string | null {
  return value === null ? null : str(value)
}

function integer(value: unknown): number {
  if (typeof value !== 'number' ||
      !Number.isSafeInteger(value) || value <= 0) {
    throw new Error('Invalid numeric response field.')
  }
  return value
}

function timestamp(value: unknown): string {
  const result = str(value)
  parseUtcTimestamp(result)
  return result
}

export function decodeDirectReview(value: unknown): DirectReview {
  const r = record(value)
  const d = record(r.requestDetails)

  const details: LockedRequest = {
    schemaVersion: decodeSchemaVersion(d.schemaVersion),
    requestId: validateRequestId(d.requestId),
    circleId: str(d.circleId),
    requesterId: str(d.requesterId),
    expectedSenderId: str(d.expectedSenderId),
    channel: decodeRequestChannel(d.channel),
    requestType: str(d.requestType),
    amountMinor: d.amountMinor === null ? null : integer(d.amountMinor),
    currency: nullable(d.currency),
    recipientName: nullable(d.recipientName),
    destinationAccount: nullable(d.destinationAccount),
    description: str(d.description),
    policyVersion: integer(d.policyVersion),
    createdAt: timestamp(d.createdAt),
  }

  if (details.requesterId === details.expectedSenderId ||
      Array.from(details.description).length > 280 ||
      (details.amountMinor !== null && details.currency === null)) {
    throw new Error('Invalid locked request details.')
  }

  if (typeof r.isExpectedSender !== 'boolean') {
    throw new Error('Invalid sender eligibility.')
  }

  const review: DirectReview = {
    requestId: validateRequestId(r.requestId),
    requestDetails: details,
    requestHash: str(r.requestHash),
    challengeId: validateChallengeId(r.challengeId),
    challengeState: str(r.challengeState),
    expiresAt: timestamp(r.expiresAt),
    requestStatus: str(r.requestStatus),
    policyVersion: integer(r.policyVersion),
    isExpectedSender: r.isExpectedSender,
  }

  if (details.schemaVersion !== '1.1' ||
      !/^[a-f0-9]{64}$/.test(review.requestHash) ||
      review.requestId !== details.requestId ||
      review.policyVersion !== details.policyVersion ||
      Date.parse(review.expiresAt) <= Date.parse(details.createdAt)) {
    throw new Error('Request binding mismatch.')
  }

  const lifecycle: Record<string, string> = {
    created: 'issued',
    delivered: 'issued',
    confirmed: 'used',
    rejected: 'used',
    expired: 'expired',
    cancelled: 'cancelled',
  }

  if (!Object.hasOwn(lifecycle, review.requestStatus) ||
      lifecycle[review.requestStatus] !== review.challengeState) {
    throw new Error('Invalid request lifecycle.')
  }

  return review
}

export function decodeDecisionResponse(value: unknown): DecisionResponse {
  const r = record(value)

  if (r.success !== true ||
      (r.decision !== 'CONFIRMED' && r.decision !== 'REJECTED') ||
      r.status !== (r.decision === 'CONFIRMED' ? 'confirmed' : 'rejected')) {
    throw new Error('Invalid decision acceptance response.')
  }

  return {
    success: true,
    requestId: validateRequestId(r.requestId),
    decision: r.decision,
    status: r.decision === 'CONFIRMED' ? 'confirmed' : 'rejected',
    signedAt: timestamp(r.signedAt),
    signature: str(r.signature),
    deviceId: str(r.deviceId),
  }
}

export function createDecisionService(client: ApiClient) {
  const challenges = createChallengeService(client)

  return {
    async getReview(challengeId: string, signal: AbortSignal) {
      const challenge = await challenges.getChallengeDetails(
        challengeId,
        signal,
      )

      return client.request(
        `/api/requests/${encodeURIComponent(challenge.requestId)}/review`,
        value => {
          const review = decodeDirectReview(value)

          if (review.challengeId !== challengeId ||
              review.requestId !== challenge.requestId ||
              review.requestHash !== challenge.requestHash ||
              review.expiresAt !== challenge.expiresAt ||
              review.policyVersion !== challenge.policyVersion ||
              review.requestDetails.expectedSenderId !== challenge.expectedSenderId ||
              review.requestDetails.requesterId !== challenge.requesterId ||
              review.requestDetails.channel !== challenge.channel ||
              review.requestDetails.requestType !== challenge.requestType ||
              review.requestDetails.description !== challenge.description ||
              review.requestDetails.amountMinor !== challenge.amountMinor ||
              review.requestDetails.currency !== challenge.currency ||
              review.requestDetails.recipientName !== challenge.recipientName ||
              review.requestDetails.destinationAccount !== challenge.destinationAccount ||
              review.challengeState !== challenge.state ||
              parseUtcTimestamp(challenge.issuedAt) <
                parseUtcTimestamp(review.requestDetails.createdAt)) {
            throw new Error('Challenge and request binding mismatch.')
          }

          return review
        },
        { expectedStatus: 200, signal },
      )
    },

    submit(
      review: DirectReview,
      decision: DirectDecision,
      deviceId: string,
      signal: AbortSignal,
    ) {
      return client.request(
        `/api/challenges/${encodeURIComponent(review.challengeId)}/decision`,
        value => {
          const result = decodeDecisionResponse(value)

          if (result.requestId !== review.requestId ||
              result.decision !== decision ||
              result.deviceId !== deviceId ||
              parseUtcTimestamp(result.signedAt) <
                parseUtcTimestamp(review.requestDetails.createdAt) ||
              parseUtcTimestamp(result.signedAt) >=
                parseUtcTimestamp(review.expiresAt)) {
            throw new Error('Decision response binding mismatch.')
          }

          return result
        },
        {
          method: 'POST',
          body: { decision },
          expectedStatus: 200,
          signal,
        },
      )
    },
  }
}

