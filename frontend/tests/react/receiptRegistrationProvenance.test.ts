import { describe, expect, it } from 'vitest'

import {
  resolveRegistrationProvenance,
} from '../../src/components/receipts/receiptRegistrationProvenance'

import type {
  PortableReceiptEnvelope,
} from '../../src/services/receiptVerificationApi'

const salt = 'a'.repeat(64)
const commitment = 'b'.repeat(64)
const txHash = 'c'.repeat(64)

function envelope(
  status = 'CONFIRMED',
): PortableReceiptEnvelope {
  return {
    receipt: {
      version: 1,
      receiptId: 'rcpt-test',
      requestId: 'req-test',
      requestHash: 'd'.repeat(64),
      outcome: 'DIRECTLY_AUTHORISED',
      policyVersion: 1,
      reasonCode: 'SENDER_CONFIRMED',
      evidence: [
        {
          signedPayload: {
            decision: 'CONFIRMED',
            requestId: 'req-test',
          },
          signature: 'original-signature',
          policyDecisionId: 'policy-test',
          receivedAt: '2026-12-10T08:56:10Z',
          acceptedAt: '2026-12-10T08:56:10Z',
        },
      ],
      createdAt: '2026-12-10T08:56:10Z',
    },
    salt,
    cardano: {
      network: 'preprod',
      metadataLabel: 2026,
      commitment,
      txHash,
      status,
    },
  } as unknown as PortableReceiptEnvelope
}

function alter(
  original: PortableReceiptEnvelope,
  update: (value: any) => void,
): PortableReceiptEnvelope {
  const copy = JSON.parse(JSON.stringify(original))
  update(copy)
  return copy as PortableReceiptEnvelope
}

