import { useCallback, useMemo } from 'react'

import { useAuth } from './useAuth'
import { useAuthenticatedQuery } from './useAuthenticatedQuery'
import {
  createChallengeHistoryService,
} from '../services/challengeHistoryApi'

export function useChallengeHistory() {
  const { apiClient, identity } = useAuth()

  const service = useMemo(
    () => createChallengeHistoryService(apiClient),
    [apiClient],
  )

  const userId = identity?.userId
  const deviceId = identity?.deviceId

  const query = useCallback(
    (signal: AbortSignal) => {
      if (!userId || !deviceId) {
        throw new Error('Account device required.')
      }

      return service.getHistory(signal)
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
