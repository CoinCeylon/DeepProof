import type { ApiClient } from './apiClient'

import {
  decodeReceiptHistoryItem,
} from './receiptQuery'

import type {
  ReceiptHistoryItem,
} from './receiptQuery'

export type VerificationValue = boolean | null

export type CardanoVerificationStatus =
  | 'VALID'
  | 'INVALID'
  | 'PENDING'
  | 'MISSING'
  | 'UNAVAILABLE'

export interface CardanoVerificationReport {
  readonly cardanoCommitmentValid: VerificationValue
  readonly status: CardanoVerificationStatus
  readonly network: 'preprod'
  readonly metadataLabel: 2026
  readonly txHash: string | null
  readonly computedCommitment: string | null
  readonly onChainCommitment: string | null
  readonly errorCode: string | null
}

export interface ReceiptVerificationReport {
  readonly signatureValid: VerificationValue
  readonly requestBindingValid: VerificationValue
  readonly validWhenSigned: VerificationValue
  readonly historicalAcceptanceValid: VerificationValue
  readonly outcomeConsistencyValid: VerificationValue
  readonly trustedNow: VerificationValue
  readonly cardanoCommitmentValid: VerificationValue
  readonly cardanoVerification: CardanoVerificationReport

  /**
   * Historical accepted Midnight corroboration proof result.
   *
   * Missing: legacy backend response.
   * Null: unavailable or not applicable.
   * True/false: explicit backend verification result.
   */
  readonly midnightHistoricalProofValid?: VerificationValue
  readonly overallReceiptValid?: VerificationValue
}

export interface PortableReceiptEnvelope {
  readonly receipt: Readonly<Record<string, unknown>>
  readonly salt: string
  readonly cardano: Readonly<Record<string, unknown>>
}

const HASH = /^[0-9a-f]{64}$/

const REQUEST_ID =
  /^req_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

const RECEIPT_ID =
  /^rcpt_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

const UTC =
  /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/

const OUTCOMES = new Set<string>([
  'DIRECTLY_AUTHORISED',
  'REJECTED',
  'CORROBORATED_NOT_AUTHORISED',
  'UNVERIFIED',
])

const REGISTRATION = new Set<string>([
  'PENDING',
  'CONFIRMED',
  'FAILED',
  'UNAVAILABLE',
])

const CHECKS = [
  'signatureValid',
  'requestBindingValid',
  'validWhenSigned',
  'historicalAcceptanceValid',
  'outcomeConsistencyValid',
  'trustedNow',
  'cardanoCommitmentValid',
] as const

const STATUS_VALUES: Record<
  CardanoVerificationStatus,
  VerificationValue
> = {
  VALID: true,
  INVALID: false,
  PENDING: null,
  MISSING: null,
  UNAVAILABLE: null,
}

function invalid(): never {
  throw new Error('Invalid receipt API data.')
}

function object(
  value: unknown,
  fields?: readonly string[],
): Record<string, unknown> {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    return invalid()
  }

  const result = value as Record<string, unknown>

  if (
    fields !== undefined &&
    (
      Object.keys(result).length !== fields.length ||
      fields.some(
        key => !Object.prototype.hasOwnProperty.call(result, key),
      )
    )
  ) {
    return invalid()
  }

  return result
}

function string(value: unknown): string {
  if (typeof value !== 'string' || value.length === 0) {
    return invalid()
  }

  return value
}

function hash(value: unknown): string {
  const result = string(value)

  if (!HASH.test(result)) {
    return invalid()
  }

  return result
}

function nullableHash(value: unknown): string | null {
  return value === null ? null : hash(value)
}

function timestamp(value: unknown): string {
  const result = string(value)

  if (
    !UTC.test(result) ||
    result.startsWith('0000-') ||
    !Number.isFinite(Date.parse(result)) ||
    new Date(result).toISOString() !==
      result.replace(/Z$/, '.000Z')
  ) {
    return invalid()
  }

  return result
}

function verificationValue(
  value: unknown,
): VerificationValue {
  if (value !== null && typeof value !== 'boolean') {
    return invalid()
  }

  return value
}

function freezeJson<T>(value: T): T {
  if (
    typeof value === 'object' &&
    value !== null
  ) {
    for (const child of Object.values(value)) {
      freezeJson(child)
    }

    Object.freeze(value)
  }

  return value
}

