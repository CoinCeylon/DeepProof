import { getDecisionFailure } from '../utils/decisionFeedback'
import { DecisionFeedback } from '../components/decisions/DecisionFeedback'
import { BackgroundWaves } from '../components/common/BackgroundWaves'
import '../styles/direct-review-shell.css'
import { formatAmountMinor } from '../utils/amount'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { useAuth } from '../hooks/useAuth'
import { useDirectDecision } from '../hooks/useDirectDecision'
import { ROUTES } from '../routes/paths'
import { PageHeader } from '../components/ui/PageHeader'
import { Card } from '../components/ui/Card'
import { Button } from '../components/ui/Button'
import { Alert } from '../components/ui/Alert'
import { ArrowLeft, LockKeyhole, ShieldCheck, Smartphone } from 'lucide-react'
import { LoadingState } from '../components/ui/LoadingState'

import { DecisionConfirmation } from '../components/decisions/DecisionConfirmation'
import { DecisionCountdown } from '../components/decisions/DecisionCountdown'
import type { DirectDecision } from '../types/decision'
import '../styles/direct-review.css'

export function DirectReviewPage() {
  const { challengeId = '' } = useParams()
  const { sessionVersion } = useAuth()

  return (
    <DirectReviewContent
      key={`${sessionVersion}:${challengeId}`}
      challengeId={challengeId}
    />
  )
}

function DirectReviewContent({ challengeId }: { challengeId: string }) {
  const { identity } = useAuth()
  const workflow = useDirectDecision(challengeId)
  const recorded = workflow.result ?? workflow.status?.decision
  const [decision, setDecision] = useState<DirectDecision | null>(null)

  async function confirm() {
    if (!decision) return
    await workflow.submit(decision)
    setDecision(null)
  }

  return (
    <section className="p3-review">
      <BackgroundWaves />
      <Link to={ROUTES.INBOX} className="p3-back">
        <ArrowLeft size={16} aria-hidden="true" />
        Back to Inbox
      </Link>

      <PageHeader
        title={recorded ? "Decision Recorded" : workflow.blocked ? "Response Status" : "Sender Review"}
        description={recorded
          ? 'Your signed response has been recorded.'
          : workflow.blocked
            ? 'Your response status requires attention.'
            : `You are ${identity?.userId ?? 'the current user'}. Confirm or reject the locked request.`}
      />

      {recorded ? (
        <DecisionFeedback result={recorded} />
      ) : workflow.loading ? (
        <LoadingState message="Loading locked request..." />
      ) : workflow.blocked || !workflow.review ||
          (!workflow.canRespond && !workflow.submitting) ? (
        <DecisionFeedback
          failure={getDecisionFailure(
            workflow.errorCode,
            workflow.status?.state === 'CLOSED' ? 'closed' : workflow.status?.state === 'CANCELLED' ? 'cancelled' : workflow.status?.state === 'EXPIRED' ? 'expired' : workflow.review?.requestStatus,
            workflow.review?.challengeState,
            workflow.blocked && workflow.status?.state !== 'CLOSED',
          )}
          onRefresh={
            workflow.status?.state === 'PENDING' || !workflow.status
              ? workflow.reload
              : undefined
          }
        />
      ) : (
        <>
          <Card padding="md">
            <div className="p3-locked-meta">
              <span>Request ID: {workflow.review.requestId}</span>
              <span className="p3-locked-badge">
                <LockKeyhole size={13} aria-hidden="true" />
                Details locked
              </span>
            </div>

            <h2 className="p3-participants">
              Requester: {workflow.review.requestDetails.requesterId}
              <span className="p3-dot"> Â· </span>
              Sender: {workflow.review.requestDetails.expectedSenderId}
            </h2>

            <p className="p3-request-summary">
              {workflow.review.requestDetails.channel.charAt(0).toUpperCase() +
                workflow.review.requestDetails.channel.slice(1)}
              {' Â· '}
              {workflow.review.requestDetails.requestType
                .toLowerCase()
                .replace(/_/g, ' ')
                .replace(/^./, letter => letter.toUpperCase())}
              {workflow.review.requestDetails.amountMinor !== null &&
                workflow.review.requestDetails.currency !== null && (
                  <>
                    {' Â· '}
                    <strong>
                      {formatAmountMinor(
                        workflow.review.requestDetails.amountMinor,
                        workflow.review.requestDetails.currency,
                      )}
                    </strong>
                  </>
                )}
            </p>

            <p className="p3-destination">
              Destination: {workflow.review.requestDetails.recipientName ?? 'Not applicable'}
              {workflow.review.requestDetails.destinationAccount && (
                <> Â· Account {workflow.review.requestDetails.destinationAccount}</>
              )}
            </p>

            <p className="p3-description">
              {workflow.review.requestDetails.description}
            </p>

            <small className="p3-muted">
              The submitted request cannot be edited.
            </small>
          </Card>

          <div className="p3-review-grid">
            <Card>
              <h3 className="p3-eligibility">
                <ShieldCheck size={18} aria-hidden="true" />
                {workflow.review.isExpectedSender
                  ? 'Expected sender'
                  : 'Not eligible as sender'}
              </h3>

              <p className="p3-device">
                <Smartphone size={16} aria-hidden="true" />
                Device: {identity?.deviceId ?? 'Unavailable'}
              </p>

              <small className="p3-muted">
                Your response will be signed by this device.
                Device eligibility is validated by the backend.
              </small>
            </Card>

            <DecisionCountdown expiresAt={workflow.review.expiresAt} />
          </div>

          <Alert variant="warning" title="Confirm only if you made this request and all details are correct.">
              Confirm is direct authorisation from your registered device.
              Reject if anything is wrong.
            </Alert>

            <div className="p3-review-actions">
              <Button
                variant="secondary"
                disabled={!workflow.canRespond}
                onClick={() => setDecision('REJECTED')}
              >
                Reject
              </Button>
              <Button
                disabled={!workflow.canRespond}
                onClick={() => setDecision('CONFIRMED')}
              >
                Confirm
              </Button>
            </div>


          <DecisionConfirmation
            decision={decision}
            loading={workflow.submitting}
            onConfirm={() => { void confirm() }}
            onCancel={() => setDecision(null)}
          />
        </>
      )}
    </section>
  )
}

