import { useCallback } from 'react'
import { useAuth } from './useAuth'
import { useRequestService } from './useRequestService'
import { useAuthenticatedQuery } from './useAuthenticatedQuery'

export function useRequestEvidence(
  requestId: string,
  enabled: boolean,
  revision: string,
) {
  const service = useRequestService()
  const {
    identity,
    isAuthenticated,
    sessionVersion,
    sessionSignal,
  } = useAuth()

  const scope = JSON.stringify([
    sessionVersion,
    identity?.userId,
    identity?.deviceId,
  ])

  const active =
    enabled &&
    isAuthenticated &&
    identity?.simulated === false &&
    !sessionSignal.aborted &&
    Boolean(requestId)

  const query = useCallback(
    async (signal: AbortSignal) => {
      const evidence = await service.getRequestEvidence(
        requestId,
        AbortSignal.any([signal, sessionSignal]),
      )

      signal.throwIfAborted()
      sessionSignal.throwIfAborted()

      return {
        scope,
        sessionSignal,
        requestId,
        revision,
        evidence,
      }
    },
    [service, requestId, revision, scope, sessionSignal],
  )

  const result = useAuthenticatedQuery(
    query,
    active,
  )

  const data =
    result.state.status === 'success'
      ? result.state.data
      : undefined

  return {
    ...result,
    evidence:
      active &&
      !sessionSignal.aborted &&
      data?.scope === scope &&
      data.sessionSignal === sessionSignal &&
      data.requestId === requestId &&
      data.revision === revision
        ? data.evidence
        : undefined,
  }
}
