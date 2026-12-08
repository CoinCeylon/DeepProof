import { Navigate } from 'react-router'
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

  if (
    onboarding.phase === 'ready' &&
    (
      onboarding.destination === ROUTES.ONBOARDING_REGISTER_DEVICE ||
      onboarding.destination === ROUTES.ONBOARDING_CIRCLE
    )
  ) {
    return <Navigate to={onboarding.destination} replace />
  }

  const refreshing =
    onboarding.phase === 'loading'

  const presentation =
    onboarding.phase === 'ready' &&
    onboarding.data !== null
      ? buildOnboardingPresentation(onboarding.data)
      : undefined

  const feedback =
    onboarding.phase === 'error'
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
      onRefresh={
        onboarding.enabled
          ? onboarding.refresh
          : undefined
      }
    />
  )
}
