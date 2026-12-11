import type {
  ApplicableReceiptInput,
  ApplicableVerificationReport,
} from './applicableReceiptChecks'

import type {
  ReceiptCheckState,
} from './receiptVerification'

/**
 * Presentation applicability only.
 *
 * A null result is not automatically non-applicable.
 * The backend must establish the original request
 * binding and outcome consistency before an empty
 * evidence claim is used for this presentation.
 */
export function hasEstablishedEmptyEvidence(
  receipt: ApplicableReceiptInput,
  report: ApplicableVerificationReport,
): boolean {
  return (
    receipt.outcome === 'UNVERIFIED' &&
    Array.isArray(receipt.evidence) &&
    receipt.evidence.length === 0 &&
    report.requestBindingValid === true &&
    report.outcomeConsistencyValid === true
  )
}

export function evidenceCheckState(
  value: boolean | null,
  establishedEmptyEvidence: boolean,
): ReceiptCheckState {
  if (value === true) {
    return 'passed'
  }

  if (value === false) {
    return 'failed'
  }

  if (
    value === null &&
    establishedEmptyEvidence
  ) {
    return 'not-applicable'
  }

  return 'unavailable'
}