import { describe, expect, it, vi } from 'vitest'

import type { ApiClient } from '../../src/services/apiClient'

import {
  decodeReceiptHistoryItem,
} from '../../src/services/receiptQuery'

import {
  createReceiptVerificationApi,
  decodePortableReceiptEnvelope,
  decodeStoredReceiptEnvelope,
  decodeReceiptVerificationReport,
} from '../../src/services/receiptVerificationApi'

const requestId =
  'req_12345678-1234-4234-8234-123456789abc'

const receiptId =
  'rcpt_12345678-1234-4234-8234-123456789abc'

const createdAt = '2026-12-09T10:00:00Z'

const commitment = 'a'.repeat(64)

function envelope() {
  return {
    receipt: {
      version: 1,
      receiptId,
      requestId,
      requestHash: 'b'.repeat(64),
      outcome: 'UNVERIFIED',
      policyVersion: 1,
      reasonCode: 'NO_CORROBORATION',
      evidence: [],
      createdAt,
    },
    salt: 'c'.repeat(64),
    cardano: {
      network: 'preprod',
      metadataLabel: 2026,
      commitment,
      txHash: 'd'.repeat(64),
      status: 'CONFIRMED',
    },
  }
}

function history() {
  return decodeReceiptHistoryItem({
    requestId,
    receiptId,
    outcome: 'UNVERIFIED',
    reasonCode: 'NO_CORROBORATION',
    policyVersion: 1,
    finalisedAt: createdAt,
    receiptAvailable: true,
    cardanoStatus: 'CONFIRMED',
  })
}

function report() {
  return {
    signatureValid: true,
    requestBindingValid: true,
    validWhenSigned: true,
    historicalAcceptanceValid: true,
    outcomeConsistencyValid: true,
    trustedNow: false,
    cardanoCommitmentValid: true,
    cardanoVerification: {
      cardanoCommitmentValid: true,
      status: 'VALID',
      network: 'preprod',
      metadataLabel: 2026,
      txHash: 'd'.repeat(64),
      computedCommitment: commitment,
      onChainCommitment: commitment,
      errorCode: null,
    },
  }
}

describe('portable receipt envelope', () => {
  it('preserves the complete original envelope', () => {
    const source = envelope()
    const result = decodePortableReceiptEnvelope(source)

    expect(result).toEqual(source)
    expect(result).not.toBe(source)
    expect(Object.isFrozen(result.receipt)).toBe(true)
    expect(Object.isFrozen(result.cardano)).toBe(true)
  })

  it('rejects unknown envelope fields', () => {
    expect(() =>
      decodePortableReceiptEnvelope({
        ...envelope(),
        signatureValid: true,
      }),
    ).toThrow()
  })

  it('rejects unsupported versions', () => {
    const source = envelope()
    source.receipt.version = 2

    expect(() =>
      decodePortableReceiptEnvelope(source),
    ).toThrow()
  })

  it('rejects malformed salt', () => {
    expect(() =>
      decodePortableReceiptEnvelope({
        ...envelope(),
        salt: 'invalid',
      }),
    ).toThrow()
  })

  it('rejects unsupported network', () => {
    const source = envelope()
    source.cardano.network = 'mainnet'

    expect(() =>
      decodePortableReceiptEnvelope(source),
    ).toThrow()
  })

  it('rejects unsupported metadata label', () => {
    const source = envelope()
    source.cardano.metadataLabel = 1

    expect(() =>
      decodePortableReceiptEnvelope(source),
    ).toThrow()
  })

  it('preserves stored receipt identity', () => {
    expect(
      decodeStoredReceiptEnvelope(envelope(), history()),
    ).toEqual(envelope())
  })

  it.each([
    ['requestId', 'req_12345678-1234-4234-8234-123456789abb'],
    ['receiptId', 'rcpt_12345678-1234-4234-8234-123456789abb'],
    ['outcome', 'REJECTED'],
    ['reasonCode', 'THRESHOLD_NOT_MET'],
    ['policyVersion', 2],
    ['createdAt', '2026-12-09T11:00:00Z'],
  ])('rejects stored receipt mismatch: %s', (key, value) => {
    const source = envelope()

    expect(() =>
      decodeStoredReceiptEnvelope({
        ...source,
        receipt: {
          ...source.receipt,
          [key]: value,
        },
      }, history()),
    ).toThrow()
  })

  it('allows a newer registration status', () => {
    const source = envelope()
    source.cardano.status = 'UNAVAILABLE'

    expect(
      decodeStoredReceiptEnvelope(source, history())
        .cardano.status,
    ).toBe('UNAVAILABLE')
  })

  it('rejects confirmed registration without transaction hash', () => {
    const source = envelope()

    expect(() =>
      decodeStoredReceiptEnvelope({
        ...source,
        cardano: {
          ...source.cardano,
          txHash: null,
        },
      }, history()),
    ).toThrow()
  })
})