export function decodePortableReceiptEnvelope(
  value: unknown,
): PortableReceiptEnvelope {
  const envelope = object(value, [
    'receipt',
    'salt',
    'cardano',
  ])

  const receipt = object(envelope.receipt, [
    'version',
    'receiptId',
    'requestId',
    'requestHash',
    'outcome',
    'policyVersion',
    'reasonCode',
    'evidence',
    'createdAt',
  ])

  if (
    receipt.version !== 1 ||
    !REQUEST_ID.test(string(receipt.requestId)) ||
    !RECEIPT_ID.test(string(receipt.receiptId)) ||
    !OUTCOMES.has(string(receipt.outcome)) ||
    typeof receipt.policyVersion !== 'number' ||
    !Number.isSafeInteger(receipt.policyVersion) ||
    receipt.policyVersion < 1 ||
    !Array.isArray(receipt.evidence)
  ) {
    return invalid()
  }

  hash(receipt.requestHash)
  string(receipt.reasonCode)
  timestamp(receipt.createdAt)

  for (const item of receipt.evidence) {
    const evidence = object(item, [
      'signedPayload',
      'signature',
      'receivedAt',
      'acceptedAt',
      'policyDecisionId',
    ])

    if (
      Object.keys(object(evidence.signedPayload)).length === 0
    ) {
      return invalid()
    }

    string(evidence.signature)
    timestamp(evidence.receivedAt)
    timestamp(evidence.acceptedAt)
    string(evidence.policyDecisionId)
  }

  const salt = hash(envelope.salt)

  const cardano = object(envelope.cardano, [
    'network',
    'metadataLabel',
    'commitment',
    'txHash',
    'status',
  ])

  if (
    cardano.network !== 'preprod' ||
    cardano.metadataLabel !== 2026
  ) {
    return invalid()
  }

  nullableHash(cardano.commitment)
  nullableHash(cardano.txHash)
  string(cardano.status)

  return freezeJson(
    structuredClone({ receipt, salt, cardano }),
  )
}

export function decodeStoredReceiptEnvelope(
  value: unknown,
  expected: ReceiptHistoryItem,
): PortableReceiptEnvelope {
  const envelope = decodePortableReceiptEnvelope(value)

  const receipt = envelope.receipt
  const cardano = envelope.cardano

  if (
    !expected.receiptAvailable ||
    expected.receiptId === null ||
    receipt.requestId !== expected.requestId ||
    receipt.receiptId !== expected.receiptId ||
    receipt.outcome !== expected.outcome ||
    receipt.reasonCode !== expected.reasonCode ||
    receipt.policyVersion !== expected.policyVersion ||
    receipt.createdAt !== expected.finalisedAt ||
    !REGISTRATION.has(string(cardano.status)) ||
    cardano.commitment === null ||
    (
      cardano.status === 'CONFIRMED' &&
      cardano.txHash === null
    )
  ) {
    return invalid()
  }

  decodeReceiptHistoryItem({
    ...expected,
    cardanoStatus: cardano.status,
  })

  return envelope
}

function decodeLegacyReceiptVerificationReport(
  value: unknown,
): ReceiptVerificationReport {
  const report = object(value, [
    ...CHECKS,
    'cardanoVerification',
  ])

  for (const key of CHECKS) {
    verificationValue(report[key])
  }

  const cardano = object(report.cardanoVerification, [
    'cardanoCommitmentValid',
    'status',
    'network',
    'metadataLabel',
    'txHash',
    'computedCommitment',
    'onChainCommitment',
    'errorCode',
  ])

  const status = string(cardano.status)

  if (
    !Object.prototype.hasOwnProperty.call(
      STATUS_VALUES,
      status,
    ) ||
    cardano.network !== 'preprod' ||
    cardano.metadataLabel !== 2026
  ) {
    return invalid()
  }

  const validity = verificationValue(
    cardano.cardanoCommitmentValid,
  )

  if (
    validity !== STATUS_VALUES[
      status as CardanoVerificationStatus
    ] ||
    validity !== report.cardanoCommitmentValid
  ) {
    return invalid()
  }

  const txHash = nullableHash(cardano.txHash)

  const computed = nullableHash(
    cardano.computedCommitment,
  )

  const onChain = nullableHash(
    cardano.onChainCommitment,
  )

  if (
    cardano.errorCode !== null &&
    typeof cardano.errorCode !== 'string'
  ) {
    return invalid()
  }

  if (
    status === 'VALID' &&
    (
      txHash === null ||
      computed === null ||
      onChain === null ||
      computed !== onChain
    )
  ) {
    return invalid()
  }

  return freezeJson(
    structuredClone(report),
  ) as unknown as ReceiptVerificationReport
}

