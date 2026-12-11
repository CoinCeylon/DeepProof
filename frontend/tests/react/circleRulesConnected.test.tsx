import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'

import { MemoryRouter } from 'react-router'

import { CircleRulesPage } from '../../src/pages/CircleRulesPage'

const mocks = vi.hoisted(() => ({
  useAuth: vi.fn(),
  useAccountOnboarding: vi.fn(),
  request: vi.fn(),
  refreshOnboarding: vi.fn(),
}))

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: mocks.useAuth,
}))

vi.mock('../../src/hooks/useAccountOnboarding', () => ({
  useAccountOnboarding: mocks.useAccountOnboarding,
}))

const apiClient = {
  request: mocks.request,
}

function policy(
  circleId = 'circle-test',
  circleName = 'Synthetic Family',
) {
  return {
    circleId,
    circleName,
    policyVersion: 7,
    membership: {
      eligibleStatus: 'ACTIVE',
    },
    corroboration: {
      requiredCount: 3,
      distinctMembersOnly: true,
      requesterAllowed: false,
      expectedSenderAllowed: false,
      requiredRole: 'MEMBER',
      requiredPermission: 'CORROBORATE_REQUEST',
      conflictRule: 'CONCERN_BLOCKS',
    },
    timing: {
      corroborationUnlockMinutes: 6,
      requestExpiryMinutes: 14,
      earlyCorroborationAllowed: true,
      sharedClockRequired: true,
    },
    proof: {
      midnightRequired: true,
      failClosed: true,
      verificationMode: 'REAL_MIDNIGHT',
    },
  }
}

function identity(
  userId = 'user-test',
  circleId = 'circle-test',
) {
  return {
    userId,
    deviceId: `device-${userId}`,
    memberId: `member-${userId}`,
    circleId,
    membershipStatus: 'ACTIVE',
    deviceStatus: 'ACTIVE',
    circleTrustStatus: 'TRUSTED',
    verificationAccessGranted: true,
    simulated: false,
  }
}

function configureSession(
  controller: AbortController,
  sessionVersion = 1,
  userId = 'user-test',
  circleId = 'circle-test',
) {
  const current = identity(userId, circleId)

  mocks.useAuth.mockReturnValue({
    identity: current,
    status: 'authenticated',
    isAuthenticated: true,
    sessionVersion,
    sessionSignal: controller.signal,
    apiClient,
  })

  mocks.useAccountOnboarding.mockReturnValue({
    phase: 'ready',
    verificationReady: true,
    data: {
      identity: current,
      circle: {
        circleId,
      },
      membership: {
        memberId: current.memberId,
        circleId,
        status: 'ACTIVE',
      },
    },
    refresh: mocks.refreshOnboarding,
  })
}

function page() {
  return (
    <MemoryRouter initialEntries={['/circle/rules']}>
      <CircleRulesPage />
    </MemoryRouter>
  )
}

function field(label: string): HTMLElement {
  const term = screen.getByText(label, {
    selector: 'dt',
    exact: true,
  })

  const container = term.parentElement

  if (container === null) {
    throw new Error(`Missing policy field: ${label}`)
  }

  return container
}

function expectField(
  label: string,
  value: string,
) {
  expect(
    within(field(label)).getByText(value, {
      selector: 'dd',
      exact: true,
    }),
  ).toBeTruthy()
}

function deferred<T>() {
  let resolve!: (value: T) => void

  const promise = new Promise<T>((complete) => {
    resolve = complete
  })

  return { promise, resolve }
}

let session: AbortController

beforeEach(() => {
  vi.resetAllMocks()

  session = new AbortController()

  configureSession(session)

  mocks.request.mockImplementation(
    async (
      _path: string,
      decode: (value: unknown) => unknown,
    ) => decode(policy()),
  )
})

afterEach(() => {
  cleanup()
  session.abort()
})

