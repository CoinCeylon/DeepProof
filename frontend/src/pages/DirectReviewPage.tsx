import { useEffect, useState } from 'react'
import { useParams } from 'react-router'

import { useAuth } from '../hooks/useAuth'
import { useDirectDecision } from '../hooks/useDirectDecision'
import { DecisionFeedback } from '../components/decisions/DecisionFeedback'
import { LoadingState } from '../components/ui/LoadingState'
import { getDecisionFailure } from '../utils/decisionFeedback'
import { formatAmountMinor } from '../utils/amount'

import {
  SenderReviewPage,
  type SenderReviewPresentation,
} from './SenderReviewPage'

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

function formatLabel(value: string): string {
  return value
    .toLowerCase()
    .replace(/_/g, ' ')
    .replace(/^./, letter => letter.toUpperCase())
}

function formatRemaining(expiresAt: string, now: number): string {
  const seconds = Math.max(
    0,
    Math.ceil((Date.parse(expiresAt) - now) / 1000),
  )

  const minutes = Math.floor(seconds / 60)

  return `${String(minutes).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`
}

function DirectReviewContent({
  challengeId,
}: {
  challengeId: string
}) {
  const { identity } = useAuth()
  const workflow = useDirectDecision(challengeId)

  const [now, setNow] = useState(Date.now)

  useEffect(() => {
    const timer = window.setInterval(
      () => setNow(Date.now()),
      1000,
    )

    return () => window.clearInterval(timer)
  }, [])

  const recorded =
    workflow.result ?? workflow.status?.decision

  if (recorded) {
    return (
      <section className="sender-review-page">
        <DecisionFeedback result={recorded} />
      </section>
    )
  }

  if (workflow.loading) {
    return (
      <LoadingState message="Loading locked request..." />
    )
  }

  if (
    workflow.blocked ||
    !workflow.review ||
    (!workflow.canRespond && !workflow.submitting)
  ) {
    return (
      <section className="sender-review-page">
        <DecisionFeedback
          failure={getDecisionFailure(
            workflow.errorCode,
            workflow.status?.state === 'CLOSED'
              ? 'closed'
              : workflow.status?.state === 'CANCELLED'
                ? 'cancelled'
                : workflow.status?.state === 'EXPIRED'
                  ? 'expired'
                  : workflow.review?.requestStatus,
            workflow.review?.challengeState,
            workflow.blocked &&
              workflow.status?.state !== 'CLOSED',
          )}
          onRefresh={
            workflow.status?.state === 'PENDING' ||
            !workflow.status
              ? workflow.reload
              : undefined
          }
        />
      </section>
    )
  }

  const review = workflow.review
  const details = review.requestDetails

  const presentation: SenderReviewPresentation = {
    requestId: review.requestId,
    challengeId: review.challengeId,

    requesterName: `Requester: ${details.requesterId}`,
    expectedSenderName: `Expected sender: ${details.expectedSenderId}`,

    requestType: formatLabel(details.requestType),
    channel: formatLabel(details.channel),

    amount:
      details.amountMinor !== null &&
      details.currency !== null
        ? formatAmountMinor(
            details.amountMinor,
            details.currency,
          )
        : 'Not applicable',

    destination:
      [
        details.recipientName,
        details.destinationAccount,
      ].filter(Boolean).join(' / ') || 'Not applicable',

    description: details.description,

    deviceName:
      identity?.deviceId ? `Device ID: ${identity.deviceId}` : 'No registered device',

    deviceRequirement:
      'The backend validates device eligibility.',

    timeRemaining: formatRemaining(review.expiresAt, now),

    expiresAt: `${new Date(review.expiresAt).toLocaleString()} (countdown estimated; server deadline applies)`,

    canRespond: workflow.canRespond,

    state: workflow.submitting
      ? 'processing'
      : 'ready',
  }

  return (
    <SenderReviewPage
      presentation={presentation}
      preview={false}
      onSubmitDecision={workflow.submit}
      onCheckStatus={workflow.reload}
      onRetry={workflow.reload}
    />
  )
}