export function createReceiptVerificationApi(
  apiClient: ApiClient,
) {
  return {
    async getStoredReceiptByRequest(
      requestId: string,
      signal?: AbortSignal,
    ): Promise<{
      item: ReceiptHistoryItem
      envelope: PortableReceiptEnvelope
    }> {
      if (!/^req_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(requestId)) {
        throw new Error('Invalid request identifier.')
      }

      signal?.throwIfAborted()

      const result = await apiClient.request(
        `/api/receipts/${requestId}`,
        value => {
          const envelope = decodePortableReceiptEnvelope(value)
          const receipt = envelope.receipt

          if (receipt.requestId !== requestId) {
            throw new Error('Receipt request binding mismatch.')
          }

          const item = decodeReceiptHistoryItem({
            requestId,
            receiptId: receipt.receiptId,
            outcome: receipt.outcome,
            reasonCode: receipt.reasonCode,
            policyVersion: receipt.policyVersion,
            finalisedAt: receipt.createdAt,
            receiptAvailable: true,
            cardanoStatus: envelope.cardano.status,
          })

          return {
            item,
            envelope: decodeStoredReceiptEnvelope(value, item),
          }
        },
        {
          method: 'GET',
          authenticated: true,
          expectedStatus: 200,
          ...(signal === undefined ? {} : { signal }),
        },
      )

      signal?.throwIfAborted()
      return result
    },

    async getStoredReceipt(
      expected: ReceiptHistoryItem,
      signal?: AbortSignal,
    ): Promise<PortableReceiptEnvelope> {
      const item = decodeReceiptHistoryItem(expected)

      if (!item.receiptAvailable) {
        throw new Error('Stored receipt unavailable.')
      }

      signal?.throwIfAborted()

      const result = await apiClient.request(
        `/api/receipts/${item.requestId}`,
        value => decodeStoredReceiptEnvelope(value, item),
        {
          method: 'GET',
          authenticated: true,
          expectedStatus: 200,
          ...(signal === undefined ? {} : { signal }),
        },
      )

      signal?.throwIfAborted()

      return result
    },

    async verifyReceipt(
      value: unknown,
      signal?: AbortSignal,
    ): Promise<ReceiptVerificationReport> {
      signal?.throwIfAborted()

      const envelope = decodePortableReceiptEnvelope(value)

      if (
        Array.isArray(envelope.receipt.evidence) &&
        envelope.receipt.evidence.length === 0 &&
        envelope.receipt.outcome !== 'UNVERIFIED'
      ) {
        return invalid()
      }

      const result = await apiClient.request(
        '/api/receipts/verify',
        decodeReceiptVerificationReport,
        {
          method: 'POST',
          body: envelope,
          authenticated: true,
          expectedStatus: 200,
          ...(signal === undefined ? {} : { signal }),
        },
      )

      signal?.throwIfAborted()

      return result
    },
  }
}

/**
 * Decode the independent receipt verification response.
 *
 * Preserve strict validation of every existing field.
 * Accept only the explicitly supported historical
 * Midnight extension.
 */
function decodeReceiptVerificationReportWithMidnight(
  value: unknown,
): ReceiptVerificationReport {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    return decodeLegacyReceiptVerificationReport(value)
  }

  const source = value as Record<string, unknown>

  if (
    !Object.prototype.hasOwnProperty.call(
      source,
      'midnightHistoricalProofValid',
    )
  ) {
    return decodeLegacyReceiptVerificationReport(value)
  }

  const {
    midnightHistoricalProofValid,
    ...legacyResponse
  } = source

  if (
    midnightHistoricalProofValid !== null &&
    typeof midnightHistoricalProofValid !== 'boolean'
  ) {
    throw new Error(
      'Invalid historical Midnight verification result',
    )
  }

  const validated =
    decodeLegacyReceiptVerificationReport(legacyResponse)

  return Object.freeze({
    ...validated,
    midnightHistoricalProofValid,
  })
}


/**
 * Decode the authoritative backend verdict.
 *
 * Older backend responses may omit this field.
 * Missing or null never means valid.
 * All existing response validation remains mandatory.
 */
export function decodeReceiptVerificationReport(
  value: unknown,
): ReceiptVerificationReport {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    return decodeReceiptVerificationReportWithMidnight(value)
  }

  const source = value as Record<string, unknown>

  if (
    !Object.prototype.hasOwnProperty.call(
      source,
      'overallReceiptValid',
    )
  ) {
    return decodeReceiptVerificationReportWithMidnight(value)
  }

  const {
    overallReceiptValid,
    ...remainingResponse
  } = source

  if (
    overallReceiptValid !== null &&
    typeof overallReceiptValid !== 'boolean'
  ) {
    throw new Error(
      'Invalid authoritative receipt validity result',
    )
  }

  const validated =
    decodeReceiptVerificationReportWithMidnight(
      remainingResponse,
    )

  return Object.freeze({
    ...validated,
    overallReceiptValid,
  })
}
