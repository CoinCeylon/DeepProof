import { describe, expect, it } from 'vitest'

import {
  summariseApplicableReceiptChecks,
} from '../../src/components/receipts/applicableReceiptChecks'

import type {
  ApplicableVerificationReport,
} from '../../src/components/receipts/applicableReceiptChecks'

const signed = {
  outcome: 'DIRECTLY_AUTHORISED',
  evidence: [{}],
}

const empty = {
  outcome: 'UNVERIFIED',
  evidence: [],
}

const passed: ApplicableVerificationReport = {
  signatureValid: true,
  requestBindingValid: true,
  validWhenSigned: true,
  historicalAcceptanceValid: true,
  outcomeConsistencyValid: true,
  trustedNow: true,
  cardanoCommitmentValid: true,
}

const emptyPassed: ApplicableVerificationReport = {
  ...passed,
  signatureValid: null,
  validWhenSigned: null,
  historicalAcceptanceValid: null,
  trustedNow: null,
}

describe('applicable receipt verification summary', () => {
  it('summarises successful signed evidence checks', () => {
    expect(
      summariseApplicableReceiptChecks(signed, passed),
    ).toBe('passed')
  })

  it.each([
    'signatureValid',
    'requestBindingValid',
    'validWhenSigned',
    'historicalAcceptanceValid',
    'outcomeConsistencyValid',
    'cardanoCommitmentValid',
  ] as const)('fails when %s fails', field => {
    expect(
      summariseApplicableReceiptChecks(signed, {
        ...passed,
        [field]: false,
      }),
    ).toBe('failed')
  })

  it.each([
    'signatureValid',
    'requestBindingValid',
    'validWhenSigned',
    'historicalAcceptanceValid',
    'outcomeConsistencyValid',
    'cardanoCommitmentValid',
  ] as const)('is unavailable when %s is unknown', field => {
    expect(
      summariseApplicableReceiptChecks(signed, {
        ...passed,
        [field]: null,
      }),
    ).toBe('unavailable')
  })

  it('preserves historical checks after current distrust', () => {
    expect(
      summariseApplicableReceiptChecks(signed, {
        ...passed,
        trustedNow: false,
      }),
    ).toBe('passed')
  })

  it('does not require current trust availability', () => {
    expect(
      summariseApplicableReceiptChecks(signed, {
        ...passed,
        trustedNow: null,
      }),
    ).toBe('passed')
  })

  it.each([
    'REJECTED',
    'CORROBORATED_NOT_AUTHORISED',
    'UNVERIFIED',
  ])('preserves the distinct outcome %s', outcome => {
    const receipt = outcome === 'CORROBORATED_NOT_AUTHORISED'
      ? {
          outcome,
          evidence: [{
            signedPayload: {
              decision: 'CORROBORATED',
            },
          }],
        }
      : { ...signed, outcome }

    const report = outcome === 'CORROBORATED_NOT_AUTHORISED'
      ? {
          ...passed,
          midnightHistoricalProofValid: true,
        }
      : passed

    expect(
      summariseApplicableReceiptChecks(receipt, report),
    ).toBe('passed')
  })

  it('supports legitimate empty-evidence receipts', () => {
    expect(
      summariseApplicableReceiptChecks(empty, emptyPassed),
    ).toBe('passed')
  })

  it('requires Cardano verification for empty evidence', () => {
    expect(
      summariseApplicableReceiptChecks(empty, {
        ...emptyPassed,
        cardanoCommitmentValid: null,
      }),
    ).toBe('unavailable')
  })

  it('requires outcome consistency for empty evidence', () => {
    expect(
      summariseApplicableReceiptChecks(empty, {
        ...emptyPassed,
        outcomeConsistencyValid: false,
      }),
    ).toBe('failed')
  })

  it('requires request binding for empty evidence', () => {
    expect(
      summariseApplicableReceiptChecks(empty, {
        ...emptyPassed,
        requestBindingValid: false,
      }),
    ).toBe('failed')
  })

  it('rejects empty evidence for a directly authorised outcome', () => {
    expect(
      summariseApplicableReceiptChecks(
        { ...signed, evidence: [] },
        emptyPassed,
      ),
    ).toBe('failed')
  })

  it('does not discard contradictory evidence failures', () => {
    expect(
      summariseApplicableReceiptChecks(empty, {
        ...emptyPassed,
        signatureValid: false,
      }),
    ).toBe('failed')
  })

  it('does not accept contradictory evidence success', () => {
    expect(
      summariseApplicableReceiptChecks(empty, passed),
    ).toBe('unavailable')
  })

  it('prioritises known failures over unavailable checks', () => {
    expect(
      summariseApplicableReceiptChecks(signed, {
        ...passed,
        signatureValid: false,
        cardanoCommitmentValid: null,
      }),
    ).toBe('failed')
  })

  it('does not accept unknown outcomes', () => {
    expect(
      summariseApplicableReceiptChecks(
        { ...signed, outcome: 'UNKNOWN' },
        passed,
      ),
    ).toBe('unavailable')
  })

  it('does not accept malformed evidence', () => {
    expect(
      summariseApplicableReceiptChecks(
        { ...signed, evidence: null },
        passed,
      ),
    ).toBe('unavailable')
  })
})

