import type { VerificationEvidence } from '../../types/verificationPresentation'
import { getDirectResponseLabel, getCorroborationGuidance } from '../../utils/resultPresentation'
import { MessageSquare, Users } from 'lucide-react'
import type { WaitingStatusResponse } from '../../types/request'

interface VerificationPanelsProps {
  status: WaitingStatusResponse
  evidence?: VerificationEvidence
}

export function VerificationPanels({
  status,
  evidence,
}: VerificationPanelsProps) {
  const pending =
    !status.isFinal &&
    status.challengeState === 'issued' &&
    (
      status.requestStatus === 'created' ||
      status.requestStatus === 'delivered'
    )

  const progress = status.requiredCorroborations > 0
    ? Math.min(
        100,
        status.supportingCount /
        status.requiredCorroborations * 100,
      )
    : 0

  return (
    <>
      <section className="dp-request-detail-panel">
        <div className="dp-request-panel-heading">
          <h2>Direct Response</h2>
          <MessageSquare size={18} aria-hidden="true" />
        </div>

        <p className="dp-verification-description">
          {evidence?.directResponse ?? getDirectResponseLabel(status)}
        </p>
      </section>

      <section className="dp-request-detail-panel">
        <div className="dp-request-panel-heading">
          <h2>Corroboration</h2>
          <Users size={18} aria-hidden="true" />
        </div>

        <div className="dp-corroboration-count">
          <strong>{status.supportingCount}</strong>
          <span> / {status.requiredCorroborations} supporting</span>
        </div>

        <div
          className="dp-corroboration-progress"
          role="progressbar"
          aria-label="Supporting corroboration threshold"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progress}
        >
          <div style={{ width: `${progress}%` }} />
        </div>

        <p className="dp-verification-description">
          {!pending
            ? status.requestStatus === 'cancelled' ? 'Request cancelled. Previously accepted evidence is preserved.' : 'Response collection closed.'
            : status.corroborationAvailable
              ? 'Corroboration is available.'
              : 'Corroboration is not yet available.'}
        </p>

        <div className="dp-corroboration-breakdown">
          <span>Received: {status.corroborationCount}</span><span>Supporting: {status.supportingCount}</span>
          <span>Concerns: {status.concernCount}</span>
        </div>

        <p className="dp-verification-note">
          {getCorroborationGuidance(status)}
        </p>
      </section>
    </>
  )
}
