import { useCallback, useMemo } from 'react'

import { useAuth } from './useAuth'
import { useAuthenticatedQuery } from './useAuthenticatedQuery'
import {
  createCorroborationQueryService,
} from '../services/corroborationQueryApi'

export function useCompletedCorroborations() {
  const {
    apiClient,
    identity,
    isAuthenticated,
    sessionSignal,
  } = useAuth()

  const service = useMemo(
    () => createCorroborationQueryService(apiClient),
    [apiClient],
  )

  const account =
    identity?.simulated === false
      ? identity
      : null

  const userId = account?.userId
  const deviceId = account?.deviceId
  const memberId = account?.memberId
  const circleId = account?.circleId

  const enabled = Boolean(
    isAuthenticated &&
    !sessionSignal.aborted &&
    identity?.simulated === false &&
    identity.membershipStatus === 'ACTIVE' &&
    identity.deviceStatus === 'ACTIVE' &&
    identity.circleTrustStatus === 'TRUSTED' &&
    identity.verificationAccessGranted === true &&
    userId &&
    deviceId &&
    memberId &&
    circleId
  )

  const query = useCallback(
    async (signal: AbortSignal) => {
      if (
        !enabled ||
        !userId ||
        !deviceId ||
        !memberId ||
        !circleId
      ) {
        throw new Error('Authorised account required.')
      }

      signal.throwIfAborted()

      const result = await service.getCompleted(signal)

      signal.throwIfAborted()

      for (const record of result.completed) {
        if (
          record.requesterId === userId ||
          record.expectedSenderId === userId
        ) {
          throw new Error('Invalid historical participant.')
        }
      }

      return result
    },
    [
      service,
      enabled,
      userId,
      deviceId,
      memberId,
      circleId,
    ],
  )

  return useAuthenticatedQuery(query, enabled)
}