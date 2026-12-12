/**
 * Read-only presentation of independent Cardano
 * receipt verification.
 *
 * Uploaded registration claims are never authoritative.
 * On-chain confirmation does not establish the current
 * internal registration-service state.
 */

export interface CardanoPresentationInput {
  readonly cardanoCommitmentValid: boolean | null
  readonly cardanoVerification: {
    readonly cardanoCommitmentValid: boolean | null
    readonly status: string
    readonly network: string
    readonly metadataLabel: number
    readonly txHash: string | null
    readonly computedCommitment: string | null
    readonly onChainCommitment: string | null
  }
}

export interface CardanoVerificationPresentation {
  readonly onChainStatus: string
  readonly explorerUrl?: string
}

const hashPattern = /^[0-9a-f]{64}$/

function isHash(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    hashPattern.test(value)
  )
}

export function presentIndependentCardanoVerification(
  report: CardanoPresentationInput,
): CardanoVerificationPresentation {
  const verification = report.cardanoVerification

  if (
    verification.network !== 'preprod' ||
    verification.metadataLabel !== 2026 ||
    verification.cardanoCommitmentValid !==
      report.cardanoCommitmentValid
  ) {
    return {
      onChainStatus: 'Unavailable',
    }
  }

  switch (verification.status) {
    case 'VALID': {
      if (
        report.cardanoCommitmentValid !== true ||
        !isHash(verification.txHash) ||
        !isHash(verification.computedCommitment) ||
        !isHash(verification.onChainCommitment) ||
        verification.computedCommitment !==
          verification.onChainCommitment
      ) {
        return {
          onChainStatus: 'Unavailable',
        }
      }

      return {
        onChainStatus: 'Confirmed - commitment verified',
        explorerUrl:
          'https://preprod.cardanoscan.io/transaction/' +
          verification.txHash,
      }
    }

    case 'INVALID':
      return {
        onChainStatus:
          report.cardanoCommitmentValid === false
            ? 'Commitment verification failed'
            : 'Unavailable',
      }

    case 'PENDING':
      return {
        onChainStatus:
          report.cardanoCommitmentValid === null
            ? 'Pending confirmation'
            : 'Unavailable',
      }

    case 'MISSING':
      return {
        onChainStatus:
          report.cardanoCommitmentValid === null
            ? 'Matching commitment not established'
            : 'Unavailable',
      }

    case 'UNAVAILABLE':
    default:
      return {
        onChainStatus: 'Unavailable',
      }
  }
}
