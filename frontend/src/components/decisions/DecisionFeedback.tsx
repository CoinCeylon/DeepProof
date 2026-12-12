import { formatRequestReference } from '../../utils/requestPresentation'
import type { DecisionFailure } from '../../utils/decisionFeedback'
import { Clock, Ban, ShieldAlert, WifiOff } from 'lucide-react'
import {
  CheckCircle2,
  ShieldX,
  AlertTriangle,
  ArrowLeft,
  RefreshCw,
  LockKeyhole,
} from 'lucide-react'
import { Link } from 'react-router'
import { ROUTES } from '../../routes/paths'
import { Button } from '../ui/Button'
import type { DecisionResponse } from '../../types/decision'
import '../../styles/decision-feedback.css'

interface DecisionFeedbackProps {
  result?: Pick<DecisionResponse, 'requestId' | 'decision' | 'deviceId' | 'signedAt'>
  signingDeviceName?: string
  error?: string
  failure?: DecisionFailure
  onRefresh?: (() => void) | undefined
}

export function DecisionFeedback({
  result,
  signingDeviceName,
  error,
  failure,
  onRefresh,
}: DecisionFeedbackProps) {
  const confirmed = result?.decision === 'CONFIRMED'
  const rejected = result?.decision === 'REJECTED'

  const title = confirmed
    ? 'Confirmation recorded'
    : rejected
      ? 'Rejection recorded'
      : failure?.title ?? 'Response unavailable'

  const Icon = confirmed
    ? CheckCircle2
    : rejected
      ? ShieldX
      : failure?.kind === 'expired'
        ? Clock
        : failure?.kind === 'cancelled'
          ? Ban
          : failure?.kind === 'already-recorded' ||
              failure?.kind === 'used' || failure?.kind === 'closed'
            ? LockKeyhole
            : failure?.kind === 'untrusted' ||
                failure?.kind === 'unauthorised'
              ? ShieldAlert
              : failure?.kind === 'uncertain'
                ? WifiOff
                : AlertTriangle

  return (
    <section
      className={`p3-feedback ${
        confirmed ? 'is-confirmed'
          : rejected ? 'is-rejected'
          : `is-unavailable is-${failure?.kind ?? "unavailable"}`
      }`}
      aria-labelledby="p3-feedback-title"
    >
      <div className="p3-feedback-card">
        <div className="p3-feedback-icon">
          <Icon size={42} strokeWidth={1.7} aria-hidden="true" />
        </div>

        <span className="p3-feedback-eyebrow">
          {result ? 'SIGNED RESPONSE' : 'RESPONSE STATUS'}
        </span>

        <h2 id="p3-feedback-title">{title}</h2>

        <p className="p3-feedback-description">
          {result
            ? `Your signed ${confirmed ? 'confirmation' : 'rejection'} has been successfully recorded.`
            : failure?.description ?? error ?? 'This request is not currently available for a response.'}
        </p>

        {result ? (
          <>
            <div className="p3-feedback-details">
              <div>
                <span>Request reference</span>
                <strong>{formatRequestReference(result.requestId)}</strong>
              </div>

              <div>
                <span>Your decision</span>
                <strong className="p3-feedback-decision">
                  {confirmed ? 'Confirmed' : 'Rejected'}
                </strong>
              </div>

              <div>
                <span>Signing device</span>
                <strong>
                  {signingDeviceName ?? 'Device name unavailable'}
                </strong>
              </div>

              <div>
                <span>Signed at</span>
                <strong>
                  {new Intl.DateTimeFormat('en-GB', {
                    day: '2-digit',
                    month: 'short',
                    year: 'numeric',
                    hour: '2-digit',
                    minute: '2-digit',
                    second: '2-digit',
                    hour12: true,
                  }).format(new Date(result.signedAt))}
                </strong>
              </div>
            </div>

            <details className="p3-feedback-technical">
              <summary>Technical details</summary>
              <div style={{ overflowWrap: 'anywhere' }}>
                <p>Request ID: {result.requestId}</p>
                <p>Signing device ID: {result.deviceId}</p>
              </div>
            </details>

            <div className="p3-feedback-note">
              <LockKeyhole size={17} aria-hidden="true" />
              <span>
                Your recorded response cannot be changed.
              </span>
            </div>
          </>
        ) : (
          <div className="p3-feedback-note">
            <AlertTriangle size={17} aria-hidden="true" />
            <span>
              Do not submit another response until the
              current request status has been verified.
            </span>
          </div>
        )}

        <div className="p3-feedback-actions">
          {!result && onRefresh && (
            <Button variant="secondary" onClick={onRefresh}>
              <RefreshCw size={16} aria-hidden="true" />
              Check request status
            </Button>
          )}

          <Link
            to={ROUTES.INBOX}
            className="p3-feedback-back"
            replace
          >
            <ArrowLeft size={17} aria-hidden="true" />
            Back to Inbox
          </Link>
        </div>
      </div>
    </section>
  )
}
