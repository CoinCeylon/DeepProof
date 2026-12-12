import { ChevronDown } from 'lucide-react'

import '../../styles/receiptTechnicalDetails.css'

/**
 * Internal presentation contract.
 * Not an authoritative HTTP response schema.
 */

export type CardanoRegistrationState =
  | 'PENDING'
  | 'CONFIRMED'
  | 'FAILED'
  | 'UNAVAILABLE'

export interface ReceiptTechnicalMetadata {
  readonly receiptId?: string
  readonly receiptVersion?: string
  readonly policyVersion?: number
  readonly commitment?: string
  readonly network?: string
  readonly metadataLabel?: string
  readonly registration?: CardanoRegistrationState
  readonly onChainStatus?: string
  readonly explorerUrl?: string
  readonly transactionHash?: string
  readonly saltIncluded?: boolean
  readonly midnightDirect?: string
  readonly midnightCorroboration?: string
}

interface ReceiptTechnicalDetailsProps {
  readonly metadata: ReceiptTechnicalMetadata
  readonly simulated?: boolean
}

const unavailable = 'Not available'

function displayText(value: unknown): string {
  return typeof value === 'string' &&
    value.trim().length > 0
    ? value
    : unavailable
}

function displayPolicy(value: unknown): string {
  return typeof value === 'number' &&
    Number.isSafeInteger(value) &&
    value > 0
    ? `v${value}`
    : unavailable
}

function displayRegistration(value: unknown): string {
  switch (value) {
    case 'PENDING':
      return 'Pending'
    case 'CONFIRMED':
      return 'Confirmed'
    case 'FAILED':
      return 'Failed'
    case 'UNAVAILABLE':
      return 'Unavailable'
    default:
      return unavailable
  }
}

function displaySalt(value: unknown): string {
  if (value === true) {
    return 'Included in portable JSON'
  }

  if (value === false) {
    return 'Not included in portable JSON'
  }

  return unavailable
}

export function ReceiptTechnicalDetails({
  metadata,
  simulated = false,
}: ReceiptTechnicalDetailsProps) {
  const explorerUrl =
    !simulated &&
    metadata.onChainStatus ===
      'Confirmed - commitment verified' &&
    typeof metadata.explorerUrl === 'string' &&
    /^https:\/\/preprod\.cardanoscan\.io\/transaction\/[0-9a-f]{64}$/.test(
      metadata.explorerUrl,
    ) &&
    typeof metadata.transactionHash === 'string' &&
    metadata.explorerUrl ===
      'https://preprod.cardanoscan.io/transaction/' +
        metadata.transactionHash
      ? metadata.explorerUrl
      : undefined

  const rows = [
    {
      label: 'Receipt ID',
      value: displayText(metadata.receiptId),
    },
    {
      label: 'Receipt version',
      value: displayText(metadata.receiptVersion),
    },
    {
      label: 'Applicable policy version',
      value: displayPolicy(metadata.policyVersion),
    },
    {
      label: 'Receipt commitment',
      value: displayText(metadata.commitment),
      monospace: true,
    },
    {
      label: 'Cardano network',
      value: displayText(metadata.network),
    },
    {
      label: 'Metadata label',
      value: displayText(metadata.metadataLabel),
    },
    {
      label: 'Cardano registration',
      value: displayRegistration(metadata.registration),
    },
    {
      label: 'Transaction hash',
      value: displayText(metadata.transactionHash),
      monospace: true,
    },
    {
      label: 'Salt',
      value: displaySalt(metadata.saltIncluded),
    },
    {
      label: 'Midnight - Direct response',
      value: displayText(metadata.midnightDirect),
    },
    {
      label: 'Midnight - Corroboration',
      value: displayText(metadata.midnightCorroboration),
    },
  ]

  return (
    <details className="dp-receipt-technical">
      <summary>
        <span>Technical details</span>
        <ChevronDown size={18} aria-hidden="true" />
      </summary>

      <div className="dp-receipt-technical-content">
        <h3>Technical Details - Read-only</h3>

        {simulated && (
          <p className="dp-receipt-technical-notice">
            Simulated receipt metadata -
            development preview only.
          </p>
        )}

        <dl className="dp-receipt-technical-list">
          {rows.map(row => (
            <div
              className="dp-receipt-technical-row"
              key={row.label}
            >
              <dt>{row.label}</dt>
              <dd
                className={
                  row.monospace
                    ? 'dp-receipt-technical-hash'
                    : undefined
                }
              >
                {row.value}
              </dd>
            </div>
          ))}
          {metadata.onChainStatus !== undefined && (
            <div className="dp-receipt-technical-row">
              <dt>Independent Cardano confirmation</dt>
              <dd>{displayText(metadata.onChainStatus)}</dd>
            </div>
          )}
        </dl>

        {explorerUrl && (
          <p className="dp-receipt-explorer">
            <a
              href={explorerUrl}
              target="_blank"
              rel="noopener noreferrer"
            >
              View transaction on Cardano explorer
            </a>
          </p>
        )}

        <div className="dp-receipt-registration-guidance">
          <p>
            Cardano registration and receipt
            commitment verification are separate.
          </p>

          {metadata.onChainStatus !== undefined &&
            metadata.registration === undefined && (
              <p>
                Registration-service status has not been
                independently established for this receipt.
                Uploaded registration claims are not
                authoritative.
              </p>
            )}

          {(
            metadata.registration === 'PENDING' ||
            metadata.registration === 'UNAVAILABLE'
          ) && (
            <p>
              Check status and reconcile before
              attempting another registration.
            </p>
          )}

          {metadata.registration === 'FAILED' && (
            <p>
              Retry only after confirming that
              no matching commitment exists.
            </p>
          )}
        </div>
      </div>
    </details>
  )
}