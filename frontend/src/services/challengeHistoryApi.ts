import type { ApiClient } from './apiClient'

export type HistoryRequestStatus =
  | 'confirmed'
  | 'rejected'
  | 'expired'
  | 'cancelled'

export interface ChallengeHistoryItem {
  requestId: string
  challengeId: string
  requesterName: string
  requestType: string
  amountMinor: number | null
  currency: string | null
  issuedAt: string
  expiresAt: string
  policyVersion: number
  requestStatus: HistoryRequestStatus
  challengeState: 'used' | 'expired' | 'cancelled'
  senderResponse: 'CONFIRMED' | 'REJECTED' | null
  outcome: string | null
  reasonCode: string | null
  finalisedAt: string | null
  cancelledAt: string | null
}

export interface ChallengeHistoryResponse {
  challenges: ChallengeHistoryItem[]
}

const fields = [
  'requestId',
  'challengeId',
  'requesterName',
  'requestType',
  'amountMinor',
  'currency',
  'issuedAt',
  'expiresAt',
  'policyVersion',
  'requestStatus',
  'challengeState',
  'senderResponse',
  'outcome',
  'reasonCode',
  'finalisedAt',
  'cancelledAt',
] as const

function invalid(): never {
  throw new Error('Invalid challenge history response.')
}

function object(value: unknown): Record<string, unknown> {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    return invalid()
  }

  return value as Record<string, unknown>
}

function nonEmpty(value: unknown): value is string {
  return typeof value === 'string' &&
    value.trim().length > 0
}

function timestamp(value: unknown): value is string {
  if (
    typeof value !== 'string' ||
    !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{6})?Z$/.test(value)
  ) {
    return false
  }

  const parsed = Date.parse(value)

  return Number.isFinite(parsed) &&
    new Date(parsed).toISOString().slice(0, 19) ===
      value.slice(0, 19)
}

function timestampKey(value: string): string {
  return value.length === 20
    ? value.slice(0, 19) + '.000000Z'
    : value
}

const allowedOutcomes = new Set<string>(["DIRECTLY_AUTHORISED", "REJECTED", "CORROBORATED_NOT_AUTHORISED", "UNVERIFIED"])

function decodeItem(value: unknown): ChallengeHistoryItem {
  const item = object(value)

  if (
    Object.keys(item).length !== fields.length ||
    !fields.every(field =>
      Object.prototype.hasOwnProperty.call(item, field)
    )
  ) {
    return invalid()
  }

  if (
    !nonEmpty(item.requestId) ||
    !/^req_[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(item.requestId) ||
    !nonEmpty(item.challengeId) ||
    !/^ch_[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(item.challengeId) ||
    !nonEmpty(item.requesterName) ||
    !nonEmpty(item.requestType) ||
    (item.reasonCode !== null &&
      !nonEmpty(item.reasonCode)) ||
    typeof item.policyVersion !== 'number' ||
    !Number.isSafeInteger(item.policyVersion) ||
    item.policyVersion < 1 ||
    !timestamp(item.issuedAt) ||
    !timestamp(item.expiresAt) ||
    timestampKey(item.issuedAt) >= timestampKey(item.expiresAt)
  ) {
    return invalid()
  }

  if (
    item.amountMinor !== null &&
    (
      typeof item.amountMinor !== 'number' ||
      !Number.isSafeInteger(item.amountMinor) ||
      item.amountMinor <= 0
    )
  ) {
    return invalid()
  }

  if (
    item.currency !== null &&
    (
      typeof item.currency !== 'string' ||
      !/^[A-Z]{3}$/.test(item.currency)
    )
  ) {
    return invalid()
  }

  if (
    (item.amountMinor === null) !==
    (item.currency === null)
  ) {
    return invalid()
  }

  const hasFinalisation =
    item.outcome !== null ||
    item.finalisedAt !== null ||
    (item.reasonCode !== null &&
      item.requestStatus !== 'cancelled')

  if (hasFinalisation) {
    if (
      typeof item.outcome !== 'string' ||
      !allowedOutcomes.has(item.outcome) ||
      !nonEmpty(item.reasonCode) ||
      !timestamp(item.finalisedAt) ||
      timestampKey(item.finalisedAt) <
        timestampKey(item.issuedAt)
    ) {
      return invalid()
    }
  }

  switch (item.requestStatus) {
    case 'confirmed':
      if (
        item.challengeState !== 'used' ||
        item.senderResponse !== 'CONFIRMED' ||
        item.cancelledAt !== null ||
        (hasFinalisation &&
          (item.outcome !== 'DIRECTLY_AUTHORISED' ||
           item.reasonCode !== 'SENDER_CONFIRMED'))
      ) {
        return invalid()
      }
      break

    case 'rejected':
      if (
        item.challengeState !== 'used' ||
        item.senderResponse !== 'REJECTED' ||
        item.cancelledAt !== null ||
        (hasFinalisation &&
          (item.outcome !== 'REJECTED' ||
           item.reasonCode !== 'SENDER_REJECTED'))
      ) {
        return invalid()
      }
      break

    case 'expired':
      if (
        item.challengeState !== 'expired' ||
        item.senderResponse !== null ||
        item.cancelledAt !== null ||
        item.outcome === 'DIRECTLY_AUTHORISED' ||
        (hasFinalisation &&
          (!timestamp(item.finalisedAt) ||
           timestampKey(item.finalisedAt) <
             timestampKey(item.expiresAt)))
      ) {
        return invalid()
      }
      break

    case 'cancelled':
      if (
        item.challengeState !== 'cancelled' ||
        item.senderResponse !== null ||
        item.outcome !== null ||
        item.finalisedAt !== null ||
        item.reasonCode !== 'REQUEST_CANCELLED' ||
        !timestamp(item.cancelledAt) ||
        timestampKey(item.cancelledAt) <
          timestampKey(item.issuedAt) ||
        timestampKey(item.cancelledAt) >=
          timestampKey(item.expiresAt)
      ) {
        return invalid()
      }
      break

    default:
      return invalid()
  }

  return item as unknown as ChallengeHistoryItem
}

export function decodeChallengeHistory(
  value: unknown,
): ChallengeHistoryResponse {
  const response = object(value)

  if (
    Object.keys(response).length !== 1 ||
    !Array.isArray(response.challenges)
  ) {
    return invalid()
  }

  const challenges = response.challenges.map(decodeItem)

  const requestIds = new Set<string>()
  const challengeIds = new Set<string>()

  for (const item of challenges) {
    if (
      requestIds.has(item.requestId) ||
      challengeIds.has(item.challengeId)
    ) {
      return invalid()
    }

    requestIds.add(item.requestId)
    challengeIds.add(item.challengeId)
  }

  return { challenges }
}

export function createChallengeHistoryService(
  client: ApiClient,
) {
  return {
    getHistory(signal?: AbortSignal) {
      return client.request(
        '/api/challenges/history',
        decodeChallengeHistory,
        {
          method: 'GET',
          expectedStatus: 200,
          ...(signal ? { signal } : {}),
        },
      )
    },
  }
}