describe('independent verification checks', () => {
  it('preserves historical validity and current distrust', () => {
    const result = decodeReceiptVerificationReport(report())

    expect(result.validWhenSigned).toBe(true)
    expect(result.historicalAcceptanceValid).toBe(true)
    expect(result.trustedNow).toBe(false)
    expect(result.cardanoCommitmentValid).toBe(true)
  })

  it.each([
    'signatureValid',
    'requestBindingValid',
    'validWhenSigned',
    'historicalAcceptanceValid',
    'outcomeConsistencyValid',
    'trustedNow',
  ])('preserves null independently: %s', key => {
    const source = {
      ...report(),
      [key]: null,
    }

    expect(
      decodeReceiptVerificationReport(source),
    ).toEqual(source)
  })

  it.each([
    'PENDING',
    'MISSING',
    'UNAVAILABLE',
  ])('preserves Cardano status %s', status => {
    const source = report()

    const result = decodeReceiptVerificationReport({
      ...source,
      cardanoCommitmentValid: null,
      cardanoVerification: {
        ...source.cardanoVerification,
        cardanoCommitmentValid: null,
        status,
        computedCommitment: null,
        onChainCommitment: null,
      },
    })

    expect(result.cardanoCommitmentValid).toBeNull()
    expect(result.cardanoVerification.status).toBe(status)
  })

  it('preserves failed Cardano verification', () => {
    const source = report()

    const result = decodeReceiptVerificationReport({
      ...source,
      cardanoCommitmentValid: false,
      cardanoVerification: {
        ...source.cardanoVerification,
        cardanoCommitmentValid: false,
        status: 'INVALID',
      },
    })

    expect(result.cardanoCommitmentValid).toBe(false)
  })

  it('rejects fabricated overall validity', () => {
    expect(() =>
      decodeReceiptVerificationReport({
        ...report(),
        overallValid: true,
      }),
    ).toThrow()
  })

  it('rejects non-boolean check values', () => {
    expect(() =>
      decodeReceiptVerificationReport({
        ...report(),
        signatureValid: 'true',
      }),
    ).toThrow()
  })

  it('rejects inconsistent nested Cardano validity', () => {
    expect(() =>
      decodeReceiptVerificationReport({
        ...report(),
        cardanoCommitmentValid: false,
      }),
    ).toThrow()
  })

  it('rejects mismatched VALID commitments', () => {
    const source = report()
    source.cardanoVerification.onChainCommitment =
      'f'.repeat(64)

    expect(() =>
      decodeReceiptVerificationReport(source),
    ).toThrow()
  })

  it('rejects VALID without transaction hash', () => {
    const source = report()

    expect(() =>
      decodeReceiptVerificationReport({
        ...source,
        cardanoVerification: {
          ...source.cardanoVerification,
          txHash: null,
        },
      }),
    ).toThrow()
  })

  it('does not let Cardano success override signature failure', () => {
    const result = decodeReceiptVerificationReport({
      ...report(),
      signatureValid: false,
    })

    expect(result.signatureValid).toBe(false)
    expect(result.cardanoCommitmentValid).toBe(true)
  })
})

