import { useEffect, useState } from 'react'
import { useParams } from 'react-router'

import { useAuth } from '../hooks/useAuth'
import { useRequestDirectory } from '../hooks/useRequestDirectory'
import { formatRequestLabel } from '../utils/requestPresentation'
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
  const directory = useRequestDirectory()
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
        <DecisionFeedback
          result={recorded}
          signingDeviceName={
            directory.resolveCurrentDeviceName(recorded.deviceId)
          }
        />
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

  const circleId = details.circleId

  const directoryScopeMatches =
    identity?.simulated === false &&
    identity.circleId === circleId

  const refreshReview = () => {
    directory.refresh()
    workflow.reload()
  }

  const presentation: SenderReviewPresentation = {
    requestId: review.requestId,
    challengeId: review.challengeId,

    requesterName: directoryScopeMatches
      ? directory.resolveMemberName(
          circleId,
          details.requesterId,
        )
      : 'Requester name unavailable',
    expectedSenderName: directoryScopeMatches
      ? directory.resolveMemberName(
          circleId,
          details.expectedSenderId,
        )
      : 'Sender name unavailable',

    requestType: formatRequestLabel(details.requestType),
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
      identity?.deviceId
        ? directoryScopeMatches
          ? directory.resolveCurrentDeviceName(identity.deviceId)
          : 'Device name unavailable'
        : 'No registered device',

    deviceRequirement:
      'The backend validates device eligibility.',

    timeRemaining: formatRemaining(review.expiresAt, now),

    expiresAt: `${new Intl.DateTimeFormat('en-GB', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: true,
    }).format(new Date(review.expiresAt))} (countdown estimated; server deadline applies)`,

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
      onCheckStatus={refreshReview}
      onRetry={refreshReview}
    />
  )
}