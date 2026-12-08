import { Navigate, Outlet } from 'react-router'

import { useAuth } from '../hooks/useAuth'
import { useAccountOnboarding } from '../hooks/useAccountOnboarding'

import { ROUTES } from './paths'

export function AccountVerificationGuard() {
  const {
    identity,
    status,
    isAuthenticated,
    sessionSignal,
  } = useAuth()

  const onboarding = useAccountOnboarding()

  if (
    status === 'switching' ||
    status === 'signing-out'
  ) {
    return (
      <div role="status" aria-live="polite">
        Updating your session...
      </div>
    )
  }

  if (
    !isAuthenticated ||
    identity === null ||
    sessionSignal.aborted
  ) {
    return <Navigate to={ROUTES.LOGIN} replace />
  }

  // Demo identities remain governed by the
  // existing demonstration authentication flow.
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
      <div role="status" aria-live="polite">
        Checking your account access...
      </div>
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

  return <Outlet />
}
