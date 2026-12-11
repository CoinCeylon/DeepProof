export type ApplicableCheckSummary =
  | 'passed'
  | 'failed'
  | 'unavailable'

export interface ApplicableReceiptInput {
  readonly outcome: unknown
  readonly evidence: unknown
}

export interface ApplicableVerificationReport {
  readonly signatureValid: boolean | null
  readonly requestBindingValid: boolean | null
  readonly validWhenSigned: boolean | null
  readonly historicalAcceptanceValid: boolean | null
  readonly outcomeConsistencyValid: boolean | null
  readonly trustedNow: boolean | null
  readonly cardanoCommitmentValid: boolean | null
  readonly midnightHistoricalProofValid?: boolean | null
}

/**
 * Presentation summary of applicable backend checks.
 * This is not a backend-issued aggregate verdict.
 * Current device trust is deliberately independent.
 */
export function summariseApplicableReceiptChecks(
  receipt: ApplicableReceiptInput,
  report: ApplicableVerificationReport,
): ApplicableCheckSummary {
  const supportedOutcomes = [
    'DIRECTLY_AUTHORISED',
    'REJECTED',
    'CORROBORATED_NOT_AUTHORISED',
    'UNVERIFIED',
  ]

  if (
    typeof receipt.outcome !== 'string' ||
    !supportedOutcomes.includes(receipt.outcome) ||
    !Array.isArray(receipt.evidence)
  ) {
    return 'unavailable'
  }

  const emptyEvidence = receipt.evidence.length === 0

  if (emptyEvidence && receipt.outcome !== 'UNVERIFIED') {
    return 'failed'
  }

  const required = [
    report.requestBindingValid,
    report.outcomeConsistencyValid,
    report.cardanoCommitmentValid,
  ]

  const containsCorroboration = receipt.evidence.some(
    (item: unknown) => {
      if (
        typeof item !== 'object' ||
        item === null ||
        Array.isArray(item)
      ) {
        return false
      }

      const payload =
        (item as Record<string, unknown>).signedPayload

      return (
        typeof payload === 'object' &&
        payload !== null &&
        !Array.isArray(payload) &&
        (payload as Record<string, unknown>).decision ===
          'CORROBORATED'
      )
    },
  )

  const requiresMidnight =
    containsCorroboration ||
    receipt.outcome === 'CORROBORATED_NOT_AUTHORISED'

  if (requiresMidnight) {
    required.push(report.midnightHistoricalProofValid ?? null)
  } else if (report.midnightHistoricalProofValid === false) {
    required.push(false)
  } else if (report.midnightHistoricalProofValid === true) {
    // Unexpected proof success cannot establish applicability.
    // Preserve any independently established failures.
    required.push(null)
  }

  if (!emptyEvidence) {
    required.push(
      report.signatureValid,
      report.validWhenSigned,
      report.historicalAcceptanceValid,
    )
  } else {
    const evidenceChecks = [
      report.signatureValid,
      report.validWhenSigned,
      report.historicalAcceptanceValid,
    ]

    // Unexpected evidence-dependent results must not
    // be silently discarded as not applicable.
    if (evidenceChecks.some(value => value === false)) {
      return 'failed'
    }

    if (evidenceChecks.some(value => value !== null)) {
      return required.some(value => value === false)
        ? 'failed'
        : 'unavailable'
    }
  }

  if (required.some(value => value === false)) {
    return 'failed'
  }

  if (required.every(value => value === true)) {
    return 'passed'
  }

  return 'unavailable'
}