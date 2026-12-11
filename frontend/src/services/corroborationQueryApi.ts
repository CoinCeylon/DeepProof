import type { ApiClient } from './apiClient'

export interface CorroborationOpportunity {
  requestId: string
  requesterId: string
  expectedSenderId: string
  requestType: string
  amountMinor: number | null
  currency: string | null
  createdAt: string
  expiresAt: string
  policyVersion: number
  eligible: true
}

export interface CorroborationReviewDetails {
  readonly channel: string
  readonly recipientName: string | null
  readonly description: string
}

export interface CorroborationReviewRecord
  extends CorroborationOpportunity {
  readonly reviewDetails?: CorroborationReviewDetails
}

export interface CorroborationOpportunitiesResponse {
  opportunities: CorroborationOpportunity[]
}

const fields = [
  'requestId',
  'requesterId',
  'expectedSenderId',
  'requestType',
  'amountMinor',
  'currency',
  'createdAt',
  'expiresAt',
  'policyVersion',
  'eligible',
] as const

function invalid(): never {
  throw new Error('Invalid corroboration retrieval response.')
}

function object(value: unknown): Record<string, unknown> {
  if (
    value === null ||
    typeof value !== 'object' ||
    Array.isArray(value)
  ) {
    return invalid()
  }

  return value as Record<string, unknown>
}

function exactFields(
  value: Record<string, unknown>,
  expected: readonly string[],
): void {
  const keys = Object.keys(value)

  if (
    keys.length !== expected.length ||
    expected.some(
      key => !Object.prototype.hasOwnProperty.call(value, key),
    )
  ) {
    invalid()
  }
}

function text(value: unknown): string {
  if (
    typeof value !== 'string' ||
    value.length === 0 ||
    value.trim() !== value
  ) {
    return invalid()
  }

  return value
}

function identifier(value: unknown): string {
  const result = text(value)

  if (!/^[A-Za-z0-9_-]+$/.test(result)) {
    return invalid()
  }

  return result
}

function timestamp(value: unknown): string {
  const result = text(value)

  if (
    !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(result) ||
    !Number.isFinite(Date.parse(result))
  ) {
    return invalid()
  }

  const parsed = new Date(result)

  if (parsed.toISOString().slice(0, 19) !== result.slice(0, 19)) {
    return invalid()
  }

  return result
}

function integer(value: unknown, minimum: number): number {
  if (
    typeof value !== 'number' ||
    !Number.isSafeInteger(value) ||
    value < minimum
  ) {
    return invalid()
  }

  return value
}

export function decodeCorroborationOpportunity(
  input: unknown,
): CorroborationOpportunity {
  const value = object(input)

  exactFields(value, fields)

  const requestId = identifier(value.requestId)
  const requesterId = identifier(value.requesterId)
  const expectedSenderId = identifier(value.expectedSenderId)

  const requestType = text(value.requestType)

  const amountMinor =
    value.amountMinor === null
      ? null
      : integer(value.amountMinor, 1)

  const currency =
    value.currency === null
      ? null
      : text(value.currency)

  if (
    (amountMinor === null) !== (currency === null) ||
    (currency !== null && !/^[A-Z]{3}$/.test(currency))
  ) {
    return invalid()
  }

  if (requestType === 'money' && amountMinor === null) {
    return invalid()
  }

  const createdAt = timestamp(value.createdAt)
  const expiresAt = timestamp(value.expiresAt)

  if (
    Date.parse(expiresAt) <= Date.parse(createdAt) ||
    requesterId === expectedSenderId ||
    value.eligible !== true
  ) {
    return invalid()
  }

  return {
    requestId,
    requesterId,
    expectedSenderId,
    requestType,
    amountMinor,
    currency,
    createdAt,
    expiresAt,
    policyVersion: integer(value.policyVersion, 1),
    eligible: true,
  }
}

export function decodeCorroborationReview(
  input: unknown,
): CorroborationReviewRecord {
  const value = object(input)

  // Preserve compatibility with the previous backend
  // during controlled deployment.
  if (!Object.prototype.hasOwnProperty.call(value, 'reviewDetails')) {
    return decodeCorroborationOpportunity(value)
  }

  exactFields(value, [...fields, 'reviewDetails'])

  const { reviewDetails, ...base } = value
  const details = object(reviewDetails)

  exactFields(details, [
    'channel',
    'recipientName',
    'description',
  ])

  const channel = text(details.channel)

  const recipientName = details.recipientName
  const description = details.description

  if (
    (recipientName !== null && typeof recipientName !== 'string') ||
    typeof description !== 'string'
  ) {
    return invalid()
  }

  return Object.freeze({
    ...decodeCorroborationOpportunity(base),
    reviewDetails: Object.freeze({
      channel,
      recipientName,
      description,
    }),
  })
}

