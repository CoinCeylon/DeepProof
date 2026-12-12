import {
  Navigate,
  Outlet,
} from 'react-router'

import { useAuth } from '../hooks/useAuth'
import { AppLoadingScreen } from '../components/common/AppLoadingScreen'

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
      <AppLoadingScreen message="Signing out..." />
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
