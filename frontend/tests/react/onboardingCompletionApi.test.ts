import { describe, expect, it } from 'vitest'

import {
  decodeOnboardingCompletion,
  ONBOARDING_COMPLETION_PATH,
} from '../../src/services/onboardingCompletionApi'

const timestamp = '2026-12-10T08:00:00Z'

describe('Persistent onboarding completion contract', () => {
  it('uses the authoritative account endpoint', () => {
    expect(ONBOARDING_COMPLETION_PATH).toBe(
      '/api/account/onboarding-completion',
    )
  })

  it('accepts an eligible first-time account', () => {
    expect(
      decodeOnboardingCompletion({
        completed: false,
        completedAt: null,
        eligible: true,
      }),
    ).toEqual({
      completed: false,
      completedAt: null,
      eligible: true,
    })
  })

  it('accepts a completed returning account', () => {
    expect(
      decodeOnboardingCompletion({
        completed: true,
        completedAt: timestamp,
        eligible: true,
      }),
    ).toEqual({
      completed: true,
      completedAt: timestamp,
      eligible: true,
    })
  })

  it('accepts an ineligible account without completion', () => {
    expect(
      decodeOnboardingCompletion({
        completed: false,
        completedAt: null,
        eligible: false,
      }),
    ).toEqual({
      completed: false,
      completedAt: null,
      eligible: false,
    })
  })

  it('returns immutable completion state', () => {
    const result = decodeOnboardingCompletion({
      completed: true,
      completedAt: timestamp,
      eligible: true,
    })

    expect(Object.isFrozen(result)).toBe(true)
  })

  it.each([
    null,
    undefined,
    [],
    true,
    'completed',
    123,
    {},
    { completed: true },
    {
      completed: 'true',
      completedAt: timestamp,
      eligible: true,
    },
    {
      completed: true,
      completedAt: timestamp,
      eligible: 'true',
    },
    {
      completed: true,
      completedAt: timestamp,
      eligible: false,
    },
    {
      completed: true,
      completedAt: null,
      eligible: true,
    },
    {
      completed: false,
      completedAt: timestamp,
      eligible: true,
    },
    {
      completed: false,
      completedAt: timestamp,
      eligible: false,
    },
    {
      completed: true,
      completedAt: 'invalid-timestamp',
      eligible: true,
    },
    {
      completed: true,
      completedAt: 123,
      eligible: true,
    },
    {
      completed: false,
      eligible: true,
    },
  ])('rejects malformed or inconsistent response %#', (value) => {
    expect(() => decodeOnboardingCompletion(value)).toThrow()
  })
})
