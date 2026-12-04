import type { VerificationEvidence } from '../../types/verificationPresentation'
import { getDirectResponseLabel, getCorroborationGuidance } from '../../utils/resultPresentation'
import { ChevronDown } from 'lucide-react'

import { RequestTechnicalDetails } from './RequestTechnicalDetails'

import type {
  RequestDetailsResponse,
  WaitingStatusResponse,
} from '../../types/request'

interface Props {
  details: RequestDetailsResponse
  status: WaitingStatusResponse
  evidence?: VerificationEvidence
}

export function MobileVerificationSummary({
  details,
  status,
  evidence,
}: Props) {
  const pending =
    !status.isFinal &&
    status.challengeState === 'issued' &&
    (
      status.requestStatus === 'created' ||
      status.requestStatus === 'delivered'
    )

  const openingTime = new Intl.DateTimeFormat('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(status.corroborationAvailableAt))

  return (
    <div className="dp-mobile-verification">
      <section className="dp-mobile-status-card">
        <div className="dp-mobile-status-row">
          <span className="dp-mobile-status-dot purple" />
          <strong>Direct response</strong>
          <span>{pending ? 'Awaiting' : (evidence?.directResponse ?? getDirectResponseLabel(status))}</span>
        </div>

        <div className="dp-mobile-status-row">
          <span className="dp-mobile-status-dot teal" />
          <strong>Corroboration</strong>
          <span>
            {status.supportingCount} / {status.requiredCorroborations} supporting
          </span>
        </div>

        <p className="dp-mobile-opening-time">
          {!pending
            ? status.requestStatus === 'cancelled' ? 'Cancelled. Accepted evidence preserved.' : 'Response collection closed'
            : status.corroborationAvailable
              ? 'Corroboration available'
              : `Scheduled opening: ${openingTime}`}
        </p>

        <p className="dp-mobile-opening-time">Total responses received: {status.corroborationCount}</p>{status.concernCount > 0 && (
          <p className="dp-mobile-concern" role="alert">
            Accepted concerns: {status.concernCount}
          </p>
        )}

        <p className="dp-mobile-safety-note">
          {getCorroborationGuidance(status)}
        </p>
      </section>

      <details className="dp-mobile-technical">
        <summary>
          Verification &amp; technical details
          <ChevronDown size={16} />
        </summary>

        <p className="dp-mobile-safety-note">
          Eligible corroborator count: Not available
        </p>

        <RequestTechnicalDetails
          {...(evidence !== undefined ? { evidence } : {})}
          details={details}
          status={status}
        />
      </details>
    </div>
  )
}
