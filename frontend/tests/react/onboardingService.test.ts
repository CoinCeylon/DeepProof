/**
 * DeepProof - Onboarding Access Contract Tests
 */

import {
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  createApiClient,
} from '../../src/services/apiClient'

import {
  ONBOARDING_STATES,
  decodeOnboardingAccess,
  canContinueToDashboard,
  getOnboardingAccessStatus,
} from '../../src/services/onboardingService'

describe('Onboarding access contract', () => {
  it.each(ONBOARDING_STATES)(
    'accepts the confirmed state %s',
    state => {
      expect(
        decodeOnboardingAccess({
          state,
          verificationAccessGranted: false,
        }),
      ).toEqual({
        state,
        verificationAccessGranted: false,
      })
    },
  )

  it('rejects an unknown onboarding state', () => {
    expect(() =>
      decodeOnboardingAccess({
        state: 'UNKNOWN',
        verificationAccessGranted: true,
      }),
    ).toThrow()
  })

  it('rejects a missing access flag', () => {
    expect(() =>
      decodeOnboardingAccess({
        state: 'VERIFICATION_READY',
      }),
    ).toThrow()
  })

  it('rejects a non-boolean access flag', () => {
    expect(() =>
      decodeOnboardingAccess({
        state: 'VERIFICATION_READY',
        verificationAccessGranted: 'true',
      }),
    ).toThrow()
  })

  it('allows continuation only when readiness and access are confirmed', () => {
    expect(
      canContinueToDashboard({
        state: 'VERIFICATION_READY',
        verificationAccessGranted: true,
      }),
    ).toBe(true)
  })

  it('denies continuation when verification access is false', () => {
    expect(
      canContinueToDashboard({
        state: 'VERIFICATION_READY',
        verificationAccessGranted: false,
      }),
    ).toBe(false)
  })

  it('denies continuation during incomplete onboarding', () => {
    for (const state of ONBOARDING_STATES) {
      if (state === 'VERIFICATION_READY') {
        continue
      }

      expect(
        canContinueToDashboard({
          state,
          verificationAccessGranted: true,
        }),
      ).toBe(false)
    }
  })

  it('uses the existing authenticated API client', async () => {
    const fetcher = vi.fn<typeof fetch>()

    fetcher.mockResolvedValue(
      new Response(
        JSON.stringify({
          state: 'VERIFICATION_READY',
          verificationAccessGranted: true,
        }),
        {
          status: 200,
          headers: {
            'Content-Type': 'application/json',
          },
        },
      ),
    )

    const client = createApiClient(
      () => 'test-session-token',
      fetcher,
    )

    const controller = new AbortController()

    const result =
      await getOnboardingAccessStatus(
        client,
        controller.signal,
      )

    expect(result).toEqual({
      state: 'VERIFICATION_READY',
      verificationAccessGranted: true,
    })

    expect(fetcher).toHaveBeenCalledTimes(1)

    const [path, options] =
      fetcher.mock.calls[0]!

    expect(path).toBe(
      '/api/account/onboarding-status',
    )

    expect(options?.method).toBe('GET')

    expect(
      new Headers(options?.headers)
        .get('Authorization'),
    ).toBe('Bearer test-session-token')
  })
})