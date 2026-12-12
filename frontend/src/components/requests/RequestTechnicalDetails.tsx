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
  initiallyExpanded?: boolean
  section?: 'all' | 'checks' | 'technical'
}

export function RequestTechnicalDetails({
  details,
  status,
  evidence,
  initiallyExpanded = false,
  section = 'all',
}: RequestTechnicalDetailsProps) {
  const cancelled = status.requestStatus === 'cancelled'

  const detailsCancellation = details.cancellation
  const statusCancellation = status.cancellation

  const cancellation =
    cancelled &&
    details.request.status === 'cancelled' &&
    details.challenge.state === 'cancelled' &&
    status.challengeState === 'cancelled' &&
    status.isFinal === true &&
    status.outcome === null &&
    status.reasonCode === 'REQUEST_CANCELLED' &&
    status.requestId === details.request.requestId &&
    status.policyVersion === details.request.policyVersion &&
    status.expiresAt === details.challenge.expiresAt &&
    detailsCancellation &&
    statusCancellation &&
    detailsCancellation.requestId === details.request.requestId &&
    statusCancellation.requestId === details.request.requestId &&
    detailsCancellation.cancelledBy === details.request.requesterId &&
    statusCancellation.cancelledBy === details.request.requesterId &&
    detailsCancellation.cancelledAt ===
      statusCancellation.cancelledAt &&
    detailsCancellation.cancellationPolicyDecisionId ===
      statusCancellation.cancellationPolicyDecisionId
      ? detailsCancellation
      : undefined

  const unavailable = cancelled
    ? 'Not applicable'
    : 'Not yet reported'

  return (
    <>
      {section !== 'technical' && (
      <section className="dp-request-detail-panel">
        <div className="dp-request-panel-heading">
          <h2>Verification Checks</h2>
          <ShieldCheck size={18} aria-hidden="true" />
        </div>

        {evidence && evidence.simulated !== false && (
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
      <details className="dp-request-detail-panel dp-technical-details" open={initiallyExpanded}>
        <summary>
          <span>Technical Details</span>
          <ChevronDown size={18} aria-hidden="true" />
        </summary>

        {evidence && evidence.simulated !== false && (
          <p className="dp-verification-note">
            Simulated evidence - development preview only.
          </p>
        )}

        {status.isFinal &&
          status.outcome === 'CORROBORATED_NOT_AUTHORISED' && (
          <p className="dp-verification-note">
            No direct sender signature was accepted.
            Corroboration does not constitute direct authorisation.
          </p>
        )}
        <div className="dp-technical-groups">
          <div className="dp-technical-group">
            <h3>Request &amp; Device Verification</h3>
            <DetailList items={[
{
            key: 'requestId',
            label: 'Request ID',
            value: details.request.requestId,
            monospace: true,
          },
          {
            key: 'requesterId',
            label: 'Requester ID',
            value: details.request.requesterId,
            monospace: true,
          },
          {
            key: 'expectedSenderId',
            label: 'Expected Sender ID',
            value: details.request.expectedSenderId,
            monospace: true,
          },
          {
            key: 'circleId',
            label: 'Trusted Circle ID',
            value: details.request.circleId,
            monospace: true,
          },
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
            value: status.challengeState.charAt(0).toUpperCase() +
              status.challengeState.slice(1),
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
            value: cancelled ? 'No verification receipt issued' : (evidence?.receiptAvailability ?? unavailable),
          },
          {
            key: 'cardano',
            label: 'Cardano Registration',
            value: cancelled ? 'Not applicable' : (evidence?.cardanoRegistration ?? unavailable),
          },
          {
            key: 'network',
            label: 'Network',
            value: cancelled
              ? 'Not applicable'
              : evidence?.network === 'preprod'
                ? 'Cardano Preprod Testnet'
                : (evidence?.network ?? unavailable),
          },
          {
            key: 'receiptId',
            label: 'Receipt ID',
            value: cancelled
              ? 'Not applicable'
              : (evidence?.receiptId ?? unavailable),
            monospace: true,
          },
          {
            key: 'transactionHash',
            label: 'Cardano Transaction Hash',
            value: cancelled
              ? 'Not applicable'
              : (evidence?.transactionHash ?? unavailable),
            monospace: true,
          },
            ]} />
          </div>
        </div>

        {cancellation && (
          <div className="dp-technical-group">
            <h3>Cancellation Record</h3>
            <DetailList items={[
              {
                key: 'cancellationPolicyDecisionId',
                label: 'Cancellation Policy Decision ID',
                value: cancellation.cancellationPolicyDecisionId,
                monospace: true,
              },
              {
                key: 'cancelledById',
                label: 'Cancelled By ID',
                value: cancellation.cancelledBy,
                monospace: true,
              },
            ]} />
          </div>
        )}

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
