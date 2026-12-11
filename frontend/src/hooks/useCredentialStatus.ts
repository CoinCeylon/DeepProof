import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useState,
} from 'react'

import { useAuth } from './useAuth'

import {
  createCredentialStatusService,
} from '../services/credentialStatusApi'

import type {
  CredentialStatusResponse,
} from '../services/credentialStatusApi'

import type {
  AccountFoundationIdentity,
} from '../types/accountFoundation'

export type CredentialQueryState =
  | { phase: 'idle' }
  | { phase: 'loading' }
  | {
      phase: 'ready'
      data: CredentialStatusResponse
    }
  | { phase: 'error' }

interface CredentialSnapshot {
  readonly scope: string
  readonly revision: number
  readonly sessionSignal: AbortSignal
  readonly result: CredentialQueryState
}

export function useCredentialStatus(
  authoritativeIdentity?: AccountFoundationIdentity | null,
) {
  const {
    identity,
    status,
    isAuthenticated,
    sessionVersion,
    sessionSignal,
    apiClient,
  } = useAuth()

  const realIdentity =
    identity != null && identity.simulated === false
      ? identity
      : null

  const account: AccountFoundationIdentity | null =
    authoritativeIdentity === undefined
      ? realIdentity
      : authoritativeIdentity

  const userId = account?.userId
  const deviceId = account?.deviceId
  const circleId = account?.circleId
  const memberId = account?.memberId

  const enabled =
    status === 'authenticated' &&
    isAuthenticated &&
    identity != null &&
    identity.simulated === false &&
    account !== null &&
    account.simulated === false &&
    account.userId === identity.userId &&
    account.deviceId === identity.deviceId &&
    account.circleId === identity.circleId &&
    account.memberId === identity.memberId &&
    account.membershipStatus === 'ACTIVE' &&
    account.deviceStatus === 'ACTIVE' &&
    account.circleTrustStatus === 'TRUSTED' &&
    account.verificationAccessGranted === true &&
    Boolean(userId && deviceId && circleId && memberId) &&
    !sessionSignal.aborted

  const service = useMemo(
    () => createCredentialStatusService(apiClient),
    [apiClient],
  )

  const scope = JSON.stringify([
    sessionVersion,
    userId,
    deviceId,
    circleId,
    memberId,
  ])

  const [revision, setRevision] = useState(0)

  const [snapshot, setSnapshot] =
    useState<CredentialSnapshot | null>(null)

  // Discard previously observed credential information
  // whenever the authenticated query scope changes.
  // A restored trust state must obtain a fresh response.
  useLayoutEffect(() => {
    setSnapshot(null)
  }, [
    enabled,
    scope,
    sessionSignal,
    service,
  ])

  const refresh = useCallback(() => {
    setRevision(previous => previous + 1)
  }, [])

  useEffect(() => {
    if (!enabled || !circleId || !memberId) {
      return
    }

    const controller = new AbortController()

    const signal = AbortSignal.any([
      controller.signal,
      sessionSignal,
    ])

    async function load(
      expectedCircleId: string,
      expectedMemberId: string,
    ) {
      try {
        const data = await service.getStatus(
          expectedCircleId,
          expectedMemberId,
          signal,
        )

        signal.throwIfAborted()

        setSnapshot({
          scope,
          revision,
          sessionSignal,
          result: {
            phase: 'ready',
            data,
          },
        })
      } catch {
        if (signal.aborted) {
          return
        }

        setSnapshot({
          scope,
          revision,
          sessionSignal,
          result: { phase: 'error' },
        })
      }
    }

    void load(circleId, memberId)

    return () => controller.abort()
  }, [
    enabled,
    circleId,
    memberId,
    scope,
    revision,
    service,
    sessionSignal,
  ])

  const result: CredentialQueryState =
    !enabled
      ? { phase: 'idle' }
      : snapshot !== null &&
          snapshot.scope === scope &&
          snapshot.revision === revision &&
          snapshot.sessionSignal === sessionSignal
        ? snapshot.result
        : { phase: 'loading' }

  return {
    enabled,
    phase: result.phase,
    data:
      result.phase === 'ready'
        ? result.data
        : null,
    refresh,
  }
}
