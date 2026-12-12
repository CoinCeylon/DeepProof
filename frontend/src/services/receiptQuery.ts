import type { ApiClient } from './apiClient'

export type ReceiptOutcome =
  | 'DIRECTLY_AUTHORISED'
  | 'REJECTED'
  | 'CORROBORATED_NOT_AUTHORISED'
  | 'UNVERIFIED'

export type ReceiptRegistrationStatus =
  | 'PENDING'
  | 'CONFIRMED'
  | 'FAILED'
  | 'UNAVAILABLE'

export interface ReceiptHistoryItem {
  readonly requestId: string
  readonly receiptId: string | null
  readonly outcome: ReceiptOutcome
  readonly reasonCode: string
  readonly policyVersion: number
  readonly finalisedAt: string
  readonly receiptAvailable: boolean
  readonly cardanoStatus: ReceiptRegistrationStatus
}

export interface ReceiptHistoryResponse {
  readonly receipts: readonly ReceiptHistoryItem[]
}

const REQUEST_ID =
  /^req_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

const RECEIPT_ID =
  /^rcpt_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

const TIMESTAMP =
  /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/

const REASONS: Record<ReceiptOutcome, readonly string[]> = {
  DIRECTLY_AUTHORISED: ['SENDER_CONFIRMED'],
  REJECTED: ['SENDER_REJECTED'],
  CORROBORATED_NOT_AUTHORISED: ['THRESHOLD_MET'],
  UNVERIFIED: [
    'CORROBORATION_CONFLICT',
    'CORROBORATION_CONCERN',
    'THRESHOLD_NOT_MET',
    'NO_CORROBORATION',
  ],
}

const STATUSES = new Set<string>([
  'PENDING',
  'CONFIRMED',
  'FAILED',
  'UNAVAILABLE',
])

function invalid(): never {
  throw new Error('Invalid receipt history response.')
}

function object(
  value: unknown,
  fields: readonly string[],
): Record<string, unknown> {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    return invalid()
  }

  const record = value as Record<string, unknown>

  if (
    Object.keys(record).length !== fields.length ||
    fields.some(
      field => !Object.prototype.hasOwnProperty.call(record, field),
    )
  ) {
    return invalid()
  }

  return record
}

export function validateReceiptPage(
  limit: number,
  offset: number,
): void {
  if (
    !Number.isSafeInteger(limit) ||
    limit < 1 ||
    limit > 20 ||
    !Number.isSafeInteger(offset) ||
    offset < 0 ||
    offset > 1000000
  ) {
    throw new Error('Invalid receipt history page.')
  }
}

export function decodeReceiptHistoryItem(
  value: unknown,
): ReceiptHistoryItem {
  const record = object(value, [
    'requestId',
    'receiptId',
    'outcome',
    'reasonCode',
    'policyVersion',
    'finalisedAt',
    'receiptAvailable',
    'cardanoStatus',
  ])

  const {
    requestId,
    receiptId,
    outcome,
    reasonCode,
    policyVersion,
    finalisedAt,
    receiptAvailable,
    cardanoStatus,
  } = record

  if (
    typeof requestId !== 'string' ||
    !REQUEST_ID.test(requestId) ||
    typeof outcome !== 'string' ||
    !Object.prototype.hasOwnProperty.call(REASONS, outcome) ||
    typeof reasonCode !== 'string' ||
    !REASONS[outcome as ReceiptOutcome].includes(reasonCode) ||
    typeof policyVersion !== 'number' ||
    !Number.isSafeInteger(policyVersion) ||
    policyVersion < 1 ||
    typeof finalisedAt !== 'string' ||
    !TIMESTAMP.test(finalisedAt) ||
    !Number.isFinite(Date.parse(finalisedAt)) ||
    new Date(finalisedAt).toISOString() !==
      finalisedAt.replace(/Z$/, '.000Z') ||
    typeof receiptAvailable !== 'boolean' ||
    typeof cardanoStatus !== 'string' ||
    !STATUSES.has(cardanoStatus)
  ) {
    return invalid()
  }

  if (receiptAvailable) {
    if (
      typeof receiptId !== 'string' ||
      !RECEIPT_ID.test(receiptId)
    ) {
      return invalid()
    }
  } else if (
    receiptId !== null ||
    cardanoStatus !== 'UNAVAILABLE'
  ) {
    return invalid()
  }

  return Object.freeze({
    requestId,
    receiptId: receiptId as string | null,
    outcome: outcome as ReceiptOutcome,
    reasonCode,
    policyVersion,
    finalisedAt,
    receiptAvailable,
    cardanoStatus: cardanoStatus as ReceiptRegistrationStatus,
  })
}

export function decodeReceiptHistory(
  value: unknown,
): ReceiptHistoryResponse {
  const record = object(value, ['receipts'])

  if (
    !Array.isArray(record.receipts) ||
    record.receipts.length > 20
  ) {
    return invalid()
  }

  const receipts = record.receipts.map(
    decodeReceiptHistoryItem,
  )

  const requestIds = new Set<string>()
  const receiptIds = new Set<string>()

  for (const receipt of receipts) {
    if (requestIds.has(receipt.requestId)) {
      return invalid()
    }

    requestIds.add(receipt.requestId)

    if (receipt.receiptId !== null) {
      if (receiptIds.has(receipt.receiptId)) {
        return invalid()
      }

      receiptIds.add(receipt.receiptId)
    }
  }

  for (let index = 1; index < receipts.length; index++) {
    const previous = receipts[index - 1]
    const current = receipts[index]

    if (previous === undefined || current === undefined) {
      return invalid()
    }

    if (
      previous.finalisedAt < current.finalisedAt ||
      (
        previous.finalisedAt === current.finalisedAt &&
        previous.requestId < current.requestId
      )
    ) {
      return invalid()
    }
  }

  return Object.freeze({
    receipts: Object.freeze(receipts),
  })
}

export function createReceiptQueryService(
  apiClient: ApiClient,
) {
  return {
    async getHistory(
      limit = 20,
      offset = 0,
      signal?: AbortSignal,
    ): Promise<ReceiptHistoryResponse> {
      validateReceiptPage(limit, offset)
      signal?.throwIfAborted()

      const result = await apiClient.request(
        `/api/receipts?limit=${limit}&offset=${offset}`,
        decodeReceiptHistory,
        {
          method: 'GET',
          authenticated: true,
          expectedStatus: 200,
          ...(signal === undefined ? {} : { signal }),
        },
      )

      signal?.throwIfAborted()

      if (result.receipts.length > limit) {
        return invalid()
      }

      return result
    },
  }
}
