/**
 * DeepProof - Account Onboarding Service
 *
 * Uses the existing authenticated API client.
 *
 * Validates the confirmed onboarding state and
 * verification access fields.
 *
 * Nested account, circle and membership schemas
 * require the complete foundation handover.
 */

import type { ApiClient } from './apiClient'

// 1. Confirmed onboarding states

export const ONBOARDING_STATES = [
  'DEVICE_REGISTRATION_REQUIRED',
  'CIRCLE_REQUIRED',
  'MEMBERSHIP_PENDING',
  'MEMBERSHIP_REJECTED',
  'DEVICE_APPROVAL_REQUIRED',
  'DEVICE_APPROVAL_PENDING',
  'DEVICE_APPROVAL_REJECTED',
  'DEVICE_UNAVAILABLE',
  'VERIFICATION_READY',
] as const

export type OnboardingState =
  (typeof ONBOARDING_STATES)[number]

// 2. Confirmed response subset

export interface OnboardingAccessStatus {
  readonly state: OnboardingState
  readonly verificationAccessGranted: boolean
}

// 3. Response validation

export function decodeOnboardingAccess(
  value: unknown,
): OnboardingAccessStatus {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    throw new Error('Invalid onboarding response.')
  }

  const data = value as Record<string, unknown>

  const state = ONBOARDING_STATES.find(
    item => item === data.state,
  )

  if (
    state === undefined ||
    typeof data.verificationAccessGranted !== 'boolean'
  ) {
    throw new Error('Invalid onboarding access status.')
  }

  return {
    state,
    verificationAccessGranted:
      data.verificationAccessGranted,
  }
}

// 4. Authoritative access condition

export function canContinueToDashboard(
  status: OnboardingAccessStatus,
): boolean {
  return (
    status.state === 'VERIFICATION_READY' &&
    status.verificationAccessGranted === true
  )
}

// 5. Authenticated onboarding retrieval

export async function getOnboardingAccessStatus(
  client: ApiClient,
  signal: AbortSignal,
): Promise<OnboardingAccessStatus> {
  return client.request(
    '/api/account/onboarding-status',
    decodeOnboardingAccess,
    {
      method: 'GET',
      expectedStatus: 200,
      signal,
    },
  )
}