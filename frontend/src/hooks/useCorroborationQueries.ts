import { useCallback, useMemo } from 'react'

import { useAuth } from './useAuth'
import { useAuthenticatedQuery } from './useAuthenticatedQuery'

import {
  createCorroborationQueryService,
  type CorroborationOpportunity,
} from '../services/corroborationQueryApi'

function assertParticipant(
  record: CorroborationOpportunity,
  userId: string,
): void {
  if (
    record.requesterId === userId ||
    record.expectedSenderId === userId
  ) {
    throw new Error('Invalid corroboration participant.')
  }
}

export function useCorroborationOpportunities() {
  const { apiClient, identity } = useAuth()

  const service = useMemo(
    () => createCorroborationQueryService(apiClient),
    [apiClient],
  )

  const userId = identity?.userId
  const deviceId = identity?.deviceId

  const query = useCallback(
    async (signal: AbortSignal) => {
      if (!userId || !deviceId) {
        throw new Error('Account device required.')
      }

      const result = await service.getOpportunities(signal)

      for (const record of result.opportunities) {
        assertParticipant(record, userId)
      }

      return result
    },
    [service, userId, deviceId],
  )

  return useAuthenticatedQuery(
    query,
    Boolean(
      identity?.simulated === false &&
      userId &&
      deviceId
    ),
  )
}

export function useCorroborationReview(
  requestId: string | undefined,
) {
  const { apiClient, identity } = useAuth()

  const service = useMemo(
    () => createCorroborationQueryService(apiClient),
    [apiClient],
  )

  const userId = identity?.userId
  const deviceId = identity?.deviceId

  const query = useCallback(
    async (signal: AbortSignal) => {
      if (!requestId || !userId || !deviceId) {
        throw new Error('Account device and request required.')
      }

      const result = await service.getReview(
        requestId,
        signal,
      )

      assertParticipant(result, userId)

      return result
    },
    [service, requestId, userId, deviceId],
  )

  return useAuthenticatedQuery(
    query,
    Boolean(
      identity?.simulated === false &&
      requestId &&
      userId &&
      deviceId
    ),
  )
}