describe('authenticated receipt transport', () => {
  it('retrieves the original receipt using the shared client', async () => {
    const request = vi.fn().mockResolvedValue(envelope())

    const api = createReceiptVerificationApi({
      request,
    } as unknown as ApiClient)

    await api.getStoredReceipt(history())

    expect(request).toHaveBeenCalledWith(
      `/api/receipts/${requestId}`,
      expect.any(Function),
      {
        method: 'GET',
        authenticated: true,
        expectedStatus: 200,
      },
    )
  })

  it('submits the original envelope without rewriting evidence', async () => {
    const request = vi.fn().mockResolvedValue(report())

    const api = createReceiptVerificationApi({
      request,
    } as unknown as ApiClient)

    await api.verifyReceipt(envelope())

    expect(request).toHaveBeenCalledWith(
      '/api/receipts/verify',
      decodeReceiptVerificationReport,
      {
        method: 'POST',
        body: envelope(),
        authenticated: true,
        expectedStatus: 200,
      },
    )
  })

  it('does not retrieve unavailable receipts', async () => {
    const request = vi.fn()

    const api = createReceiptVerificationApi({
      request,
    } as unknown as ApiClient)

    await expect(
      api.getStoredReceipt({
        ...history(),
        receiptAvailable: false,
        receiptId: null,
        cardanoStatus: 'UNAVAILABLE',
      }),
    ).rejects.toThrow()

    expect(request).not.toHaveBeenCalled()
  })

  it('rejects empty evidence for an authorised outcome', async () => {
    const request = vi.fn()

    const api = createReceiptVerificationApi({
      request,
    } as unknown as ApiClient)

    const source = envelope()
    source.receipt.outcome = 'DIRECTLY_AUTHORISED'

    await expect(
      api.verifyReceipt(source),
    ).rejects.toThrow()

    expect(request).not.toHaveBeenCalled()
  })

  it('rejects verification after session cancellation', async () => {
    const controller = new AbortController()

    const request = vi.fn().mockImplementation(async () => {
      controller.abort()
      return report()
    })

    const api = createReceiptVerificationApi({
      request,
    } as unknown as ApiClient)

    await expect(
      api.verifyReceipt(envelope(), controller.signal),
    ).rejects.toThrow()
  })

  it('rejects retrieval after session cancellation', async () => {
    const controller = new AbortController()

    const request = vi.fn().mockImplementation(async () => {
      controller.abort()
      return envelope()
    })

    const api = createReceiptVerificationApi({
      request,
    } as unknown as ApiClient)

    await expect(
      api.getStoredReceipt(history(), controller.signal),
    ).rejects.toThrow()
  })

  it('does not submit with an already cancelled session', async () => {
    const controller = new AbortController()
    controller.abort()

    const request = vi.fn()

    const api = createReceiptVerificationApi({
      request,
    } as unknown as ApiClient)

    await expect(
      api.verifyReceipt(envelope(), controller.signal),
    ).rejects.toThrow()

    expect(request).not.toHaveBeenCalled()
  })

  it('propagates backend failures without fabricating reports', async () => {
    const request = vi.fn().mockRejectedValue(
      new Error('Service unavailable'),
    )

    const api = createReceiptVerificationApi({
      request,
    } as unknown as ApiClient)

    await expect(
      api.verifyReceipt(envelope()),
    ).rejects.toThrow('Service unavailable')
  })
})

