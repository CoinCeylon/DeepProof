import type { VerificationEvidence } from '../../types/verificationPresentation'
import { ShieldCheck, ChevronDown } from 'lucide-react'

import { DetailList } from '../ui/DetailList'

import type {
  RequestDetailsResponse,
  WaitingStatusResponse,
} from '../../types/request'

interface RequestTechnicalDetailsProps {
  details: RequestDetailsResponse
  status: WaitingStatusResponse
  evidence?: VerificationEvidence
  section?: 'all' | 'checks' | 'technical'
  initiallyExpanded?: boolean
}

export function RequestTechnicalDetails({
  details,
  status,
  evidence,
  section = 'all',
  initiallyExpanded = false,
}: RequestTechnicalDetailsProps) {
  const cancelled = status.requestStatus === 'cancelled'
  const unavailable = 'Not yet reported'
  const corroboratedWithoutAuthorisation =
    !cancelled &&
    status.isFinal &&
    (
      String(status.outcome) === 'CORROBORATED_NOT_AUTHORISED' ||
      String(status.outcome) === 'NOT_DIRECTLY_AUTHORISED'
    )

  return (
    <>
      {section !== 'technical' && (
      <section className="dp-request-detail-panel">
        <div className="dp-request-panel-heading">
          <h2>Verification Checks</h2>
          <ShieldCheck size={18} aria-hidden="true" />
        </div>

        {evidence && (
          <p className="dp-verification-note">
            Simulated evidence - development preview only.
          </p>
        )}

        <DetailList items={[
          {
            key: 'integrity',
            label: 'Request Integrity',
            value: evidence?.requestIntegrity ?? unavailable,
          },
          {
            key: 'device',
            label: 'Device Validation',
            value: evidence?.deviceTrustAtAcceptance ?? unavailable,
          },
          {
            key: 'currentTrust',
            label: 'Current Device Trust',
            value: evidence?.currentDeviceTrust ?? unavailable,
          },
        ]} />
      </section>
      )}

      {section !== 'checks' && (
      <details
        className="dp-request-detail-panel dp-technical-details"
        open={initiallyExpanded}
      >
        <summary>
          <span>Technical Details</span>
          <ChevronDown size={18} aria-hidden="true" />
        </summary>

        {evidence && (
          <p className="dp-verification-note">
            Simulated evidence - development preview only.
          </p>
        )}

        {corroboratedWithoutAuthorisation && (
          <p className="dp-verification-note">
            No direct sender signature was accepted.
            Corroborator signatures and proofs do not constitute
            direct sender authorisation.
          </p>
        )}

        <div className="dp-technical-groups">
          <div className="dp-technical-group">
            <h3>Request &amp; Device Verification</h3>
            <DetailList items={[
{
            key: 'policy',
            label: 'Applicable Policy Version',
            value: status.policyVersion,
          },
          {
            key: 'hash',
            label: 'Request Hash',
            value: details.request.requestHash,
            monospace: true,
          },
          {
            key: 'challenge',
            label: 'Challenge ID',
            value: details.challenge.challengeId,
            monospace: true,
          },
          {
            key: 'state',
            label: 'Challenge State',
            value: status.challengeState,
          },
          {
            key: 'signature',
            label: 'Digital Signature',
            value: evidence?.digitalSignature ?? unavailable,
          },
          {
            key: 'integrity',
            label: 'Request Integrity',
            value: evidence?.requestIntegrity ?? unavailable,
          },
          {
            key: 'trustSigning',
            label: 'Device Trust at Signing',
            value: evidence?.deviceTrustAtSigning ?? unavailable,
          },
          {
            key: 'trustAcceptance',
            label: 'Device Trust at Acceptance',
            value: evidence?.deviceTrustAtAcceptance ?? unavailable,
          },
          {
            key: 'trustCurrent',
            label: 'Current Device Trust',
            value: evidence?.currentDeviceTrust ?? unavailable,
          },
            ]} />
          </div>

          <div className="dp-technical-group">
            <h3>Proofs &amp; Receipt Registration</h3>
            <DetailList items={[
{
            key: 'midnightDirect',
            label: 'Midnight - Direct Response',
            value: evidence?.midnightDirect ?? unavailable,
          },
          {
            key: 'midnightCorroboration',
            label: 'Midnight - Corroboration',
            value: evidence?.midnightCorroboration ?? unavailable,
          },
          {
            key: 'proofMode',
            label: 'Proof Verification Mode',
            value: evidence?.proofMode ?? unavailable,
          },
          {
            key: 'receipt',
            label: 'Receipt Availability',
            value: cancelled
              ? 'No verification receipt issued'
              : (evidence?.receiptAvailability ?? unavailable),
          },
          {
            key: 'cardano',
            label: 'Cardano Registration',
            value: cancelled
              ? 'Not applicable'
              : (evidence?.cardanoRegistration ?? unavailable),
          },
          {
            key: 'network',
            label: 'Network',
            value: cancelled
              ? 'Not applicable'
              : (evidence?.network ?? unavailable),
          },
            ]} />
          </div>
        </div>

        {cancelled && (
          <p className="dp-verification-note">
            Previously accepted evidence and proofs are preserved.
            Cancellation does not produce a verification outcome.
          </p>
        )}
      </details>
      )}
    </>
  )
}
