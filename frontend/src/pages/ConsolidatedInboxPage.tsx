import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'

import { InboxPage } from './InboxPage'
import type { InboxRecord } from './InboxPage'

import {
  CorroborationInbox,
  type CorroborationRequest,
} from '../components/corroboration/CorroborationScreens'

import { Button } from '../components/ui/Button'
import { useCorroborationOpportunities } from '../hooks/useCorroborationQueries'
import type { CorroborationReviewRecord } from '../services/corroborationQueryApi'

import { useAuth } from '../hooks/useAuth'
import { useRequestDirectory } from '../hooks/useRequestDirectory'
import { RefreshCw } from 'lucide-react'
import { useCompletedCorroborations } from '../hooks/useCompletedCorroborations'
import type { CompletedCorroboration } from '../services/corroborationQueryApi'
import { useChallengeHistory } from '../hooks/useChallengeHistory'
import {
  formatRequestReference,
  formatRequestLabel,
} from '../utils/requestPresentation'
import type {
  ChallengeHistoryItem,
} from '../services/challengeHistoryApi'

import { useChallengeService } from '../hooks/useChallengeService'
import { useAuthenticatedQuery } from '../hooks/useAuthenticatedQuery'
import { formatAmountMinor } from '../utils/amount'
import { ROUTES } from '../routes/paths'

function formatHistoryTimestamp(value: string): string {
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: true,
  }).format(new Date(value))
}

function formatHistoryCode(value: string): string {
  return value.toLowerCase().split('_').map(
    part => part.charAt(0).toUpperCase() + part.slice(1),
  ).join(' ')
}

export function toHistoryInboxRecord(
  item: ChallengeHistoryItem,
): InboxRecord {
  const reference = formatRequestReference(item.requestId)

  const status: InboxRecord['status'] =
    item.requestStatus === 'cancelled'
      ? 'Cancelled'
      : item.requestStatus === 'expired'
        ? 'Expired'
        : 'Completed'

  const response: NonNullable<InboxRecord['response']> =
    item.senderResponse === 'CONFIRMED'
      ? 'Confirmed'
      : item.senderResponse === 'REJECTED'
        ? 'Rejected'
        : 'No response recorded'

  return {
    id: item.challengeId,
    requestReference: reference,
    requester: item.requesterName,
    title: formatRequestLabel(item.requestType),
    summary:
      item.amountMinor !== null && item.currency !== null
        ? `${formatAmountMinor(item.amountMinor, item.currency)} · ${reference}`
        : reference,
    category: 'direct',
    status,
    response,
    policyVersion: item.policyVersion,
    ...(item.reasonCode !== null
      ? { reasonCode: formatHistoryCode(item.reasonCode) }
      : {}),
    ...(item.outcome !== null
      ? { outcome: formatHistoryCode(item.outcome) }
      : {}),
    ...(item.finalisedAt !== null
      ? { completedAt: formatHistoryTimestamp(item.finalisedAt) }
      : {}),
    ...(item.cancelledAt !== null
      ? { cancelledAt: formatHistoryTimestamp(item.cancelledAt) }
      : {}),
  }
}

export function toCorroborationInboxRequest(
  item: CorroborationReviewRecord,
  resolveName: (userId: string) => string = () => 'Name unavailable',
): CorroborationRequest {
  return {
    requestId: item.requestId,
    reference: formatRequestReference(item.requestId),
    requester: resolveName(item.requesterId),
    expectedSender: resolveName(item.expectedSenderId),
    requestType: formatRequestLabel(item.requestType),
    channel: item.reviewDetails?.channel
      ? formatHistoryCode(item.reviewDetails.channel)
      : 'Unavailable',
    amount:
      item.amountMinor !== null && item.currency !== null
        ? formatAmountMinor(item.amountMinor, item.currency)
        : 'Not applicable',
    recipient: item.reviewDetails
      ? item.reviewDetails.recipientName?.trim() || 'Not provided'
      : 'Unavailable',
    account: 'Restricted in corroborator view',
    description: item.reviewDetails
      ? item.reviewDetails.description.trim() || 'Not provided'
      : 'Unavailable',
    policyVersion: String(item.policyVersion),
    expiresAt: item.expiresAt,
    eligible: item.eligible,
    status: 'pending',
  }
}

export function toCompletedCorroborationInboxRecord(
  item: CompletedCorroboration,
  resolveName: (userId: string) => string = () => 'Name unavailable',
): InboxRecord {
  const reference = formatRequestReference(item.requestId)

  return {
    id: item.requestId,
    requestReference: reference,
    requester: resolveName(item.requesterId),
    title: formatRequestLabel(item.requestType),
    summary:
      item.amountMinor !== null && item.currency !== null
        ? `${formatAmountMinor(item.amountMinor, item.currency)} · ${reference}`
        : reference,
    category: 'corroboration',
    status:
      item.requestStatus === 'cancelled'
        ? 'Cancelled'
        : item.requestStatus === 'expired'
          ? 'Expired'
          : 'Completed',
    response:
      item.response === 'SUPPORTS_REQUEST'
        ? 'Supports Request'
        : 'Raises Concern',
    completedAt: formatHistoryTimestamp(item.acceptedAt),
    policyVersion: item.policyVersion,
    policyDecisionId: item.policyDecisionId,
    proofStatus: item.proofStatus,
  }
}