describe('historical Midnight response decoding', () => {
  it.each([true, false, null])(
    'preserves explicit historical proof result %s',
    value => {
      const source = {
        ...report(),
        midnightHistoricalProofValid: value,
      }

      const decoded =
        decodeReceiptVerificationReport(source)

      expect(decoded).toEqual(source)
      expect(decoded.midnightHistoricalProofValid).toBe(value)
    },
  )

  it('preserves legacy responses without inventing proof status', () => {
    const source = report()

    const decoded =
      decodeReceiptVerificationReport(source)

    expect(decoded).toEqual(source)

    expect(
      Object.prototype.hasOwnProperty.call(
        decoded,
        'midnightHistoricalProofValid',
      ),
    ).toBe(false)
  })

  it.each([
    'true',
    'false',
    'VERIFIED',
    1,
    0,
    {},
    [],
    undefined,
  ])('rejects invalid proof result %s', value => {
    expect(() =>
      decodeReceiptVerificationReport({
        ...report(),
        midnightHistoricalProofValid: value,
      }),
    ).toThrow()
  })

  it('still rejects unknown response fields', () => {
    expect(() =>
      decodeReceiptVerificationReport({
        ...report(),
        midnightHistoricalProofValid: true,
        overallValid: true,
      }),
    ).toThrow()
  })

  it('still rejects fabricated verification mode', () => {
    expect(() =>
      decodeReceiptVerificationReport({
        ...report(),
        midnightHistoricalProofValid: true,
        verificationMode: 'REAL_MIDNIGHT',
      }),
    ).toThrow()
  })

  it('still rejects missing required original fields', () => {
    const source: Record<string, unknown> = {
      ...report(),
      midnightHistoricalProofValid: true,
    }

    delete source.signatureValid

    expect(() =>
      decodeReceiptVerificationReport(source),
    ).toThrow()
  })

  it('still rejects invalid original check types', () => {
    expect(() =>
      decodeReceiptVerificationReport({
        ...report(),
        signatureValid: 'true',
        midnightHistoricalProofValid: true,
      }),
    ).toThrow()
  })

  it('still rejects inconsistent Cardano verification', () => {
    expect(() =>
      decodeReceiptVerificationReport({
        ...report(),
        cardanoCommitmentValid: false,
        midnightHistoricalProofValid: true,
      }),
    ).toThrow()
  })

  it('still rejects unknown nested Cardano fields', () => {
    const source = report()

    expect(() =>
      decodeReceiptVerificationReport({
        ...source,
        midnightHistoricalProofValid: true,
        cardanoVerification: {
          ...source.cardanoVerification,
          fabricated: true,
        },
      }),
    ).toThrow()
  })

  it('does not let Midnight success override signature failure', () => {
    const decoded =
      decodeReceiptVerificationReport({
        ...report(),
        signatureValid: false,
        midnightHistoricalProofValid: true,
      })

    expect(decoded.signatureValid).toBe(false)
    expect(decoded.midnightHistoricalProofValid).toBe(true)
  })

  it('preserves independent current device distrust', () => {
    const decoded =
      decodeReceiptVerificationReport({
        ...report(),
        trustedNow: false,
        midnightHistoricalProofValid: true,
      })

    expect(decoded.trustedNow).toBe(false)
    expect(decoded.midnightHistoricalProofValid).toBe(true)
  })

  it('preserves explicit historical proof failure', () => {
    const decoded =
      decodeReceiptVerificationReport({
        ...report(),
        midnightHistoricalProofValid: false,
      })

    expect(decoded.midnightHistoricalProofValid).toBe(false)
    expect(decoded.cardanoCommitmentValid).toBe(true)
  })

  it('returns immutable decoded response data', () => {
    const source = {
      ...report(),
      midnightHistoricalProofValid: true,
    }

    const decoded =
      decodeReceiptVerificationReport(source)

    expect(decoded).not.toBe(source)
    expect(Object.isFrozen(decoded)).toBe(true)
  })

  it('does not modify the supplied response', () => {
    const source = {
      ...report(),
      midnightHistoricalProofValid: false,
    }

    const before = JSON.stringify(source)

    decodeReceiptVerificationReport(source)

    expect(JSON.stringify(source)).toBe(before)
  })

  it('rejects malformed response containers', () => {
    for (const value of [null, [], 'invalid', 1]) {
      expect(() =>
        decodeReceiptVerificationReport(value),
      ).toThrow()
    }
  })
})


