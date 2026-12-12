import type {
  PortableReceiptEnvelope,
} from '../../services/receiptVerificationApi'

import type {
  CardanoRegistrationState,
} from './ReceiptTechnicalDetails'

/**
 * Presentation-only matching of a portable receipt
 * against an authenticated backend retrieval.
 *
 * The caller must supply a stored envelope obtained
 * through the current authenticated session.
 *
 * This helper does not authenticate its arguments,
 * retrieve receipts, verify cryptographic commitments,
 * or perform registration operations.
 */

export interface RegistrationProvenance {
  readonly registration: CardanoRegistrationState
  readonly registrationProvenance: 'authenticated-retrieval'
}

const hashPattern = /^[0-9a-f]{64}$/

function isHash(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    hashPattern.test(value)
  )
}

/**
 * Structural equality for already decoded JSON values.
 * Object property order is irrelevant; array order is
 * preserved. This is not a replacement for RFC 8785
 * cryptographic canonicalisation.
 */
function sameJson(
  left: unknown,
  right: unknown,
): boolean {
  if (left === right) {
    return true
  }

  if (
    left === null ||
    right === null ||
    typeof left !== 'object' ||
    typeof right !== 'object'
  ) {
    return false
  }

  if (Array.isArray(left) || Array.isArray(right)) {
    if (
      !Array.isArray(left) ||
      !Array.isArray(right) ||
      left.length !== right.length
    ) {
      return false
    }

    return left.every(
      (value, index) => sameJson(value, right[index]),
    )
  }

  const leftRecord = left as Record<string, unknown>
  const rightRecord = right as Record<string, unknown>

  const leftKeys = Object.keys(leftRecord)
  const rightKeys = Object.keys(rightRecord)

  if (leftKeys.length !== rightKeys.length) {
    return false
  }

  return leftKeys.every(
    key =>
      Object.prototype.hasOwnProperty.call(
        rightRecord,
        key,
      ) &&
      sameJson(leftRecord[key], rightRecord[key]),
  )
}

function isRegistrationState(
  value: unknown,
): value is CardanoRegistrationState {
  return (
    value === 'PENDING' ||
    value === 'CONFIRMED' ||
    value === 'FAILED' ||
    value === 'UNAVAILABLE'
  )
}

export function resolveRegistrationProvenance(
  supplied: PortableReceiptEnvelope,
  authenticatedStored: PortableReceiptEnvelope | null,
): RegistrationProvenance | undefined {
  if (authenticatedStored === null) {
    return undefined
  }

  const suppliedCardano = supplied.cardano
  const storedCardano = authenticatedStored.cardano

  if (
    typeof supplied.receipt.requestId !== 'string' ||
    supplied.receipt.requestId.length === 0 ||
    typeof supplied.receipt.receiptId !== 'string' ||
    supplied.receipt.receiptId.length === 0 ||
    supplied.receipt.requestId !==
      authenticatedStored.receipt.requestId ||
    supplied.receipt.receiptId !==
      authenticatedStored.receipt.receiptId ||
    !sameJson(
      supplied.receipt,
      authenticatedStored.receipt,
    ) ||
    !isHash(supplied.salt) ||
    supplied.salt !== authenticatedStored.salt ||
    suppliedCardano.network !== 'preprod' ||
    storedCardano.network !== 'preprod' ||
    suppliedCardano.metadataLabel !== 2026 ||
    storedCardano.metadataLabel !== 2026 ||
    !isHash(suppliedCardano.commitment) ||
    suppliedCardano.commitment !==
      storedCardano.commitment
  ) {
    return undefined
  }

  // An older receipt may lack a transaction hash.
  // An explicitly supplied hash must match the
  // authenticated stored transaction.
  if (
    suppliedCardano.txHash !== null &&
    (
      !isHash(suppliedCardano.txHash) ||
      suppliedCardano.txHash !== storedCardano.txHash
    )
  ) {
    return undefined
  }

  if (
    storedCardano.txHash !== null &&
    !isHash(storedCardano.txHash)
  ) {
    return undefined
  }

  if (
    !isRegistrationState(storedCardano.status) ||
    (
      storedCardano.status === 'CONFIRMED' &&
      !isHash(storedCardano.txHash)
    )
  ) {
    return undefined
  }

  // The supplied registration claim is deliberately
  // ignored. Only the authenticated retrieval supplies
  // the displayed registration status.
  return Object.freeze({
    registration: storedCardano.status,
    registrationProvenance: 'authenticated-retrieval',
  })
}
