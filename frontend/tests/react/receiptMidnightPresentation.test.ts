import { describe, expect, it } from 'vitest'

import {
  presentReceiptMidnightEvidence,
} from '../../src/components/receipts/receiptMidnightPresentation'

const passed = {
  signatureValid: true,
  requestBindingValid: true,
  validWhenSigned: true,
  historicalAcceptanceValid: true,
  outcomeConsistencyValid: true,
}

const direct = {
  signedPayload: { decision: 'CONFIRMED' },
}

const rejected = {
  signedPayload: { decision: 'REJECTED' },
}

const corroborated = {
  signedPayload: { decision: 'CORROBORATED' },
}

const unavailable = {
  midnightDirect: 'Unavailable',
  midnightCorroboration: 'Unavailable',
}

describe('receipt Midnight evidence presentation', () => {
  it('does not require Midnight for direct confirmation', () => {
    expect(
      presentReceiptMidnightEvidence({
        outcome: 'DIRECTLY_AUTHORISED',
        evidence: [direct],
      }, passed),
    ).toEqual({
      midnightDirect:
        'Not applicable - Midnight proof not required',
      midnightCorroboration:
        'Not applicable - no corroboration evidence',
    })
  })

  it('does not require Midnight for direct rejection', () => {
    expect(
      presentReceiptMidnightEvidence({
        outcome: 'REJECTED',
        evidence: [rejected],
      }, passed).midnightDirect,
    ).toContain('Midnight proof not required')
  })

  it('does not invent corroboration proof verification', () => {
    expect(
      presentReceiptMidnightEvidence({
        outcome: 'CORROBORATED_NOT_AUTHORISED',
        evidence: [corroborated],
      }, passed),
    ).toEqual({
      midnightDirect:
        'Not applicable - no direct evidence',
      midnightCorroboration: 'Unavailable',
    })
  })

  it('handles direct and corroboration evidence independently', () => {
    expect(
      presentReceiptMidnightEvidence({
        outcome: 'DIRECTLY_AUTHORISED',
        evidence: [direct, corroborated],
      }, passed),
    ).toEqual({
      midnightDirect:
        'Not applicable - Midnight proof not required',
      midnightCorroboration: 'Unavailable',
    })
  })

  it('handles established empty evidence', () => {
    expect(
      presentReceiptMidnightEvidence({
        outcome: 'UNVERIFIED',
        evidence: [],
      }, {
        ...passed,
        signatureValid: null,
        validWhenSigned: null,
        historicalAcceptanceValid: null,
      }),
    ).toEqual({
      midnightDirect:
        'Not applicable - no direct evidence',
      midnightCorroboration:
        'Not applicable - no corroboration evidence',
    })
  })

  it.each([
    'signatureValid',
    'requestBindingValid',
    'validWhenSigned',
    'historicalAcceptanceValid',
    'outcomeConsistencyValid',
  ] as const)(
    'preserves unavailable presentation when %s fails',
    field => {
      expect(
        presentReceiptMidnightEvidence({
          outcome: 'DIRECTLY_AUTHORISED',
          evidence: [direct],
        }, {
          ...passed,
          [field]: false,
        }),
      ).toEqual(unavailable)
    },
  )

  it.each([
    'signatureValid',
    'requestBindingValid',
    'validWhenSigned',
    'historicalAcceptanceValid',
    'outcomeConsistencyValid',
  ] as const)(
    'preserves unavailable presentation when %s is unknown',
    field => {
      expect(
        presentReceiptMidnightEvidence({
          outcome: 'DIRECTLY_AUTHORISED',
          evidence: [direct],
        }, {
          ...passed,
          [field]: null,
        }),
      ).toEqual(unavailable)
    },
  )

  it.each([
    null,
    {},
    [null],
    [{}],
    [{ signedPayload: {} }],
    [{ signedPayload: { decision: 'UNKNOWN' } }],
  ])('rejects malformed evidence', evidence => {
    expect(
      presentReceiptMidnightEvidence({
        outcome: 'DIRECTLY_AUTHORISED',
        evidence,
      }, passed),
    ).toEqual(unavailable)
  })

  it('does not exempt empty direct evidence', () => {
    expect(
      presentReceiptMidnightEvidence({
        outcome: 'DIRECTLY_AUTHORISED',
        evidence: [],
      }, passed),
    ).toEqual(unavailable)
  })

  it('does not trust uploaded proof status', () => {
    expect(
      presentReceiptMidnightEvidence({
        outcome: 'CORROBORATED_NOT_AUTHORISED',
        evidence: [{
          ...corroborated,
          proofStatus: 'VERIFIED',
          verificationMode: 'REAL_MIDNIGHT',
        }],
      }, passed).midnightCorroboration,
    ).toBe('Unavailable')
  })
})

describe('authoritative historical Midnight result', () => {
  const receipt = {
    outcome: 'CORROBORATED_NOT_AUTHORISED',
    evidence: [{
      signedPayload: { decision: 'CORROBORATED' },
    }],
  }

  it.each([
    [true, 'Historical Midnight proof verified'],
    [false, 'Historical proof verification failed'],
    [null, 'Unavailable'],
  ] as const)(
    'maps backend proof result %s',
    (value, expected) => {
      expect(
        presentReceiptMidnightEvidence(receipt, {
          ...passed,
          midnightHistoricalProofValid: value,
        }).midnightCorroboration,
      ).toBe(expected)
    },
  )

  it('does not display success when request binding fails', () => {
    expect(
      presentReceiptMidnightEvidence(receipt, {
        ...passed,
        requestBindingValid: false,
        midnightHistoricalProofValid: true,
      }).midnightCorroboration,
    ).toBe('Unavailable')
  })

  it('does not display success when historical acceptance fails', () => {
    expect(
      presentReceiptMidnightEvidence(receipt, {
        ...passed,
        historicalAcceptanceValid: false,
        midnightHistoricalProofValid: true,
      }).midnightCorroboration,
    ).toBe('Unavailable')
  })
})
