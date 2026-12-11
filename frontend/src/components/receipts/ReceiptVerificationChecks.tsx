import {
  CheckCircle2,
  XCircle,
  AlertCircle,
  MinusCircle,
  ShieldCheck,
} from 'lucide-react'

import {
  getReceiptCheckRows,
  getReceiptCheckLabel,
} from './receiptVerification'

import type {
  ReceiptCheckResults,
  ReceiptCheckState,
} from './receiptVerification'

import '../../styles/receiptVerification.css'

interface ReceiptVerificationChecksProps {
  readonly checks: ReceiptCheckResults
  readonly simulated?: boolean
  readonly labelFormat?: 'generic' | 'receipt'
}

const stateIcons = {
  passed: CheckCircle2,
  failed: XCircle,
  unavailable: AlertCircle,
  'not-applicable': MinusCircle,
}

const checkDescriptions: Record<string, string> = {
  signatureValid:
    'Validity of the recorded digital signature.',
  requestBindingValid:
    'Binding to the original verification request.',
  validWhenSigned:
    'Device trust at the original signing time.',
  trustedNow:
    'Device trust at the current verification time.',
  cardanoCommitmentValid:
    'Integrity of the registered Cardano commitment.',
  historicalAcceptanceValid:
    'Integrity of the historical acceptance evidence.',
  outcomeConsistencyValid:
    'Consistency of the recorded verification outcome.',
}

const receiptPassedLabels: Record<string, string> = {
  signatureValid: 'Valid',
  requestBindingValid: 'Passed',
  validWhenSigned: 'Trusted',
  trustedNow: 'Trusted',
  cardanoCommitmentValid: 'Confirmed',
  historicalAcceptanceValid: 'Accepted',
  outcomeConsistencyValid: 'Passed',
}

const receiptCheckLabels: Record<string, string> = {
  signatureValid: 'Digital signature',
  requestBindingValid: 'Request integrity',
  validWhenSigned: 'Device trust at signing',
  trustedNow: 'Current device trust',
  cardanoCommitmentValid: 'Cardano commitment',
  historicalAcceptanceValid: 'Historical backend acceptance',
  outcomeConsistencyValid: 'Outcome / policy consistency',
}

function CheckState({
  state,
  label,
}: {
  readonly state: ReceiptCheckState
  readonly label?: string | undefined
}) {
  const Icon = stateIcons[state]

  return (
    <span
      className={
        `dp-receipt-check-state dp-receipt-check-${state}`
      }
    >
      <Icon size={17} aria-hidden="true" />
      <span>{label ?? getReceiptCheckLabel(state)}</span>
    </span>
  )
}

export function ReceiptVerificationChecks({
  checks,
  simulated = false,
  labelFormat = 'generic',
}: ReceiptVerificationChecksProps) {
  const rows = getReceiptCheckRows(checks)

  return (
    <section
      className="dp-receipt-checks"
      aria-label="Verification Checks"
    >
      <header className="dp-receipt-checks-heading">
        <h2>Verification Checks</h2>
        <ShieldCheck size={21} aria-hidden="true" />
      </header>

      {simulated && (
        <p className="dp-receipt-preview-notice">
          Simulated verification evidence - development
          preview only.
        </p>
      )}

      <ul className="dp-receipt-check-list">
        {rows.map(row => (
          <li
            key={row.key}
            className="dp-receipt-check-row"
            data-check={row.key}
          >
            <div className="dp-receipt-check-copy">
              <strong>
                {labelFormat === 'receipt'
                  ? receiptCheckLabels[row.key]
                  : row.label}
              </strong>
              <p>{checkDescriptions[row.key]}</p>
            </div>

            <CheckState
              state={row.state}
              label={
                labelFormat === 'receipt' &&
                row.state === 'passed'
                  ? receiptPassedLabels[row.key]
                  : undefined
              }
            />
          </li>
        ))}
      </ul>

      {checks.trustedNow === 'failed' && (
        <p
          className="dp-receipt-trust-warning"
          role="alert"
        >
          Current device trust validation failed.
          This does not change the historical trust
          recorded at signing.
        </p>
      )}

      {rows.some(row => row.state === 'unavailable') && (
        <p className="dp-receipt-check-note">
          One or more verification checks are unavailable.
          Unavailable checks are not treated as passed.
        </p>
      )}

      {rows.some(row => row.state === 'not-applicable') && (
        <p className="dp-receipt-check-note">
          Not applicable is distinct from passed or failed.
        </p>
      )}

      <p className="dp-receipt-check-note">
        Receipt verification does not independently
        authorise the original request.
      </p>
    </section>
  )
}