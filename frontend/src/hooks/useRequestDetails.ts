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

      return {
        details,
        waitingStatus,
        clock,
      }
    },
    [service, requestId],
  )

  return useAuthenticatedQuery(
    query,
    Boolean(requestId),
  )
}
