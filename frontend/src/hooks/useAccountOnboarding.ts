import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from 'react'

import { useAuth } from './useAuth'

import {
  createAccountFoundationService,
} from '../services/accountFoundationApi'

import type {
  AccountOnboardingStatus,
} from '../types/accountFoundation'

import {
  isVerificationReady,
  resolveOnboardingRoute,
} from '../routes/onboardingRouting'

type OnboardingResult =
  | {
      phase: 'loading'
    }
  | {
      phase: 'ready'
      data: AccountOnboardingStatus
    }
  | {
      phase: 'error'
      message: string
    }

interface ScopedResult {
  sessionVersion: number
  revision: number
  result: OnboardingResult
}

export function useAccountOnboarding() {
  const {
    identity,
    status,
    isAuthenticated,
    sessionVersion,
    sessionSignal,
    apiClient,
  } = useAuth()

  const service = useMemo(
    () => createAccountFoundationService(apiClient),
    [apiClient],
  )

  const [revision, setRevision] = useState(0)

  const [snapshot, setSnapshot] =
    useState<ScopedResult | null>(null)

  const enabled =
    status === 'authenticated' &&
    isAuthenticated &&
    identity !== null &&
    identity.simulated === false &&
    !sessionSignal.aborted

  const userId = identity?.userId

  const deviceId = identity?.deviceId

  const refresh = useCallback(() => {
    setRevision(previous => previous + 1)
  }, [])

  useEffect(() => {
    if (!enabled || !userId) {
      return
    }

    const controller = new AbortController()

    const signal = AbortSignal.any([
      controller.signal,
      sessionSignal,
    ])

    async function load() {
      try {
        const data =
          await service.getOnboardingStatus(signal)

        signal.throwIfAborted()

        if (
          data.identity.simulated !== false ||
          data.identity.userId !== userId ||
          data.identity.deviceId !== deviceId
        ) {
          throw new Error(
            'Onboarding session identity mismatch.',
          )
        }

        setSnapshot({
          sessionVersion,
          revision,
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
          sessionVersion,
          revision,
          result: {
            phase: 'error',
            message:
              'Unable to verify your account status. Please try again.',
          },
        })
      }
    }

    void load()

    return () => controller.abort()
  }, [
    enabled,
    userId,
    deviceId,
    service,
    sessionVersion,
    sessionSignal,
    revision,
  ])

  const result: OnboardingResult =
    enabled &&
    snapshot !== null &&
    snapshot.sessionVersion === sessionVersion &&
    snapshot.revision === revision
      ? snapshot.result
      : { phase: 'loading' }

  const data =
    result.phase === 'ready'
      ? result.data
      : null

  return {
    enabled,
    phase: enabled ? result.phase : 'idle',
    data,
    error:
      result.phase === 'error'
        ? result.message
        : null,
    verificationReady:
      data !== null && isVerificationReady(data),
    destination:
      data !== null
        ? resolveOnboardingRoute(data)
        : null,
    service,
    refresh,
  }
}
