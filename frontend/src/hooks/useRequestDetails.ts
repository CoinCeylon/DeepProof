import { useCallback } from 'react'

import { useRequestService } from './useRequestService'
import { useAuthenticatedQuery } from './useAuthenticatedQuery'
import { createServerClockSnapshot } from '../utils/time'

export function useRequestDetails(
  requestId: string | undefined,
) {
  const service = useRequestService()

  const query = useCallback(
    async (signal: AbortSignal) => {
      if (!requestId) {
        throw new Error('Request ID is missing.')
      }

      // Capture before either backend request begins.
      // Response arrival time alone cannot establish freshness.
      const queryStartedAtMs = performance.now()

      const details = await service.getRequestDetails(
        requestId,
        signal,
      )

      const waitingStatus = await service.getWaitingStatus(
        requestId,
        signal,
      )

      const clock = createServerClockSnapshot(
        waitingStatus.serverTime,
      )

      signal.throwIfAborted()

      if (
        details.request.requestId !== requestId ||
        waitingStatus.requestId !== requestId
      ) {
        throw new Error('Request identity mismatch.')
      }

      if (
        details.request.policyVersion !==
        waitingStatus.policyVersion
      ) {
        throw new Error('Request policy version mismatch.')
      }

      const detailsCancellation = details.cancellation
      const statusCancellation = waitingStatus.cancellation

      const cancellationObserved =
        details.request.status === 'cancelled' ||
        waitingStatus.requestStatus === 'cancelled'

      if (cancellationObserved) {
        if (
          details.request.status !== 'cancelled' ||
          waitingStatus.requestStatus !== 'cancelled' ||
          details.challenge.state !== 'cancelled' ||
          waitingStatus.challengeState !== 'cancelled' ||
          !detailsCancellation ||
          !statusCancellation ||
          detailsCancellation.requestId !== requestId ||
          statusCancellation.requestId !== requestId ||
          detailsCancellation.cancelledBy !==
            details.request.requesterId ||
          statusCancellation.cancelledBy !==
            details.request.requesterId ||
          detailsCancellation.cancelledAt !==
            statusCancellation.cancelledAt ||
          detailsCancellation.cancellationPolicyDecisionId !==
            statusCancellation.cancellationPolicyDecisionId ||
          details.challenge.expiresAt !== waitingStatus.expiresAt
        ) {
          throw new Error(
            'Historical cancellation records are inconsistent. Refresh to retrieve the authoritative status.',
          )
        }
      } else if (detailsCancellation || statusCancellation) {
        throw new Error('Unexpected historical cancellation metadata.')
      }

      return {
        details,
        waitingStatus,
        clock,
        queryStartedAtMs,
      }
    },
    [service, requestId],
  )

  return useAuthenticatedQuery(
    query,
    Boolean(requestId),
  )
}
