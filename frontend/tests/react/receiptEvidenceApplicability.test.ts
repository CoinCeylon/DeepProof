import { describe, expect, it } from 'vitest'

import {
  evidenceCheckState,
  hasEstablishedEmptyEvidence,
} from '../../src/components/receipts/receiptEvidenceApplicability'

import type {
  ApplicableVerificationReport,
} from '../../src/components/receipts/applicableReceiptChecks'

const empty = {
  outcome: 'UNVERIFIED',
  evidence: [],
}

const report: ApplicableVerificationReport = {
  signatureValid: null,
  requestBindingValid: true,
  validWhenSigned: null,
  historicalAcceptanceValid: null,
  outcomeConsistencyValid: true,
  trustedNow: null,
  cardanoCommitmentValid: true,
}

describe('receipt evidence applicability', () => {
  it('establishes legitimate empty evidence', () => {
    expect(
      hasEstablishedEmptyEvidence(empty, report),
    ).toBe(true)
  })

  it.each([
    'DIRECTLY_AUTHORISED',
    'REJECTED',
    'CORROBORATED_NOT_AUTHORISED',
    'UNKNOWN',
  ])('rejects empty evidence applicability for %s', outcome => {
    expect(
      hasEstablishedEmptyEvidence(
        { ...empty, outcome },
        report,
      ),
    ).toBe(false)
  })

  it('does not exempt signed evidence', () => {
    expect(
      hasEstablishedEmptyEvidence(
        { ...empty, evidence: [{}] },
        report,
      ),
    ).toBe(false)
  })

  it('does not exempt malformed evidence', () => {
    expect(
      hasEstablishedEmptyEvidence(
        { ...empty, evidence: null },
        report,
      ),
    ).toBe(false)
  })

  it.each([false, null] as const)(
    'requires successful request binding: %s',
    requestBindingValid => {
      expect(
        hasEstablishedEmptyEvidence(empty, {
          ...report,
          requestBindingValid,
        }),
      ).toBe(false)
    },
  )

  it.each([false, null] as const)(
    'requires successful outcome consistency: %s',
    outcomeConsistencyValid => {
      expect(
        hasEstablishedEmptyEvidence(empty, {
          ...report,
          outcomeConsistencyValid,
        }),
      ).toBe(false)
    },
  )

  it('maps established non-applicable null checks', () => {
    expect(
      evidenceCheckState(null, true),
    ).toBe('not-applicable')
  })

  it('preserves unavailable checks otherwise', () => {
    expect(
      evidenceCheckState(null, false),
    ).toBe('unavailable')
  })

  it.each([true, false])(
    'never hides a failed check: applicability %s',
    applicable => {
      expect(
        evidenceCheckState(false, applicable),
      ).toBe('failed')
    },
  )

  it.each([true, false])(
    'preserves explicit successful checks: applicability %s',
    applicable => {
      expect(
        evidenceCheckState(true, applicable),
      ).toBe('passed')
    },
  )
})