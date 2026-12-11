import { formatRequestReference } from '../../utils/requestPresentation'
import type {
  ApplicableCheckSummary,
} from './applicableReceiptChecks'

import { ReceiptVerificationChecks } from './ReceiptVerificationChecks'
import { ReceiptTechnicalDetails } from './ReceiptTechnicalDetails'

import type {
  ReceiptCheckResults,
} from './receiptVerification'

import type {
  ReceiptTechnicalMetadata,
} from './ReceiptTechnicalDetails'

import '../../styles/receiptVerificationResult.css'

/**
 * Internal presentation contract.
 *
 * Receipt validity, original outcome and current trust
 * must be supplied independently by the authoritative
 * integration layer. No verdict is derived here.
 */

export type ReceiptValidity =
  | 'valid'
  | 'invalid'
  | 'unavailable'

export type ReceiptOriginalOutcome =
  | 'directly-authorised'
  | 'rejected'
  | 'not-directly-authorised'
  | 'unverified'
  | 'unavailable'

export type ReceiptCurrentTrust =
  | 'trusted'
  | 'not-trusted'
  | 'unavailable'
  | 'not-applicable'

export interface ReceiptResultPresentation {
  readonly requestId: string
  readonly validity: ReceiptValidity
  readonly applicableChecksSummary?: ApplicableCheckSummary
  readonly originalOutcome: ReceiptOriginalOutcome
  readonly currentTrust: ReceiptCurrentTrust
  readonly checks: ReceiptCheckResults
  readonly metadata: ReceiptTechnicalMetadata
}

interface ReceiptVerificationResultProps {
  readonly result: ReceiptResultPresentation
  readonly simulated?: boolean
  readonly onVerifyAnother: () => void
}

const validityLabels: Record<ReceiptValidity, string> = {
  valid: 'Valid',
  invalid: 'Invalid',
  unavailable: 'Unavailable',
}

const outcomeLabels: Record<ReceiptOriginalOutcome, string> = {
  'directly-authorised': 'Directly Authorised',
  rejected: 'Rejected',
  'not-directly-authorised': 'Not Directly Authorised',
  unverified: 'Unverified',

  unavailable: 'Unavailable',
}

const trustLabels: Record<ReceiptCurrentTrust, string> = {
  trusted: 'Trusted',
  'not-trusted': 'Not trusted',
  unavailable: 'Unavailable',
  'not-applicable': 'Not applicable',
}

function safeLabel(
  labels: Record<string, string>,
  value: unknown,
): string {
  return typeof value === 'string' &&
    Object.prototype.hasOwnProperty.call(labels, value)
    ? (labels[value] ?? 'Unavailable')
    : 'Unavailable'
}

function displayText(value: unknown): string {
  return typeof value === 'string' &&
    value.trim().length > 0
    ? value
    : 'Unavailable'
}