describe('Authoritative overall receipt validity', () => {
  function authoritativeFixture() {
    return {
      signatureValid: true,
      requestBindingValid: true,
      validWhenSigned: true,
      historicalAcceptanceValid: true,
      outcomeConsistencyValid: true,
      trustedNow: true,
      cardanoCommitmentValid: true,
      cardanoVerification: {
        cardanoCommitmentValid: true,
        status: 'VALID',
        network: 'preprod',
        metadataLabel: 2026,
        txHash: 'a'.repeat(64),
        computedCommitment: 'b'.repeat(64),
        onChainCommitment: 'b'.repeat(64),
        errorCode: null,
      },
    }
  }

  it.each([true, false, null])(
    'preserves authoritative verdict %s',
    value => {
      const decoded = decodeReceiptVerificationReport({
        ...authoritativeFixture(),
        overallReceiptValid: value,
      })

      expect(decoded.overallReceiptValid).toBe(value)
    },
  )

  it.each([true, false, null])(
    'preserves verdict alongside historical Midnight %s',
    value => {
      const decoded = decodeReceiptVerificationReport({
        ...authoritativeFixture(),
        midnightHistoricalProofValid: value,
        overallReceiptValid: value,
      })

      expect(decoded.midnightHistoricalProofValid).toBe(value)
      expect(decoded.overallReceiptValid).toBe(value)
    },
  )

  it.each([
    'true',
    'false',
    'null',
    1,
    0,
    [],
    {},
    undefined,
  ])(
    'rejects malformed authoritative verdict %j',
    value => {
      expect(() =>
        decodeReceiptVerificationReport({
          ...authoritativeFixture(),
          overallReceiptValid: value,
        }),
      ).toThrow()
    },
  )

  it('preserves legacy responses without a verdict', () => {
    const decoded = decodeReceiptVerificationReport(
      authoritativeFixture(),
    )

    expect(decoded.overallReceiptValid).toBeUndefined()
  })

  it('preserves older Midnight-enabled responses', () => {
    const decoded = decodeReceiptVerificationReport({
      ...authoritativeFixture(),
      midnightHistoricalProofValid: true,
    })

    expect(decoded.midnightHistoricalProofValid).toBe(true)
    expect(decoded.overallReceiptValid).toBeUndefined()
  })

  it('does not infer validity from successful checks', () => {
    const decoded = decodeReceiptVerificationReport({
      ...authoritativeFixture(),
      overallReceiptValid: null,
    })

    expect(decoded.overallReceiptValid).toBeNull()
  })

  it('preserves historical validity after later distrust', () => {
    const decoded = decodeReceiptVerificationReport({
      ...authoritativeFixture(),
      trustedNow: false,
      overallReceiptValid: true,
    })

    expect(decoded.overallReceiptValid).toBe(true)
    expect(decoded.trustedNow).toBe(false)
  })

  it('continues rejecting unsupported response fields', () => {
    expect(() =>
      decodeReceiptVerificationReport({
        ...authoritativeFixture(),
        overallReceiptValid: true,
        overallValid: true,
      }),
    ).toThrow()
  })

  it('continues validating existing verification fields', () => {
    expect(() =>
      decodeReceiptVerificationReport({
        ...authoritativeFixture(),
        signatureValid: 'true',
        overallReceiptValid: true,
      }),
    ).toThrow()
  })

  it('continues validating historical Midnight results', () => {
    expect(() =>
      decodeReceiptVerificationReport({
        ...authoritativeFixture(),
        midnightHistoricalProofValid: 'true',
        overallReceiptValid: true,
      }),
    ).toThrow()
  })

  it('continues validating Cardano response fields', () => {
    expect(() =>
      decodeReceiptVerificationReport({
        ...authoritativeFixture(),
        cardanoVerification: {
          ...authoritativeFixture().cardanoVerification,
          network: 'mainnet',
        },
        overallReceiptValid: true,
      }),
    ).toThrow()
  })

  it('does not mutate the supplied backend response', () => {
    const input = {
      ...authoritativeFixture(),
      midnightHistoricalProofValid: null,
      overallReceiptValid: true,
    }

    const original = JSON.stringify(input)

    const decoded = decodeReceiptVerificationReport(input)

    expect(JSON.stringify(input)).toBe(original)
    expect(Object.isFrozen(decoded)).toBe(true)
  })
})
