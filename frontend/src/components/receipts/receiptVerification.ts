/**
 * Person 4 - Receipt verification presentation.
 *
 * Internal frontend presentation contract only.
 * Not an authoritative backend HTTP response decoder.
 *
 * Verification checks must originate from the backend
 * during live integration.
 */

export const RECEIPT_CHECKS = [
  {
    key: 'signatureValid',
    label: 'Digital Signature',
  },
  {
    key: 'requestBindingValid',
    label: 'Request Binding',
  },
  {
    key: 'validWhenSigned',
    label: 'Device Trust at Signing',
  },
  {
    key: 'trustedNow',
    label: 'Current Device Trust',
  },
  {
    key: 'cardanoCommitmentValid',
    label: 'Cardano Commitment',
  },
  {
    key: 'historicalAcceptanceValid',
    label: 'Historical Acceptance',
  },
  {
    key: 'outcomeConsistencyValid',
    label: 'Outcome Consistency',
  },
] as const

export type ReceiptCheckKey =
  (typeof RECEIPT_CHECKS)[number]['key']

export type ReceiptCheckState =
  | 'passed'
  | 'failed'
  | 'unavailable'
  | 'not-applicable'

export type ReceiptCheckResults = Readonly<
  Record<ReceiptCheckKey, ReceiptCheckState>
>

export type ReceiptCheckSummary =
  | 'checks-passed'
  | 'checks-failed'
  | 'incomplete'

export interface ReceiptCheckRow {
  readonly key: ReceiptCheckKey
  readonly label: string
  readonly state: ReceiptCheckState
}

export function createUnavailableReceiptChecks():
  ReceiptCheckResults {
  return {
    signatureValid: 'unavailable',
    requestBindingValid: 'unavailable',
    validWhenSigned: 'unavailable',
    trustedNow: 'unavailable',
    cardanoCommitmentValid: 'unavailable',
    historicalAcceptanceValid: 'unavailable',
    outcomeConsistencyValid: 'unavailable',
  }
}

export function isReceiptCheckState(
  value: unknown,
): value is ReceiptCheckState {
  return (
    value === 'passed' ||
    value === 'failed' ||
    value === 'unavailable' ||
    value === 'not-applicable'
  )
}

export function getReceiptCheckLabel(
  state: ReceiptCheckState,
): string {
  switch (state) {
    case 'passed':
      return 'Passed'
    case 'failed':
      return 'Failed'
    case 'unavailable':
      return 'Unavailable'
    case 'not-applicable':
      return 'Not applicable'
  }
}

export function getReceiptCheckRows(
  results: ReceiptCheckResults,
): readonly ReceiptCheckRow[] {
  return RECEIPT_CHECKS.map(check => ({
    ...check,
    state: isReceiptCheckState(results[check.key])
      ? results[check.key]
      : 'unavailable',
  }))
}

/**
 * Summarises the displayed checks, not the authoritative
 * receipt validity or original verification outcome.
 *
 * No receipt outcome or authorisation is inferred here.
 * Current trust failure does not rewrite historical trust.
 *
 * Not-applicable checks remain incomplete until their
 * applicability is established by the backend contract.
 */
export function summariseReceiptChecks(
  results: ReceiptCheckResults,
): ReceiptCheckSummary {
  const rows = getReceiptCheckRows(results)

  if (rows.some(row => row.state === 'failed')) {
    return 'checks-failed'
  }

  if (rows.every(row => row.state === 'passed')) {
    return 'checks-passed'
  }

  return 'incomplete'
}