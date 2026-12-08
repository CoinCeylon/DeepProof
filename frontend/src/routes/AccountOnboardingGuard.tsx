import {
  Navigate,
  Outlet,
} from 'react-router'

import { useAuth } from '../hooks/useAuth'

import { ROUTES } from './paths'

export function AccountOnboardingGuard() {
  const {
    identity,
    status,
    isAuthenticated,
    sessionSignal,
  } = useAuth()

  if (status === 'signing-out') {
    return (
      <div role="status" aria-live="polite">
        Signing out...
      </div>
    )
  }

  if (status === 'switching') {
    return <Outlet />
  }

  if (
    !isAuthenticated ||
    identity === null ||
    sessionSignal.aborted
  ) {
    return (
      <Navigate
        to={ROUTES.LOGIN}
        replace
      />
    )
  }

  if (identity.simulated === true) {
    return (
      <Navigate
        to={ROUTES.DASHBOARD}
        replace
      />
    )
  }

  return <Outlet />
}
