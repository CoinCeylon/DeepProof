import type { ApiClient } from './apiClient'

import {
  decodeCorroborationProof,
} from './corroborationProofApi'

import {
  decodeCorroborationAcceptance,
} from './corroborationAcceptanceContract'

import type {
  CorroborationAcceptance,
  CorroborationAcceptanceExpectation,
} from './corroborationAcceptanceContract'

export interface CorroborationSubmissionExpectation
  extends CorroborationAcceptanceExpectation {
  readonly userId: string
  readonly circleId: string
  readonly requestId: string
  readonly policyVersion: number
  readonly response:
    | 'SUPPORTS_REQUEST'
    | 'RAISES_CONCERN'
}

export function createCorroborationIdempotencyKey(): string {
  return crypto.randomUUID()
}

export async function submitCorroborationAcceptance(
  apiClient: ApiClient,
  expectation: CorroborationSubmissionExpectation,
  idempotencyKey: string,
  signal?: AbortSignal,
): Promise<CorroborationAcceptance> {
  signal?.throwIfAborted()

  if (
    typeof idempotencyKey !== 'string' ||
    !/^[A-Za-z0-9._~-]{16,128}(?![\s\S])/.test(idempotencyKey)
  ) {
    throw new Error('Invalid corroboration submission key.')
  }

  const identifiers = [
    expectation.userId,
    expectation.memberId,
    expectation.deviceId,
    expectation.circleId,
    expectation.requesterId,
    expectation.expectedSenderId,
    expectation.requestId,
  ]

  if (
    identifiers.some(
      value =>
        typeof value !== 'string' ||
        value.length === 0 ||
        value.trim() !== value,
    ) ||
    expectation.userId === expectation.requesterId ||
    expectation.userId === expectation.expectedSenderId ||
    expectation.requesterId === expectation.expectedSenderId ||
    !Number.isFinite(Date.parse(expectation.expiresAt))
  ) {
    throw new Error('Invalid corroboration submission context.')
  }

  const proof = decodeCorroborationProof(
    expectation.proof,
    {
      requestId: expectation.requestId,
      circleId: expectation.circleId,
      policyVersion: expectation.policyVersion,
      response: expectation.response,
    },
  )

  const context = Object.freeze({
    ...expectation,
    proof,
  })

  signal?.throwIfAborted()

  return apiClient.request<CorroborationAcceptance>(
    `/api/requests/${encodeURIComponent(context.requestId)}/corroborations`,
    value => decodeCorroborationAcceptance(value, context),
    {
      method: 'POST',
      authenticated: true,
      expectedStatus: 200,
      idempotencyKey,
      body: {
        response: context.response,
        proof,
      },
      ...(signal !== undefined ? { signal } : {}),
    },
  )
}

export async function recoverCorroborationAcceptance(
  apiClient: ApiClient,
  expectation: CorroborationSubmissionExpectation,
  idempotencyKey: string,
  signal?: AbortSignal,
): Promise<CorroborationAcceptance> {
  signal?.throwIfAborted()

  if (
    typeof idempotencyKey !== 'string' ||
    !/^[A-Za-z0-9._~-]{16,128}(?![\s\S])/.test(idempotencyKey)
  ) {
    throw new Error('Invalid corroboration submission key.')
  }

  const identifiers = [
    expectation.userId,
    expectation.memberId,
    expectation.deviceId,
    expectation.circleId,
    expectation.requesterId,
    expectation.expectedSenderId,
    expectation.requestId,
  ]

  if (
    identifiers.some(
      value =>
        typeof value !== 'string' ||
        value.length === 0 ||
        value.trim() !== value,
    ) ||
    expectation.userId === expectation.requesterId ||
    expectation.userId === expectation.expectedSenderId ||
    expectation.requesterId === expectation.expectedSenderId ||
    !Number.isFinite(Date.parse(expectation.expiresAt))
  ) {
    throw new Error('Invalid corroboration submission context.')
  }

  const proof = decodeCorroborationProof(
    expectation.proof,
    {
      requestId: expectation.requestId,
      circleId: expectation.circleId,
      policyVersion: expectation.policyVersion,
      response: expectation.response,
    },
  )

  const context = Object.freeze({
    ...expectation,
    proof,
  })

  signal?.throwIfAborted()

  return apiClient.request<CorroborationAcceptance>(
    `/api/corroboration/requests/${encodeURIComponent(context.requestId)}/recovery`,
    value => decodeCorroborationAcceptance(value, context),
    {
      method: 'POST',
      authenticated: true,
      expectedStatus: 200,
      idempotencyKey,
      body: {
        response: context.response,
        proof,
      },
      ...(signal !== undefined ? { signal } : {}),
    },
  )
}