describe('historical Midnight proof integration', () => {
  const direct = {
    outcome: 'DIRECTLY_AUTHORISED',
    evidence: [{
      signedPayload: { decision: 'CONFIRMED' },
    }],
  }

  const corroborated = {
    outcome: 'CORROBORATED_NOT_AUTHORISED',
    evidence: [{
      signedPayload: { decision: 'CORROBORATED' },
    }],
  }

  const mixed = {
    outcome: 'DIRECTLY_AUTHORISED',
    evidence: [
      ...direct.evidence,
      ...corroborated.evidence,
    ],
  }

  it.each([corroborated, mixed])(
    'requires explicit proof status',
    receipt => {
      expect(
        summariseApplicableReceiptChecks(receipt, passed),
      ).toBe('unavailable')
    },
  )

  it.each([corroborated, mixed])(
    'accepts validated historical proof',
    receipt => {
      expect(
        summariseApplicableReceiptChecks(receipt, {
          ...passed,
          midnightHistoricalProofValid: true,
        }),
      ).toBe('passed')
    },
  )

  it.each([corroborated, mixed])(
    'preserves explicit proof failure',
    receipt => {
      expect(
        summariseApplicableReceiptChecks(receipt, {
          ...passed,
          midnightHistoricalProofValid: false,
        }),
      ).toBe('failed')
    },
  )

  it.each([corroborated, mixed])(
    'preserves unavailable historical proof',
    receipt => {
      expect(
        summariseApplicableReceiptChecks(receipt, {
          ...passed,
          midnightHistoricalProofValid: null,
        }),
      ).toBe('unavailable')
    },
  )

  it('preserves direct receipt compatibility', () => {
    expect(
      summariseApplicableReceiptChecks(direct, passed),
    ).toBe('passed')
  })

  it('accepts null proof status for direct evidence', () => {
    expect(
      summariseApplicableReceiptChecks(direct, {
        ...passed,
        midnightHistoricalProofValid: null,
      }),
    ).toBe('passed')
  })

  it('does not accept unexpected direct proof success', () => {
    expect(
      summariseApplicableReceiptChecks(direct, {
        ...passed,
        midnightHistoricalProofValid: true,
      }),
    ).toBe('unavailable')
  })

  it('does not discard unexpected proof failure', () => {
    expect(
      summariseApplicableReceiptChecks(direct, {
        ...passed,
        midnightHistoricalProofValid: false,
      }),
    ).toBe('failed')
  })

  it('does not let proof success override signature failure', () => {
    expect(
      summariseApplicableReceiptChecks(corroborated, {
        ...passed,
        signatureValid: false,
        midnightHistoricalProofValid: true,
      }),
    ).toBe('failed')
  })

  it('does not let proof success override Cardano failure', () => {
    expect(
      summariseApplicableReceiptChecks(corroborated, {
        ...passed,
        cardanoCommitmentValid: false,
        midnightHistoricalProofValid: true,
      }),
    ).toBe('failed')
  })

  it('preserves known failure despite unexpected proof success', () => {
    expect(
      summariseApplicableReceiptChecks(direct, {
        ...passed,
        signatureValid: false,
        midnightHistoricalProofValid: true,
      }),
    ).toBe('failed')
  })

  it('preserves historical checks after current distrust', () => {
    expect(
      summariseApplicableReceiptChecks(corroborated, {
        ...passed,
        trustedNow: false,
        midnightHistoricalProofValid: true,
      }),
    ).toBe('passed')
  })

  it('does not trust uploaded proof metadata', () => {
    expect(
      summariseApplicableReceiptChecks({
        ...corroborated,
        evidence: [{
          ...corroborated.evidence[0],
          proofStatus: 'VERIFIED',
          verificationMode: 'REAL_MIDNIGHT',
        }],
      }, passed),
    ).toBe('unavailable')
  })

  it('preserves legitimate empty evidence', () => {
    expect(
      summariseApplicableReceiptChecks(empty, {
        ...emptyPassed,
        midnightHistoricalProofValid: null,
      }),
    ).toBe('passed')
  })

  it('rejects unexpected empty-evidence proof success', () => {
    expect(
      summariseApplicableReceiptChecks(empty, {
        ...emptyPassed,
        midnightHistoricalProofValid: true,
      }),
    ).toBe('unavailable')
  })

  it('preserves unexpected empty-evidence proof failure', () => {
    expect(
      summariseApplicableReceiptChecks(empty, {
        ...emptyPassed,
        midnightHistoricalProofValid: false,
      }),
    ).toBe('failed')
  })
})