export function ReceiptVerificationResult({
  result,
  simulated = false,
  onVerifyAnother,
}: ReceiptVerificationResultProps) {
  const metadata = result.metadata

  const policyVersion =
    typeof metadata.policyVersion === 'number' &&
    Number.isSafeInteger(metadata.policyVersion) &&
    metadata.policyVersion > 0
      ? `v${metadata.policyVersion}`
      : 'Unavailable'

  return (
    <section
      className="dp-receipt-result"
      aria-label="Receipt Verification Result"
    >
      <div className="dp-receipt-result-summary">
        <h2>Receipt Verification Result</h2>

        {simulated && (
          <p
            className="dp-receipt-result-notice"
            role="status"
          >
            DEMO ONLY - Simulated receipt verification.
            No live verification has been performed.
          </p>
        )}

        <dl className="dp-receipt-result-verdicts">
          <div className="dp-receipt-primary-verdict">
            <dt>Receipt validity</dt>
            <dd
              className="dp-receipt-validity-value"
              data-validity={
                result.validity === 'valid'
                  ? 'valid'
                  : result.validity === 'invalid'
                    ? 'invalid'
                    : 'unavailable'
              }
            >
              <span
                className="dp-receipt-verdict-symbol"
                aria-hidden="true"
              />
              {safeLabel(validityLabels, result.validity)}
            </dd>
          </div>

          {result.applicableChecksSummary !== undefined && (
            <div>
              <dt>Applicable verification checks</dt>
              <dd
                className="dp-receipt-applicable-checks-value"
                data-check-summary={
                  result.applicableChecksSummary === 'passed'
                    ? 'passed'
                    : result.applicableChecksSummary === 'failed'
                      ? 'failed'
                      : 'unavailable'
                }
              >
                {result.applicableChecksSummary === 'passed'
                  ? 'All applicable checks passed'
                  : result.applicableChecksSummary === 'failed'
                    ? 'One or more applicable checks failed'
                    : 'Applicable checks incomplete'}
              </dd>
            </div>
          )}

          <div>
            <dt>Original outcome</dt>
            <dd>
              {safeLabel(
                outcomeLabels,
                result.originalOutcome,
              )}
            </dd>
          </div>

          <div>
            <dt>Current device trust</dt>
            <dd
              className="dp-receipt-current-trust-value"
              data-current-trust={
                result.currentTrust === 'trusted'
                  ? 'trusted'
                  : result.currentTrust === 'not-trusted'
                    ? 'not-trusted'
                    : result.currentTrust === 'not-applicable'
                      ? 'not-applicable'
                      : 'unavailable'
              }
            >
              {safeLabel(
                trustLabels,
                result.currentTrust,
              )}
            </dd>
          </div>
        </dl>

        <p className="dp-receipt-result-reference" title={displayText(result.requestId)}>
          Request {formatRequestReference(displayText(result.requestId))}
          {' · Receipt '}
          {displayText(metadata.receiptVersion)}
          {' · Policy '}
          {policyVersion}
        </p>

        <p className="dp-receipt-result-guidance">
          Receipt validity, original outcome and current
          device trust are separate results.
        </p>

        {result.originalOutcome ===
          'not-directly-authorised' && (
          <p className="dp-receipt-result-warning">
            Corroboration is not direct authorisation.
            Obtain a fresh direct response before acting.
          </p>
        )}

        {result.originalOutcome === 'unverified' && (
          <p className="dp-receipt-result-warning">
            The recorded original outcome is unverified.
            No direct authorisation is established.
            Obtain a fresh direct response before acting.
          </p>
        )}

        {result.originalOutcome === 'rejected' && (
          <p className="dp-receipt-result-warning">
            The recorded original outcome is rejected.
            A valid receipt does not reverse that outcome.
          </p>
        )}

        {result.applicableChecksSummary !== undefined &&
          result.validity === 'unavailable' && (
            <p className="dp-receipt-result-guidance">
              The applicable checks summary is derived from
              the individual backend verification results.
              An authoritative overall receipt validity verdict
              has not been established.
            </p>
          )}

        {result.validity !== 'valid' && (
          <p className="dp-receipt-result-warning">
            Do not rely on this receipt as verified evidence.
          </p>
        )}
      </div>

      <ReceiptVerificationChecks
        checks={result.checks}
        labelFormat="receipt"
        simulated={simulated}
      />

      <section
        className="dp-receipt-result-midnight"
        aria-label="Midnight evidence"
      >
        <h3>Midnight evidence</h3>

        <dl>
          <div>
            <dt>Direct response</dt>
            <dd>{displayText(metadata.midnightDirect)}</dd>
          </div>

          <div>
            <dt>Corroboration</dt>
            <dd>
              {displayText(metadata.midnightCorroboration)}
            </dd>
          </div>
        </dl>
      </section>

      <ReceiptTechnicalDetails
        metadata={metadata}
        simulated={simulated}
      />

      <div className="dp-receipt-result-actions">
        <button
          type="button"
          className="dp-receipt-result-button"
          onClick={onVerifyAnother}
        >
          Verify Another Receipt
        </button>
      </div>
    </section>
  )
}