import { Navigate, Outlet } from 'react-router'
import { useCallback } from 'react'

import { useAuth } from '../hooks/useAuth'
import { useAuthenticatedQuery } from '../hooks/useAuthenticatedQuery'
import { AppLoadingScreen } from '../components/common/AppLoadingScreen'
import { AuthTransition } from './AuthGuards'
import { ROUTES } from './paths'

import {
  decodeOnboardingCompletion,
  ONBOARDING_COMPLETION_PATH,
} from '../services/onboardingCompletionApi'

export function AccountAuthGuard() {
  const {
    status,
    identity,
    isAuthenticated,
    sessionSignal,
    apiClient,
  } = useAuth()

  const authenticated =
    status === 'authenticated' &&
    isAuthenticated &&
    identity != null &&
    !sessionSignal.aborted

  const eligible =
    authenticated &&
    identity?.simulated === false &&
    identity.verificationAccessGranted === true &&
    identity.membershipStatus === 'ACTIVE' &&
    identity.deviceStatus === 'ACTIVE' &&
    identity.circleTrustStatus === 'TRUSTED' &&
    Boolean(identity.deviceId) &&
    Boolean(identity.circleId) &&
    Boolean(identity.memberId)

  const userId = identity?.userId
  const deviceId = identity?.deviceId
  const circleId = identity?.simulated === false ? identity.circleId : null
  const memberId = identity?.simulated === false ? identity.memberId : null

  const query = useCallback(
    (signal: AbortSignal) =>
      apiClient.request(
        ONBOARDING_COMPLETION_PATH,
        decodeOnboardingCompletion,
        {
          method: 'GET',
          expectedStatus: 200,
          signal,
        },
      ),
    [apiClient, userId, deviceId, circleId, memberId],
  )

  const completion = useAuthenticatedQuery(
    query,
    eligible,
  )

  if (status === 'signing-out') {
    return <AuthTransition status={status} />
  }

  if (authenticated) {
    if (identity?.simulated === true) {
      return <Navigate to={ROUTES.DASHBOARD} replace />
    }

    if (eligible && completion.state.status === 'loading') {
      return <AppLoadingScreen message="Checking onboarding status..." />
    }

    const completed =
      eligible &&
      completion.state.status === 'success' &&
      completion.state.data.eligible === true &&
      completion.state.data.completed === true

    return (
      <Navigate
        to={
          completed
            ? ROUTES.DASHBOARD
            : ROUTES.ONBOARDING_STATUS
        }
        replace
      />
    )
  }

  return <Outlet />
}
