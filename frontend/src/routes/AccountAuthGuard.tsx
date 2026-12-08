import { Navigate, Outlet } from 'react-router'

import { useAuth } from '../hooks/useAuth'

import { AuthTransition } from './AuthGuards'

import { ROUTES } from './paths'

export function AccountAuthGuard() {
  const {
    status,
    identity,
    isAuthenticated,
    sessionSignal,
  } = useAuth()

  if (status === 'signing-out') {
    return <AuthTransition status={status} />
  }

  if (
    status === 'authenticated' &&
    isAuthenticated &&
    identity !== null &&
    !sessionSignal.aborted
  ) {
    return (
      <Navigate
        to={
          identity.simulated
            ? ROUTES.DASHBOARD
            : ROUTES.ONBOARDING_STATUS
        }
        replace
      />
    )
  }

  // Keep account authentication forms mounted while
  // the provider establishes the authenticated session.
  // The form manages its own pending operation state.

  return <Outlet />
}
