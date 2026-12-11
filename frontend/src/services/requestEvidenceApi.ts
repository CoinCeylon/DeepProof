import type { VerificationEvidence } from '../types/verificationPresentation'

const verificationStates = [
  'VERIFIED',
  'FAILED',
  'UNAVAILABLE',
  'PENDING',
  'NOT_APPLICABLE',
  'NOT_REQUIRED',
] as const

const receiptStates = [
  'NOT_AVAILABLE',
  'AVAILABLE',
  'PENDING',
  'FAILED',
  'UNAVAILABLE',
  'NOT_APPLICABLE',
] as const

const registrationStates = [
  'CONFIRMED',
  'PENDING',
  'FAILED',
  'UNAVAILABLE',
  'NOT_APPLICABLE',
] as const

const fields = [
  'requestId',
  'digitalSignature',
  'requestIntegrity',
  'deviceTrustAtSigning',
  'deviceTrustAtAcceptance',
  'currentDeviceTrust',
  'midnightDirect',
  'midnightCorroboration',
  'proofVerificationMode',
  'receiptAvailability',
  'receiptId',
  'cardanoRegistration',
  'cardanoNetwork',
  'cardanoTransactionHash',
] as const

const labels: Readonly<Record<string, string>> = {
  VERIFIED: 'Verified',
  FAILED: 'Failed',
  UNAVAILABLE: 'Unavailable',
  PENDING: 'Pending',
  NOT_APPLICABLE: 'Not applicable',
  NOT_REQUIRED: 'Not required',
  AVAILABLE: 'Available',
  NOT_AVAILABLE: 'Not available',
  CONFIRMED: 'Confirmed',
}

function state(
  value: unknown,
  allowed: readonly string[],
): string {
  if (
    typeof value !== 'string' ||
    !allowed.includes(value)
  ) {
    throw new Error('Invalid evidence verification state.')
  }

  return value
}

function nullableText(
  value: unknown,
  maximum = 128,
): string | null {
  if (value === null) {
    return null
  }

  if (
    typeof value !== 'string' ||
    value.length === 0 ||
    value.length > maximum ||
    value.trim() !== value ||
    /[\x00-\x1f\x7f]/.test(value)
  ) {
    throw new Error('Invalid evidence metadata.')
  }

  return value
}

export function decodeRequestEvidence(
  value: unknown,
  expectedRequestId: string,
): VerificationEvidence {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    throw new Error('Invalid evidence response.')
  }

  const record = value as Record<string, unknown>

  if (
    Object.keys(record).length !== fields.length ||
    fields.some(
      field => !Object.prototype.hasOwnProperty.call(
        record,
        field,
      ),
    )
  ) {
    throw new Error('Unexpected evidence response fields.')
  }

  if (record.requestId !== expectedRequestId) {
    throw new Error('Evidence request identity mismatch.')
  }

  const signature = state(
    record.digitalSignature,
    verificationStates,
  )

  const integrity = state(
    record.requestIntegrity,
    verificationStates,
  )

  const signing = state(
    record.deviceTrustAtSigning,
    verificationStates,
  )

  const acceptance = state(
    record.deviceTrustAtAcceptance,
    verificationStates,
  )

  const current = state(
    record.currentDeviceTrust,
    verificationStates,
  )

  const direct = state(
    record.midnightDirect,
    ['NOT_REQUIRED'],
  )

  const corroboration = state(
    record.midnightCorroboration,
    verificationStates,
  )

  const receipt = state(
    record.receiptAvailability,
    receiptStates,
  )

  const registration = state(
    record.cardanoRegistration,
    registrationStates,
  )

  const receiptId = nullableText(record.receiptId)
  const network = nullableText(record.cardanoNetwork)
  const transactionHash = nullableText(
    record.cardanoTransactionHash,
    64,
  )

  if (network !== null && network !== 'preprod') {
    throw new Error('Unexpected Cardano network.')
  }

  if (
    receipt === 'AVAILABLE' &&
    (
      network !== 'preprod' ||
      registration === 'NOT_APPLICABLE'
    )
  ) {
    throw new Error('Invalid available receipt registration.')
  }

  const proofMode = nullableText(
    record.proofVerificationMode,
  )

  if (
    transactionHash !== null &&
    !/^[0-9a-f]{64}$/.test(transactionHash)
  ) {
    throw new Error('Invalid Cardano transaction hash.')
  }

  if (
    receipt === 'AVAILABLE' &&
    receiptId === null
  ) {
    throw new Error('Available receipt has no identifier.')
  }

  if (
    registration === 'CONFIRMED' &&
    (
      receipt !== 'AVAILABLE' ||
      transactionHash === null ||
      network === null
    )
  ) {
    throw new Error('Incomplete confirmed registration.')
  }

  if (
    receipt !== 'AVAILABLE' &&
    (
      receiptId !== null ||
      transactionHash !== null ||
      network !== null
    )
  ) {
    throw new Error('Unexpected unavailable receipt metadata.')
  }

  return {
    simulated: false,
    directResponse: 'See authoritative request outcome',
    digitalSignature: labels[signature] ?? 'Unavailable',
    requestIntegrity: labels[integrity] ?? 'Unavailable',
    deviceTrustAtSigning: labels[signing] ?? 'Unavailable',
    deviceTrustAtAcceptance: labels[acceptance] ?? 'Unavailable',
    currentDeviceTrust: labels[current] ?? 'Unavailable',
    midnightDirect: labels[direct] ?? 'Unavailable',
    midnightCorroboration: labels[corroboration] ?? 'Unavailable',
    proofMode: proofMode ?? (
      corroboration === 'NOT_APPLICABLE'
        ? 'Not applicable'
        : 'Unavailable'
    ),
    receiptAvailability: labels[receipt] ?? 'Unavailable',
    cardanoRegistration: labels[registration] ?? 'Unavailable',
    network: network ?? 'Not available',
    receiptId: receiptId ?? 'Not available',
    transactionHash: transactionHash ?? 'Not available',
  }
}