export function ConsolidatedInboxPage() {
  const navigate = useNavigate()
  const service = useChallengeService()
  const { identity, sessionVersion, sessionSignal } = useAuth()
  const directory = useRequestDirectory()

  function resolveName(userId: string): string {
    if (
      identity?.simulated !== false ||
      !identity.circleId ||
      sessionSignal.aborted
    ) {
      return 'Name unavailable'
    }

    return directory.resolveMemberName(
      identity.circleId,
      userId,
    )
  }
  const history = useChallengeHistory()
  const corroboration = useCorroborationOpportunities()
  const completedCorroboration = useCompletedCorroborations()

  const completedCorroborationRecords =
    completedCorroboration.state.status === 'success'
      ? completedCorroboration.state.data.completed.map(
          item => toCompletedCorroborationInboxRecord(item, resolveName),
        )
      : undefined

  const corroborationRequests =
    corroboration.state.status === 'success'
      ? corroboration.state.data.opportunities.map(
          item => toCorroborationInboxRequest(item, resolveName),
        )
      : []

  const corroborationUnavailableReason =
    corroboration.state.status === 'loading'
      ? 'Loading authorised corroboration opportunities...'
      : corroboration.state.status === 'error'
        ? 'Corroboration opportunities could not be retrieved.'
        : corroboration.state.status === 'idle'
          ? 'An authenticated account device is required.'
          : undefined

  const historyEnabled = identity?.simulated === false

  const historyRecords =
    history.state.status === 'success'
      ? history.state.data.challenges.map(toHistoryInboxRecord)
      : undefined

  const { state, refresh } = useAuthenticatedQuery(
    service.getInbox,
  )

  const [now, setNow] = useState(Date.now)

  useEffect(() => {
    const timer = window.setInterval(
      () => setNow(Date.now()),
      1000,
    )

    return () => window.clearInterval(timer)
  }, [])

  const records: InboxRecord[] | undefined =
    state.status === 'success'
      ? state.data.challenges.map(item => {
          const seconds = Math.max(
            0,
            Math.ceil(
              (Date.parse(item.expiresAt) - now) / 1000,
            ),
          )

          const minutes = Math.floor(seconds / 60)

          return {
            id: item.challengeId,
            requester: item.requesterName,
            title: formatRequestLabel(item.requestType),
            requestReference: formatRequestReference(item.requestId),
            summary:
              item.amountMinor !== null &&
              item.currency !== null
                ? `${formatAmountMinor(item.amountMinor, item.currency)} · ${formatRequestReference(item.requestId)}`
                : formatRequestReference(item.requestId),
            category: 'direct',
            status: 'Pending',
            timeRemaining:
              seconds === 0
                ? 'Check request status'
                : `${minutes}m ${seconds % 60}s`,
          }
        })
      : undefined

  return (
    <InboxPage
      key={sessionVersion}
      preview={false}
      historyEnabled={historyEnabled}
      corroborationHistoryEnabled={
        completedCorroboration.state.status !== 'idle'
      }
      corroborationHistoryRecords={completedCorroborationRecords}
      corroborationHistoryLoading={
        completedCorroboration.state.status === 'loading'
      }
      corroborationHistoryError={
        completedCorroboration.state.status === 'error'
          ? 'Completed corroboration activity could not be retrieved.'
          : undefined
      }
      onRefreshCorroborationHistory={() => {
        if (sessionSignal.aborted) return
        directory.refresh()
        completedCorroboration.refresh()
      }}
      historyRecords={historyRecords}
      historyLoading={history.state.status === 'loading'}
      historyError={
        history.state.status === 'error'
          ? 'Completed activity could not be retrieved.'
          : undefined
      }
      onRefreshHistory={history.refresh}
      records={records}
      loading={state.status === 'loading'}
      error={
        state.status === 'error'
          ? 'Direct requests could not be retrieved.'
          : undefined
      }
      onRefresh={refresh}
      onReviewDirect={record =>
        navigate(
          ROUTES.DIRECT_REVIEW.replace(
            ':challengeId',
            encodeURIComponent(record.id),
          ),
        )
      }
      renderCorroboration={onBack => (
        <>
          {corroboration.state.status === 'loading' && (
            <p role="status">
              Loading authorised corroboration opportunities...
            </p>
          )}

          {corroboration.state.status === 'error' && (
            <p role="alert">
              Corroboration opportunities could not be retrieved.
            </p>
          )}

          <div className="dp-corroboration-refresh">
            <Button
              variant="secondary"
              leadingIcon={<RefreshCw size={16} />}
              loading={corroboration.state.status === 'loading'}
              loadingText="Refreshing requests..."
              disabled={
                sessionSignal.aborted ||
                corroboration.state.status === 'idle'
              }
              onClick={() => {
                if (sessionSignal.aborted) return
                directory.refresh()
                corroboration.refresh()
              }}
            >
              Refresh Corroboration Requests
            </Button>
          </div>

          <CorroborationInbox
            embedded
            requests={corroborationRequests}
            now={now}
            {...(corroborationUnavailableReason !== undefined
              ? {
                  unavailableReason:
                    corroborationUnavailableReason,
                }
              : {})}
            onDirectRequests={onBack}
            onReview={requestId => {
              if (
                corroboration.state.status !== 'success' ||
                !corroborationRequests.some(
                  item =>
                    item.requestId === requestId &&
                    item.eligible === true &&
                    Date.parse(item.expiresAt) > Date.now(),
                )
              ) {
                return
              }

              navigate(
                ROUTES.CORROBORATION_REVIEW.replace(
                  ':requestId',
                  encodeURIComponent(requestId),
                ),
              )
            }}
          />
        </>
      )}
    />
  )
}