export function decodeCorroborationOpportunities(
  input: unknown,
): CorroborationOpportunitiesResponse {
  const value = object(input)

  exactFields(value, ['opportunities'])

  if (!Array.isArray(value.opportunities)) {
    return invalid()
  }

  const opportunities = value.opportunities.map(
    decodeCorroborationOpportunity,
  )

  const ids = new Set<string>()

  for (const opportunity of opportunities) {
    if (ids.has(opportunity.requestId)) {
      return invalid()
    }

    ids.add(opportunity.requestId)
  }

  return { opportunities }
}


export interface CompletedCorroboration {
  readonly requestId: string
  readonly requesterId: string
  readonly expectedSenderId: string
  readonly requestType: string
  readonly amountMinor: number | null
  readonly currency: string | null
  readonly requestStatus:
    | 'delivered'
    | 'cancelled'
    | 'expired'
    | 'confirmed'
    | 'rejected'
  readonly policyVersion: number
  readonly response: 'SUPPORTS_REQUEST' | 'RAISES_CONCERN'
  readonly acceptedAt: string
  readonly policyDecisionId: string
  readonly proofStatus: 'VERIFIED'
}

export interface CompletedCorroborationResponse {
  readonly completed: readonly CompletedCorroboration[]
}

export function decodeCompletedCorroboration(
  input: unknown,
): CompletedCorroboration {
  const value = object(input)

  exactFields(value, [
    'requestId',
    'requesterId',
    'expectedSenderId',
    'requestType',
    'amountMinor',
    'currency',
    'requestStatus',
    'policyVersion',
    'response',
    'acceptedAt',
    'policyDecisionId',
    'proofStatus',
  ])

  const requestId = identifier(value.requestId)
  const requesterId = identifier(value.requesterId)
  const expectedSenderId = identifier(value.expectedSenderId)
  const requestType = text(value.requestType)

  const amountMinor = value.amountMinor === null
    ? null
    : integer(value.amountMinor, 1)

  const currency = value.currency === null
    ? null
    : text(value.currency)

  if (
    requesterId === expectedSenderId ||
    (amountMinor === null) !== (currency === null) ||
    (currency !== null && !/^[A-Z]{3}$/.test(currency)) ||
    (requestType === 'money' && amountMinor === null)
  ) {
    return invalid()
  }

  const requestStatus = value.requestStatus

  if (
    requestStatus !== 'delivered' &&
    requestStatus !== 'cancelled' &&
    requestStatus !== 'expired' &&
    requestStatus !== 'confirmed' &&
    requestStatus !== 'rejected'
  ) {
    return invalid()
  }

  const response = value.response

  if (
    response !== 'SUPPORTS_REQUEST' &&
    response !== 'RAISES_CONCERN'
  ) {
    return invalid()
  }

  if (value.proofStatus !== 'VERIFIED') {
    return invalid()
  }

  return Object.freeze({
    requestId,
    requesterId,
    expectedSenderId,
    requestType,
    amountMinor,
    currency,
    requestStatus,
    policyVersion: integer(value.policyVersion, 1),
    response,
    acceptedAt: timestamp(value.acceptedAt),
    policyDecisionId: identifier(value.policyDecisionId),
    proofStatus: 'VERIFIED',
  })
}

export function decodeCompletedCorroborations(
  input: unknown,
): CompletedCorroborationResponse {
  const value = object(input)

  exactFields(value, ['completed'])

  if (!Array.isArray(value.completed)) {
    return invalid()
  }

  const completed = value.completed.map(
    decodeCompletedCorroboration,
  )

  const requestIds = new Set<string>()
  const decisionIds = new Set<string>()

  for (const record of completed) {
    if (
      requestIds.has(record.requestId) ||
      decisionIds.has(record.policyDecisionId)
    ) {
      return invalid()
    }

    requestIds.add(record.requestId)
    decisionIds.add(record.policyDecisionId)
  }

  return Object.freeze({
    completed: Object.freeze(completed),
  })
}

export function createCorroborationQueryService(
  apiClient: ApiClient,
) {
  return {
    getCompleted(signal?: AbortSignal) {
      return apiClient.request<CompletedCorroborationResponse>(
        '/api/corroboration/completed',
        decodeCompletedCorroborations,
        {
          method: 'GET',
          authenticated: true,
          expectedStatus: 200,
          ...(signal !== undefined ? { signal } : {}),
        },
      )
    },

    getOpportunities(signal?: AbortSignal) {
      return apiClient.request<CorroborationOpportunitiesResponse>(
        '/api/corroboration/opportunities',
        decodeCorroborationOpportunities,
        {
          method: 'GET',
          authenticated: true,
          expectedStatus: 200,
          ...(signal !== undefined ? { signal } : {}),
        },
      )
    },

    getReview(requestId: string, signal?: AbortSignal) {
      const id = identifier(requestId)

      return apiClient.request<CorroborationReviewRecord>(
        `/api/corroboration/requests/${encodeURIComponent(id)}/review`,
        input => {
          const review = decodeCorroborationReview(input)

          if (review.requestId !== id) {
            return invalid()
          }

          return review
        },
        {
          method: 'GET',
          authenticated: true,
          expectedStatus: 200,
          ...(signal !== undefined ? { signal } : {}),
        },
      )
    },
  }
}
