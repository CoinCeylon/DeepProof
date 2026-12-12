import { useEffect, useRef, useState } from 'react'
import { useAuth } from '../hooks/useAuth'

import {
  decodeOnboardingCompletion,
  ONBOARDING_COMPLETION_PATH,
} from '../services/onboardingCompletionApi'
import { useCredentialStatus } from '../hooks/useCredentialStatus'
import { useAuthenticatedMutation } from '../hooks/useAuthenticatedMutation'
import { createAccountDeviceService } from '../services/accountDeviceApi'
import { Navigate } from 'react-router'
import { AppLoadingScreen } from '../components/common/AppLoadingScreen'
import { ROUTES } from './paths'

import {
  useAccountOnboarding,
} from '../hooks/useAccountOnboarding'

import {
  OnboardingStatusPage,
} from '../pages/OnboardingStatusPage'

import {
  buildOnboardingPresentation,
} from '../utils/onboardingPresentation'

export function AccountOnboardingStatusRoute() {
  const onboarding = useAccountOnboarding()
  const {
    apiClient,
    sessionVersion,
    sessionSignal,
    signOut,
    refreshIdentity,
  } = useAuth()

  const attemptedApproval = useRef<string | null>(null)
  const refreshInFlight = useRef(false)
  const [identityRefreshing, setIdentityRefreshing] = useState(false)
  const [refreshFailed, setRefreshFailed] = useState(false)

  const completeOnboarding = async () => {
    sessionSignal.throwIfAborted()

    if (!onboarding.verificationReady) {
      throw new Error('Onboarding is not ready.')
    }

    const result = await apiClient.request(
      ONBOARDING_COMPLETION_PATH,
      decodeOnboardingCompletion,
      {
        method: 'POST',
        expectedStatus: 200,
        signal: sessionSignal,
      },
    )

    sessionSignal.throwIfAborted()

    if (!result.completed || !result.eligible) {
      throw new Error('Onboarding completion was not accepted.')
    }
  }

  const approval = useAuthenticatedMutation(
    (
      input: { circleId: string; deviceId: string },
      signal: AbortSignal,
    ) =>
      createAccountDeviceService(apiClient).requestInitialDeviceApproval(
        input.circleId,
        input.deviceId,
        signal,
      ),
  )

  const data = onboarding.data

  const credential = useCredentialStatus(
    onboarding.verificationReady
      ? data?.identity ?? null
      : null,
  )

  const credentialStatus =
    credential.phase === 'ready' && credential.data !== null
      ? credential.data.status
      : credential.phase === 'loading'
        ? 'LOADING'
        : 'UNAVAILABLE'

  async function refreshAllStatus() {
    if (
      refreshInFlight.current ||
      sessionSignal.aborted ||
      onboarding.phase === 'loading' ||
      credential.phase === 'loading' ||
      approval.state.status === 'pending'
    ) {
      return
    }

    refreshInFlight.current = true
    setIdentityRefreshing(true)
    setRefreshFailed(false)

    try {
      // Refresh the authenticated account before retrieving
      // membership, device trust and credential readiness.
      await refreshIdentity()

      // A changed identity rotates the authenticated session
      // scope. The existing hooks then reload automatically.
      if (sessionSignal.aborted) {
        return
      }

      // When the session scope is unchanged, explicitly
      // invalidate both queries. Credential retrieval remains
      // gated by the newly loaded authoritative onboarding data.
      onboarding.refresh()
      credential.refresh()
    } catch {
      if (!sessionSignal.aborted) {
        setRefreshFailed(true)

        // Preserve the existing ability to retrieve account
        // and device status after a temporary identity error.
        onboarding.refresh()
        credential.refresh()
      }
    } finally {
      refreshInFlight.current = false
      setIdentityRefreshing(false)
    }
  }

  // Automatic onboarding uses the first-request-only endpoint.
  const canRequestApproval =
    onboarding.phase === 'ready' &&
    data !== null &&
    data.state === 'DEVICE_APPROVAL_REQUIRED' &&
    data.canRequestDeviceApproval === true &&
    !sessionSignal.aborted &&
    data.identity.simulated === false &&
    data.membership?.status === 'ACTIVE' &&
    Boolean(data.identity.circleId) &&
    Boolean(data.identity.deviceId)

  const circleId = data?.identity.circleId
  const deviceId = data?.identity.deviceId
  const userId = data?.identity.userId
  const executeApproval = approval.execute
  const refreshStatus = onboarding.refresh

  useEffect(() => {
    if (
      !canRequestApproval ||
      !circleId ||
      !deviceId ||
      !userId ||
      approval.state.status !== 'idle' ||
      sessionSignal.aborted
    ) {
      return
    }

    const key = JSON.stringify([
      sessionVersion,
      userId,
      circleId,
      deviceId,
    ])

    if (attemptedApproval.current === key) {
      return
    }

    // Defer until the current effect setup is stable.
    // This also avoids duplicate StrictMode effect submissions.
    let cancelled = false

    queueMicrotask(() => {
      if (
        cancelled ||
        sessionSignal.aborted ||
        attemptedApproval.current === key
      ) {
        return
      }

      attemptedApproval.current = key

      void executeApproval({ circleId, deviceId }).then(
        (result) => {
          if (
            result.status === 'success' &&
            !sessionSignal.aborted
          ) {
            refreshStatus()
          }
        },
      )
    })

    return () => {
      cancelled = true
    }
  }, [
    canRequestApproval,
    circleId,
    deviceId,
    userId,
    sessionVersion,
    sessionSignal,
    approval.state.status,
    executeApproval,
    refreshStatus,
  ])

  if (
    onboarding.phase === 'ready' &&
    (
      onboarding.destination === ROUTES.ONBOARDING_REGISTER_DEVICE ||
      onboarding.destination === ROUTES.ONBOARDING_CIRCLE
    )
  ) {
    return <Navigate to={onboarding.destination} replace />
  }

  // Keep the user on Frame 07 when approval becomes ready.
  // Dashboard navigation requires an explicit Continue action.
  if (onboarding.phase === 'loading') {
    return (
      <AppLoadingScreen
        message="Checking your account status..."
      />
    )
  }

  const refreshing =
    identityRefreshing ||
    approval.state.status === 'pending' ||
    credential.phase === 'loading'

  const presentation =
    onboarding.phase === 'ready' &&
    onboarding.data !== null
      ? buildOnboardingPresentation(
          onboarding.data,
          credentialStatus,
        )
      : undefined

  const feedback =
    refreshFailed
      ? 'Unable to refresh the authenticated account. Refresh Status to try again.'
      : !onboarding.verificationReady &&
    approval.state.status === 'error'
      ? approval.state.outcomeUncertain
        ? 'The approval request outcome could not be confirmed. Refresh Status before taking further action.'
        : 'Unable to request device approval. Refresh Status to check the current device state.'
      : !onboarding.verificationReady &&
        approval.state.status === 'success'
        ? 'Device approval requested. Please wait for your trusted circle administrator to approve this device.'
        : onboarding.phase === 'error'
      ? onboarding.error ??
        'Unable to verify your account status.'
      : onboarding.phase === 'idle'
        ? 'Account status is currently unavailable.'
        : undefined

  return (
    <OnboardingStatusPage
      presentation={presentation}
      refreshing={refreshing}
      provisioning={false}
      feedback={feedback}
      onSignOut={signOut}
      onComplete={completeOnboarding}
      onRefresh={
        onboarding.enabled
          ? refreshAllStatus
          : undefined
      }
    />
  )
}
