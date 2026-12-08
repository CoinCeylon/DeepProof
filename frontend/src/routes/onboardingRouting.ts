import type {
  AccountOnboardingStatus,
} from '../types/accountFoundation'

import { ROUTES } from './paths'

export function isVerificationReady(
  status: AccountOnboardingStatus,
): boolean {
  return (
    status.state === 'VERIFICATION_READY' &&
    status.verificationAccessGranted === true &&
    status.identity.verificationAccessGranted === true
  )
}

export function resolveOnboardingRoute(
  status: AccountOnboardingStatus,
): string {
  if (isVerificationReady(status)) {
    return ROUTES.DASHBOARD
  }

  switch (status.state) {
    case 'DEVICE_REGISTRATION_REQUIRED':
      return ROUTES.ONBOARDING_REGISTER_DEVICE

    case 'CIRCLE_REQUIRED':
      return ROUTES.ONBOARDING_CIRCLE

    case 'MEMBERSHIP_REJECTED':
      return status.canCreateCircle || status.canJoinCircle
        ? ROUTES.ONBOARDING_CIRCLE
        : ROUTES.ONBOARDING_STATUS

    case 'MEMBERSHIP_PENDING':
    case 'DEVICE_APPROVAL_REQUIRED':
    case 'DEVICE_APPROVAL_PENDING':
    case 'DEVICE_APPROVAL_REJECTED':
    case 'DEVICE_UNAVAILABLE':
    case 'VERIFICATION_READY':
    default:
      return ROUTES.ONBOARDING_STATUS
  }
}
