interface MidnightReceiptInput {
  readonly outcome: unknown
  readonly evidence: unknown
}

interface MidnightVerificationInput {
  readonly signatureValid: boolean | null
  readonly requestBindingValid: boolean | null
  readonly validWhenSigned: boolean | null
  readonly historicalAcceptanceValid: boolean | null
  readonly outcomeConsistencyValid: boolean | null
  readonly midnightHistoricalProofValid?: boolean | null
}

interface MidnightPresentation {
  readonly midnightDirect: string
  readonly midnightCorroboration: string
}

function isRecord(
  value: unknown,
): value is Record<string, unknown> {
  return (
    typeof value === 'object' &&
    value !== null &&
    !Array.isArray(value)
  )
}

/**
 * Presentation-only applicability mapping.
 *
 * Historical proof status comes only from the backend report.
 * This is not fresh cryptographic proof verification.
 * Uploaded receipt metadata is not a trusted proof source.
 */
export function presentReceiptMidnightEvidence(
  receipt: MidnightReceiptInput,
  report: MidnightVerificationInput,
): MidnightPresentation {
  const unavailable: MidnightPresentation = {
    midnightDirect: 'Unavailable',
    midnightCorroboration: 'Unavailable',
  }

  if (
    report.requestBindingValid !== true ||
    report.outcomeConsistencyValid !== true ||
    !Array.isArray(receipt.evidence)
  ) {
    return unavailable
  }

  if (
    receipt.outcome === 'UNVERIFIED' &&
    receipt.evidence.length === 0
  ) {
    return {
      midnightDirect: 'Not applicable - no direct evidence',
      midnightCorroboration:
        'Not applicable - no corroboration evidence',
    }
  }

  if (
    report.signatureValid !== true ||
    report.validWhenSigned !== true ||
    report.historicalAcceptanceValid !== true ||
    receipt.evidence.length === 0
  ) {
    return unavailable
  }

  const decisions: string[] = []

  for (const evidence of receipt.evidence) {
    if (
      !isRecord(evidence) ||
      !isRecord(evidence.signedPayload)
    ) {
      return unavailable
    }

    const decision = evidence.signedPayload.decision

    if (
      decision !== 'CONFIRMED' &&
      decision !== 'REJECTED' &&
      decision !== 'CORROBORATED'
    ) {
      return unavailable
    }

    decisions.push(decision)
  }

  const direct = decisions.some(
    decision =>
      decision === 'CONFIRMED' ||
      decision === 'REJECTED',
  )

  const corroboration =
    decisions.includes('CORROBORATED')

  return {
    midnightDirect: direct
      ? 'Not applicable - Midnight proof not required'
      : 'Not applicable - no direct evidence',

    // Historical acceptance alone cannot establish proof status.
    midnightCorroboration: corroboration
      ? report.midnightHistoricalProofValid === true
        ? 'Historical Midnight proof verified'
        : report.midnightHistoricalProofValid === false
          ? 'Historical proof verification failed'
          : 'Unavailable'
      : report.midnightHistoricalProofValid == null
        ? 'Not applicable - no corroboration evidence'
        : 'Unavailable',
  }
}