export interface OnboardingCompletion {
  readonly completed: boolean
  readonly completedAt: string | null
  readonly eligible: boolean
}

export function decodeOnboardingCompletion(
  value: unknown,
): OnboardingCompletion {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    throw new Error('Invalid onboarding completion response.')
  }

  const data = value as Record<string, unknown>

  if (
    typeof data.completed !== 'boolean' ||
    typeof data.eligible !== 'boolean' ||
    (
      data.completedAt !== null &&
      (
        typeof data.completedAt !== 'string' ||
        !Number.isFinite(Date.parse(data.completedAt))
      )
    ) ||
    (
      data.completed &&
      (!data.eligible || data.completedAt === null)
    ) ||
    (
      !data.completed &&
      data.completedAt !== null
    )
  ) {
    throw new Error('Invalid onboarding completion state.')
  }

  return Object.freeze({
    completed: data.completed,
    completedAt: data.completedAt as string | null,
    eligible: data.eligible,
  })
}

export const ONBOARDING_COMPLETION_PATH =
  '/api/account/onboarding-completion'
