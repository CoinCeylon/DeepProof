import { describe, expect, it } from 'vitest'

import {
  presentIndependentCardanoVerification,
  type CardanoPresentationInput,
} from '../../src/components/receipts/receiptCardanoPresentation'

const txHash = 'a'.repeat(64)
const commitment = 'b'.repeat(64)

const valid: CardanoPresentationInput = {
  cardanoCommitmentValid: true,
  cardanoVerification: {
    cardanoCommitmentValid: true,
    status: 'VALID',
    network: 'preprod',
    metadataLabel: 2026,
    txHash,
    computedCommitment: commitment,
    onChainCommitment: commitment,
  },
}

function report(
  status: string,
  value: boolean | null,
): CardanoPresentationInput {
  return {
    ...valid,
    cardanoCommitmentValid: value,
    cardanoVerification: {
      ...valid.cardanoVerification,
      status,
      cardanoCommitmentValid: value,
    },
  }
}

describe('independent Cardano presentation', () => {
  it('displays confirmed independently verified commitment', () => {
    expect(
      presentIndependentCardanoVerification(valid),
    ).toEqual({
      onChainStatus: 'Confirmed - commitment verified',
      explorerUrl:
        'https://preprod.cardanoscan.io/transaction/' +
        txHash,
    })
  })

  it('does not invent registration service status', () => {
    const result =
      presentIndependentCardanoVerification(valid)

    expect(result).not.toHaveProperty('registration')
    expect(result).not.toHaveProperty('registrationStatus')
  })

  it('ignores uploaded registration claims', () => {
    const supplied = {
      ...report('PENDING', null),
      registration: 'CONFIRMED',
      uploadedStatus: 'CONFIRMED',
    }

    expect(
      presentIndependentCardanoVerification(supplied),
    ).toEqual({
      onChainStatus: 'Pending confirmation',
    })
  })

  it('preserves explicit commitment failure', () => {
    expect(
      presentIndependentCardanoVerification(
        report('INVALID', false),
      ),
    ).toEqual({
      onChainStatus: 'Commitment verification failed',
    })
  })

  it('preserves pending confirmation', () => {
    expect(
      presentIndependentCardanoVerification(
        report('PENDING', null),
      ),
    ).toEqual({
      onChainStatus: 'Pending confirmation',
    })
  })

  it('preserves missing commitment evidence', () => {
    expect(
      presentIndependentCardanoVerification(
        report('MISSING', null),
      ),
    ).toEqual({
      onChainStatus: 'Matching commitment not established',
    })
  })

  it('preserves unavailable verification', () => {
    expect(
      presentIndependentCardanoVerification(
        report('UNAVAILABLE', null),
      ),
    ).toEqual({
      onChainStatus: 'Unavailable',
    })
  })

  it.each(['mainnet', 'preview', '', 'unknown'])(
    'rejects unsupported network %s',
    network => {
      expect(
        presentIndependentCardanoVerification({
          ...valid,
          cardanoVerification: {
            ...valid.cardanoVerification,
            network,
          },
        }),
      ).toEqual({
        onChainStatus: 'Unavailable',
      })
    },
  )

  it.each([0, 1, 2025, 2027])(
    'rejects incorrect metadata label %s',
    metadataLabel => {
      expect(
        presentIndependentCardanoVerification({
          ...valid,
          cardanoVerification: {
            ...valid.cardanoVerification,
            metadataLabel,
          },
        }),
      ).toEqual({
        onChainStatus: 'Unavailable',
      })
    },
  )

  it.each([
    null,
    '',
    'invalid',
    'a'.repeat(63),
    'a'.repeat(65),
    'A'.repeat(64),
    'https://example.com',
    '../transaction',
  ])('rejects invalid transaction hash %s', txHash => {
    expect(
      presentIndependentCardanoVerification({
        ...valid,
        cardanoVerification: {
          ...valid.cardanoVerification,
          txHash,
        },
      }),
    ).toEqual({
      onChainStatus: 'Unavailable',
    })
  })

  it('rejects mismatching on-chain commitment', () => {
    expect(
      presentIndependentCardanoVerification({
        ...valid,
        cardanoVerification: {
          ...valid.cardanoVerification,
          onChainCommitment: 'c'.repeat(64),
        },
      }),
    ).toEqual({
      onChainStatus: 'Unavailable',
    })
  })

  it('rejects missing computed commitment', () => {
    expect(
      presentIndependentCardanoVerification({
        ...valid,
        cardanoVerification: {
          ...valid.cardanoVerification,
          computedCommitment: null,
        },
      }),
    ).toEqual({
      onChainStatus: 'Unavailable',
    })
  })

  it('rejects missing on-chain commitment', () => {
    expect(
      presentIndependentCardanoVerification({
        ...valid,
        cardanoVerification: {
          ...valid.cardanoVerification,
          onChainCommitment: null,
        },
      }),
    ).toEqual({
      onChainStatus: 'Unavailable',
    })
  })

  it('rejects contradictory outer and nested checks', () => {
    expect(
      presentIndependentCardanoVerification({
        ...valid,
        cardanoCommitmentValid: false,
      }),
    ).toEqual({
      onChainStatus: 'Unavailable',
    })
  })

  it.each([
    ['VALID', false],
    ['VALID', null],
    ['INVALID', true],
    ['INVALID', null],
    ['PENDING', true],
    ['PENDING', false],
    ['MISSING', true],
    ['MISSING', false],
    ['UNAVAILABLE', true],
    ['UNKNOWN', true],
  ] as const)(
    'rejects inconsistent status %s and result %s',
    (status, value) => {
      expect(
        presentIndependentCardanoVerification(
          report(status, value),
        ),
      ).toEqual({
        onChainStatus: 'Unavailable',
      })
    },
  )

  it('does not mutate the verification report', () => {
    const before = JSON.stringify(valid)

    presentIndependentCardanoVerification(valid)

    expect(JSON.stringify(valid)).toBe(before)
  })
})
