import { useEffect, useRef, useState } from 'react'
import { Navigate, Outlet } from 'react-router'

import { useAuth } from '../hooks/useAuth'
import { AppLoadingScreen } from '../components/common/AppLoadingScreen'
import { useAccountOnboarding } from '../hooks/useAccountOnboarding'

import { ROUTES } from './paths'

export function AccountVerificationGuard() {
  const {
    identity,
    status,
    isAuthenticated,
    sessionVersion,
    sessionSignal,
    refreshIdentity,
  } = useAuth()

  const onboarding = useAccountOnboarding()

  const attempted = useRef<string | null>(null)

  const [retry, setRetry] = useState(0)

  const [failedKey, setFailedKey] =
    useState<string | null>(null)

  const authoritative = onboarding.data?.identity

  const requiresReconciliation =
    status === 'authenticated' &&
    isAuthenticated &&
    !sessionSignal.aborted &&
    identity !== null &&
    identity.simulated === false &&
    onboarding.phase === 'ready' &&
    onboarding.verificationReady &&
    authoritative !== undefined &&
    (
      identity.userId !== authoritative.userId ||
      identity.deviceId !== authoritative.deviceId ||
      identity.circleId !== authoritative.circleId ||
      identity.memberId !== authoritative.memberId ||
      identity.membershipStatus !== authoritative.membershipStatus ||
      identity.deviceStatus !== authoritative.deviceStatus ||
      identity.circleTrustStatus !== authoritative.circleTrustStatus ||
      identity.verificationAccessGranted !==
        authoritative.verificationAccessGranted
    )

  const reconciliationKey = JSON.stringify([
    sessionVersion,
    retry,
    identity?.userId,
    identity?.deviceId,
    authoritative?.circleId,
    authoritative?.memberId,
    authoritative?.membershipStatus,
    authoritative?.deviceStatus,
    authoritative?.circleTrustStatus,
    authoritative?.verificationAccessGranted,
  ])

  useEffect(() => {
    if (
      !requiresReconciliation ||
      sessionSignal.aborted ||
      attempted.current === reconciliationKey
    ) {
      return
    }

    let cancelled = false

    queueMicrotask(() => {
      if (
        cancelled ||
        sessionSignal.aborted ||
        attempted.current === reconciliationKey
      ) {
        return
      }

      attempted.current = reconciliationKey

      void refreshIdentity().then(
        () => {
          if (!cancelled && !sessionSignal.aborted) {
            setFailedKey(reconciliationKey)
          }
        },
        () => {
          if (!cancelled && !sessionSignal.aborted) {
            setFailedKey(reconciliationKey)
          }
        },
      )
    })

    return () => {
      cancelled = true
    }
  }, [
    requiresReconciliation,
    reconciliationKey,
    sessionSignal,
    refreshIdentity,
  ])

  if (
    status === 'switching' ||
    status === 'signing-out'
  ) {
    return (
      <AppLoadingScreen message="Updating your session..." />
    )
  }

  if (
    !isAuthenticated ||
    identity === null ||
    sessionSignal.aborted
  ) {
    return <Navigate to={ROUTES.LOGIN} replace />
  }

  if (identity.simulated === true) {
    return <Outlet />
  }

  if (onboarding.phase === 'error') {
    return (
      <section aria-labelledby="verification-access-error">
        <h1 id="verification-access-error">
          Unable to verify account access
        </h1>

        <p role="alert">
          {onboarding.error}
        </p>

        <button
          type="button"
          onClick={onboarding.refresh}
        >
          Try again
        </button>
      </section>
    )
  }

  if (
    onboarding.phase !== 'ready' ||
    onboarding.data === null
  ) {
    return (
      <AppLoadingScreen message="Checking your account access..." />
    )
  }

  if (!onboarding.verificationReady) {
    return (
      <Navigate
        to={
          onboarding.destination ??
          ROUTES.ONBOARDING_STATUS
        }
        replace
      />
    )
  }

  if (requiresReconciliation) {
    if (failedKey === reconciliationKey) {
      return (
        <section aria-labelledby="session-reconciliation-error">
          <h1 id="session-reconciliation-error">
            Account status requires confirmation
          </h1>

          <p role="alert">
            Unable to confirm your current session.
            Check your account status before continuing.
          </p>

          <button
            type="button"
            onClick={() => {
              setFailedKey(null)
              setRetry(previous => previous + 1)
              onboarding.refresh()
            }}
          >
            Try again
          </button>
        </section>
      )
    }

    return (
      <AppLoadingScreen message="Updating your account access..." />
    )
  }

  return <Outlet />
}