describe('authenticated receipt registration provenance', () => {
  it('requires an authenticated stored receipt', () => {
    expect(
      resolveRegistrationProvenance(envelope(), null),
    ).toBeUndefined()
  })

  it.each([
    'PENDING',
    'CONFIRMED',
    'FAILED',
    'UNAVAILABLE',
  ])('uses authenticated registration state %s', status => {
    expect(
      resolveRegistrationProvenance(
        envelope('CONFIRMED'),
        envelope(status),
      ),
    ).toEqual({
      registration: status,
      registrationProvenance: 'authenticated-retrieval',
    })
  })

  it('ignores a conflicting uploaded registration claim', () => {
    expect(
      resolveRegistrationProvenance(
        envelope('FAILED'),
        envelope('CONFIRMED'),
      )?.registration,
    ).toBe('CONFIRMED')
  })

  it('allows an older receipt without a transaction hash', () => {
    const supplied = alter(
      envelope('PENDING'),
      value => {
        value.cardano.txHash = null
      },
    )

    expect(
      resolveRegistrationProvenance(
        supplied,
        envelope(),
      )?.registration,
    ).toBe('CONFIRMED')
  })

  it('allows different JSON object property ordering', () => {
    const supplied = alter(
      envelope(),
      value => {
        value.receipt = Object.fromEntries(
          Object.entries(value.receipt).reverse(),
        )
      },
    )

    expect(
      resolveRegistrationProvenance(
        supplied,
        envelope(),
      )?.registration,
    ).toBe('CONFIRMED')
  })

  const receiptChanges: Array<
    [string, (value: any) => void]
  > = [
    ['request ID', v => {
      v.receipt.requestId = 'another-request'
    }],
    ['receipt ID', v => {
      v.receipt.receiptId = 'another-receipt'
    }],
    ['request hash', v => {
      v.receipt.requestHash = 'e'.repeat(64)
    }],
    ['outcome', v => {
      v.receipt.outcome = 'REJECTED'
    }],
    ['policy version', v => {
      v.receipt.policyVersion = 2
    }],
    ['reason code', v => {
      v.receipt.reasonCode = 'SENDER_REJECTED'
    }],
    ['creation timestamp', v => {
      v.receipt.createdAt = '2026-12-11T00:00:00Z'
    }],
    ['signature', v => {
      v.receipt.evidence[0].signature = 'altered'
    }],
    ['signed payload', v => {
      v.receipt.evidence[0].signedPayload.decision =
        'REJECTED'
    }],
    ['acceptance timestamp', v => {
      v.receipt.evidence[0].acceptedAt =
        '2026-12-11T00:00:00Z'
    }],
    ['policy decision ID', v => {
      v.receipt.evidence[0].policyDecisionId =
        'another-policy'
    }],
    ['removed evidence', v => {
      v.receipt.evidence = []
    }],
    ['additional evidence', v => {
      v.receipt.evidence.push(v.receipt.evidence[0])
    }],
    ['additional receipt field', v => {
      v.receipt.extra = true
    }],
    ['salt', v => {
      v.salt = 'e'.repeat(64)
    }],
    ['commitment', v => {
      v.cardano.commitment = 'e'.repeat(64)
    }],
    ['network', v => {
      v.cardano.network = 'mainnet'
    }],
    ['metadata label', v => {
      v.cardano.metadataLabel = 2027
    }],
    ['transaction hash', v => {
      v.cardano.txHash = 'e'.repeat(64)
    }],
  ]

  it.each(receiptChanges)(
    'rejects mismatching %s',
    (_label, update) => {
      expect(
        resolveRegistrationProvenance(
          alter(envelope(), update),
          envelope(),
        ),
      ).toBeUndefined()
    },
  )

  it('preserves evidence array ordering', () => {
    const stored = alter(
      envelope(),
      value => {
        value.receipt.evidence.push({
          ...value.receipt.evidence[0],
          signature: 'second-signature',
        })
      },
    )

    const supplied = alter(
      stored,
      value => {
        value.receipt.evidence.reverse()
      },
    )

    expect(
      resolveRegistrationProvenance(
        supplied,
        stored,
      ),
    ).toBeUndefined()
  })

  it('rejects confirmed registration without a hash', () => {
    const stored = alter(
      envelope(),
      value => {
        value.cardano.txHash = null
      },
    )

    expect(
      resolveRegistrationProvenance(stored, stored),
    ).toBeUndefined()
  })

  it('rejects malformed stored transaction hashes', () => {
    const stored = alter(
      envelope(),
      value => {
        value.cardano.txHash = 'invalid'
      },
    )

    expect(
      resolveRegistrationProvenance(stored, stored),
    ).toBeUndefined()
  })

  it('rejects unsupported stored registration states', () => {
    const stored = envelope('UNKNOWN')

    expect(
      resolveRegistrationProvenance(stored, stored),
    ).toBeUndefined()
  })

  it('rejects matching but malformed salts', () => {
    const stored = alter(
      envelope(),
      value => {
        value.salt = 'invalid'
      },
    )

    expect(
      resolveRegistrationProvenance(stored, stored),
    ).toBeUndefined()
  })

  it('rejects matching but malformed commitments', () => {
    const stored = alter(
      envelope(),
      value => {
        value.cardano.commitment = 'invalid'
      },
    )

    expect(
      resolveRegistrationProvenance(stored, stored),
    ).toBeUndefined()
  })

  it('does not mutate either original receipt', () => {
    const supplied = envelope('PENDING')
    const stored = envelope('CONFIRMED')

    const suppliedBefore = JSON.stringify(supplied)
    const storedBefore = JSON.stringify(stored)

    resolveRegistrationProvenance(supplied, stored)

    expect(JSON.stringify(supplied)).toBe(suppliedBefore)
    expect(JSON.stringify(stored)).toBe(storedBefore)
  })

  it('returns immutable presentation metadata', () => {
    const result = resolveRegistrationProvenance(
      envelope(),
      envelope(),
    )

    expect(Object.isFrozen(result)).toBe(true)
  })
})
