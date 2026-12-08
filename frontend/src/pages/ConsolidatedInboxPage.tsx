import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'

import { InboxPage } from './InboxPage'
import type { InboxRecord } from './InboxPage'

import {
  CorroborationInbox,
} from '../components/corroboration/CorroborationScreens'

import { useChallengeService } from '../hooks/useChallengeService'
import { useAuthenticatedQuery } from '../hooks/useAuthenticatedQuery'
import { formatAmountMinor } from '../utils/amount'
import { ROUTES } from '../routes/paths'

export function ConsolidatedInboxPage() {
  const navigate = useNavigate()
  const service = useChallengeService()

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
            title: item.requestType.replace(/_/g, ' '),
            summary:
              item.amountMinor !== null &&
              item.currency !== null
                ? formatAmountMinor(
                    item.amountMinor,
                    item.currency,
                  )
                : item.requestId,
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
      preview={false}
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
        <CorroborationInbox
          embedded
          requests={[]}
          now={now}
          unavailableReason="Corroboration opportunities cannot currently be retrieved through the backend API."
          onDirectRequests={onBack}
          onReview={requestId =>
            navigate(
              ROUTES.CORROBORATION_REVIEW.replace(
                ':requestId',
                encodeURIComponent(requestId),
              ),
            )
          }
        />
      )}
    />
  )
}