describe('connected Verification Rules page', () => {
  it('renders actual backend policy values instead of baseline constants', async () => {
    render(page())

    await screen.findByText('Synthetic Family')

    expectField('Trusted circle', 'Synthetic Family')
    expectField('Current policy version', '7')
    expectField('Required corroborators', '3')
    expectField('Corroboration threshold', '3')
    expectField('Corroboration delay', '6 minutes')
    expectField('Request expiry', '14 minutes')
    expectField('Early corroboration allowed', 'Yes')
    expectField('Distinct members required', 'Yes')
    expectField('Requester may corroborate', 'No')
    expectField('Expected sender may corroborate', 'No')
    expectField('Conflict rule', 'Concern Blocks')
    expectField('Proof verification mode', 'Real Midnight')
    expectField('Fail-closed proof verification', 'Yes')
    expectField('Shared clock required', 'Yes')
  })

  it('uses the authenticated current-circle GET endpoint', async () => {
    render(page())

    await screen.findByText('Synthetic Family')

    expect(mocks.request).toHaveBeenCalledTimes(1)

    expect(mocks.request).toHaveBeenCalledWith(
      '/api/circles/circle-test/policy',
      expect.any(Function),
      expect.objectContaining({
        method: 'GET',
        authenticated: true,
        expectedStatus: 200,
        signal: expect.any(AbortSignal),
      }),
    )
  })

  it('does not display policy editing controls', async () => {
    render(page())

    await screen.findByText('Synthetic Family')

    expect(
      screen.queryByRole('button', {
        name: /save changes|edit policy|update policy/i,
      }),
    ).toBeNull()

    expect(screen.queryByRole('textbox')).toBeNull()
    expect(screen.queryByRole('spinbutton')).toBeNull()
    expect(screen.queryByRole('combobox')).toBeNull()
    expect(screen.queryByRole('checkbox')).toBeNull()
  })

  it('shows loading without inventing current policy values', async () => {
    const pending = deferred<ReturnType<typeof policy>>()

    mocks.request.mockImplementation(
      async (
        _path: string,
        decode: (value: unknown) => unknown,
      ) => decode(await pending.promise),
    )

    render(page())

    await screen.findByText('Loading current circle policy')

    expectField('Required corroborators', 'Unavailable')
    expectField('Corroboration delay', 'Unavailable')
    expectField('Request expiry', 'Unavailable')

    await act(async () => {
      pending.resolve(policy())
    })

    await screen.findByText('Synthetic Family')
  })

  it('fails closed when the backend cannot retrieve policy', async () => {
    mocks.request.mockRejectedValue(
      new Error('POLICY_UNAVAILABLE'),
    )

    render(page())

    await screen.findByRole('alert')

    expectField('Trusted circle', 'Unavailable')
    expectField('Current policy version', 'Unavailable')
    expectField('Required corroborators', 'Unavailable')
    expectField('Request expiry', 'Unavailable')
  })

  it('rejects a policy returned for another circle', async () => {
    mocks.request.mockImplementation(
      async (
        _path: string,
        decode: (value: unknown) => unknown,
      ) => decode(policy('another-circle', 'Other Family')),
    )

    render(page())

    await screen.findByRole('alert')

    expect(screen.queryByText('Other Family')).toBeNull()
    expectField('Trusted circle', 'Unavailable')
  })

  it('rejects malformed backend policy responses', async () => {
    mocks.request.mockImplementation(
      async (
        _path: string,
        decode: (value: unknown) => unknown,
      ) => decode({
        ...policy(),
        policyVersion: '7',
      }),
    )

    render(page())

    await screen.findByRole('alert')

    expectField('Current policy version', 'Unavailable')
  })

  it('recovers from an API failure through explicit retry', async () => {
    mocks.request.mockRejectedValueOnce(
      new Error('POLICY_UNAVAILABLE'),
    )

    render(page())

    await screen.findByRole('alert')

    fireEvent.click(
      screen.getByRole('button', { name: 'Try again' }),
    )

    await screen.findByText('Synthetic Family')

    expect(mocks.request).toHaveBeenCalledTimes(2)
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('refreshes current policy and replaces old values', async () => {
    render(page())

    await screen.findByText('Synthetic Family')

    mocks.request.mockImplementation(
      async (
        _path: string,
        decode: (value: unknown) => unknown,
      ) => decode({
        ...policy(),
        policyVersion: 8,
        corroboration: {
          ...policy().corroboration,
          requiredCount: 4,
        },
      }),
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Refresh policy',
      }),
    )

    await waitFor(() => {
      expectField('Current policy version', '8')
      expectField('Required corroborators', '4')
    })

    expect(mocks.request).toHaveBeenCalledTimes(2)
  })

  it('does not retrieve policy for an unverified onboarding state', () => {
    const current = mocks.useAccountOnboarding()

    mocks.useAccountOnboarding.mockReturnValue({
      ...current,
      verificationReady: false,
    })

    render(page())

    expect(mocks.request).not.toHaveBeenCalled()
    expectField('Trusted circle', 'Unavailable')
  })

  it('does not retrieve policy for mismatched onboarding identity', () => {
    const current = mocks.useAccountOnboarding()

    mocks.useAccountOnboarding.mockReturnValue({
      ...current,
      data: {
        ...current.data,
        identity: {
          ...current.data.identity,
          userId: 'another-user',
        },
      },
    })

    render(page())

    expect(mocks.request).not.toHaveBeenCalled()
    expectField('Trusted circle', 'Unavailable')
  })

  it('does not retrieve policy for mismatched circle membership', () => {
    const current = mocks.useAccountOnboarding()

    mocks.useAccountOnboarding.mockReturnValue({
      ...current,
      data: {
        ...current.data,
        membership: {
          ...current.data.membership,
          circleId: 'another-circle',
        },
      },
    })

    render(page())

    expect(mocks.request).not.toHaveBeenCalled()
    expectField('Trusted circle', 'Unavailable')
  })

  it('does not retrieve policy for inactive membership', () => {
    const current = mocks.useAccountOnboarding()

    mocks.useAccountOnboarding.mockReturnValue({
      ...current,
      data: {
        ...current.data,
        membership: {
          ...current.data.membership,
          status: 'SUSPENDED',
        },
      },
    })

    render(page())

    expect(mocks.request).not.toHaveBeenCalled()
    expectField('Trusted circle', 'Unavailable')
  })

  it('does not retrieve real policy in simulated identity mode', () => {
    const current = mocks.useAuth()

    mocks.useAuth.mockReturnValue({
      ...current,
      identity: {
        ...current.identity,
        simulated: true,
      },
    })

    render(page())

    expect(mocks.request).not.toHaveBeenCalled()
    expectField('Trusted circle', 'Unavailable')
  })

  it('does not retrieve policy for signed-out users', () => {
    const current = mocks.useAuth()

    mocks.useAuth.mockReturnValue({
      ...current,
      identity: null,
      status: 'signed-out',
      isAuthenticated: false,
    })

    render(page())

    expect(mocks.request).not.toHaveBeenCalled()
    expectField('Trusted circle', 'Unavailable')
  })

  it('clears displayed policy after session invalidation and rerender', async () => {
    const view = render(page())

    await screen.findByText('Synthetic Family')

    session.abort()

    view.rerender(page())

    expect(screen.queryByText('Synthetic Family')).toBeNull()
    expectField('Trusted circle', 'Unavailable')
  })

  it('cancels an in-flight policy request on unmount', async () => {
    const pending = deferred<ReturnType<typeof policy>>()

    let observedSignal: AbortSignal | undefined

    mocks.request.mockImplementation(
      async (
        _path: string,
        decode: (value: unknown) => unknown,
        options: { signal: AbortSignal },
      ) => {
        observedSignal = options.signal

        return decode(await pending.promise)
      },
    )

    const view = render(page())

    await waitFor(() => {
      expect(observedSignal).toBeDefined()
    })

    view.unmount()

    expect(observedSignal?.aborted).toBe(true)

    await act(async () => {
      pending.resolve(policy())
    })
  })

  it('discards a previous session response after switching circles', async () => {
    const oldResponse = deferred<ReturnType<typeof policy>>()

    let oldSignal: AbortSignal | undefined

    mocks.request.mockImplementation(
      async (
        path: string,
        decode: (value: unknown) => unknown,
        options: { signal: AbortSignal },
      ) => {
        if (path.includes('/circle-test/')) {
          oldSignal = options.signal

          return decode(await oldResponse.promise)
        }

        return decode(
          policy('circle-next', 'Next Family'),
        )
      },
    )

    const view = render(page())

    await waitFor(() => {
      expect(oldSignal).toBeDefined()
    })

    session.abort()

    const nextSession = new AbortController()

    try {
      configureSession(
        nextSession,
        2,
        'user-next',
        'circle-next',
      )

      view.rerender(page())

      await screen.findByText('Next Family')

      expect(oldSignal?.aborted).toBe(true)

      await act(async () => {
        oldResponse.resolve(policy())
      })

      expect(screen.queryByText('Synthetic Family')).toBeNull()
      expectField('Trusted circle', 'Next Family')
    } finally {
      nextSession.abort()
    }
  })

  it('does not retain old policy after a failed refresh', async () => {
    render(page())

    await screen.findByText('Synthetic Family')

    mocks.request.mockRejectedValue(
      new Error('POLICY_UNAVAILABLE'),
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Refresh policy',
      }),
    )

    await screen.findByRole('alert')

    expect(screen.queryByText('Synthetic Family')).toBeNull()
    expectField('Trusted circle', 'Unavailable')
    expectField('Current policy version', 'Unavailable')
  })
})
