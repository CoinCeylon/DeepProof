import { StrictMode } from 'react'
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'
import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  MemoryRouter,
  Route,
  Routes,
} from 'react-router'

import {
  AccountVerificationGuard,
} from '../../src/routes/AccountVerificationGuard'

import { ROUTES } from '../../src/routes/paths'

const mocks = vi.hoisted(() => ({
  auth: vi.fn(),
  onboarding: vi.fn(),
  refreshIdentity: vi.fn(),
  refreshOnboarding: vi.fn(),
}))

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: mocks.auth,
}))

vi.mock('../../src/hooks/useAccountOnboarding', () => ({
  useAccountOnboarding: mocks.onboarding,
}))

vi.mock('../../src/components/common/AppLoadingScreen', () => ({
  AppLoadingScreen: ({ message }: { message: string }) => (
    <div role="status">{message}</div>
  ),
}))

const readyIdentity = {
  userId: 'usr_test',
  deviceId: 'dev_test',
  circleId: 'circle_test',
  memberId: 'member_test',
  simulated: false,
  fullName: 'Test Account',
  email: 'test@example.com',
  membershipStatus: 'ACTIVE',
  deviceStatus: 'ACTIVE',
  circleTrustStatus: 'TRUSTED',
  verificationAccessGranted: true,
}

const pendingIdentity = {
  ...readyIdentity,
  deviceStatus: 'SUSPENDED',
  verificationAccessGranted: false,
}

function deferred() {
  let resolve!: (value: unknown) => void
  let reject!: (reason?: unknown) => void

  const promise = new Promise<unknown>((yes, no) => {
    resolve = yes
    reject = no
  })

  return { promise, resolve, reject }
}

let controller: AbortController

function setAuth(
  identity: object | null = readyIdentity,
  overrides: Record<string, unknown> = {},
) {
  mocks.auth.mockReturnValue({
    identity,
    status: 'authenticated',
    isAuthenticated: true,
    sessionVersion: 1,
    sessionSignal: controller.signal,
    refreshIdentity: mocks.refreshIdentity,
    ...overrides,
  })
}

function setOnboarding(
  overrides: Record<string, unknown> = {},
) {
  mocks.onboarding.mockReturnValue({
    enabled: true,
    phase: 'ready',
    data: {
      identity: readyIdentity,
      state: 'VERIFICATION_READY',
      verificationAccessGranted: true,
    },
    verificationReady: true,
    destination: ROUTES.DASHBOARD,
    error: null,
    refresh: mocks.refreshOnboarding,
    ...overrides,
  })
}

function application(strict = false) {
  const content = (
    <MemoryRouter initialEntries={['/protected-test']}>
      <Routes>
        <Route element={<AccountVerificationGuard />}>
          <Route
            path="/protected-test"
            element={<div>Protected content</div>}
          />
        </Route>

        <Route
          path={ROUTES.LOGIN}
          element={<div>Login destination</div>}
        />

        <Route
          path={ROUTES.ONBOARDING_STATUS}
          element={<div>Onboarding destination</div>}
        />
      </Routes>
    </MemoryRouter>
  )

  return strict
    ? <StrictMode>{content}</StrictMode>
    : content
}

beforeEach(() => {
  vi.resetAllMocks()

  controller = new AbortController()

  setAuth()
  setOnboarding()

  mocks.refreshIdentity.mockResolvedValue(readyIdentity)
})

afterEach(() => {
  cleanup()
  controller.abort()
})

describe('Account verification reconciliation', () => {
  it('does not refresh an already synchronized identity', async () => {
    render(application())

    expect(screen.getByText('Protected content')).toBeTruthy()

    await act(async () => {})

    expect(mocks.refreshIdentity).not.toHaveBeenCalled()
  })

  it('withholds protected content until approved device identity is synchronized', async () => {
    const request = deferred()

    setAuth(pendingIdentity)

    mocks.refreshIdentity.mockReturnValue(request.promise)

    const view = render(application())

    expect(screen.queryByText('Protected content')).toBeNull()

    await waitFor(() => {
      expect(mocks.refreshIdentity).toHaveBeenCalledTimes(1)
    })

    await act(async () => {
      setAuth(readyIdentity)
      request.resolve(readyIdentity)
      view.rerender(application())
    })

    expect(screen.getByText('Protected content')).toBeTruthy()

    expect(mocks.refreshIdentity).toHaveBeenCalledTimes(1)
  })

  it.each([
    ['circleId', 'circle_old'],
    ['memberId', 'member_old'],
    ['membershipStatus', 'SUSPENDED'],
    ['deviceStatus', 'SUSPENDED'],
    ['circleTrustStatus', 'NOT_APPROVED'],
    ['verificationAccessGranted', false],
  ])(
    'reconciles mismatched %s',
    async (field, value) => {
      const request = deferred()

      setAuth({
        ...readyIdentity,
        [field]: value,
      })

      mocks.refreshIdentity.mockReturnValue(request.promise)

      const view = render(application())

      expect(screen.queryByText('Protected content')).toBeNull()

      await waitFor(() => {
        expect(mocks.refreshIdentity).toHaveBeenCalledTimes(1)
      })

      await act(async () => {
        setAuth(readyIdentity)
        request.resolve(readyIdentity)
        view.rerender(application())
      })

      expect(screen.getByText('Protected content')).toBeTruthy()
    },
  )

  it('shows a retry option when reconciliation rejects', async () => {
    setAuth(pendingIdentity)

    mocks.refreshIdentity.mockRejectedValue(
      new Error('Refresh failed'),
    )

    render(application())

    await screen.findByText(
      'Account status requires confirmation',
    )

    expect(screen.queryByText('Protected content')).toBeNull()

    expect(
      screen.getByRole('button', { name: 'Try again' }),
    ).toBeTruthy()

    expect(mocks.refreshIdentity).toHaveBeenCalledTimes(1)
  })

  it('does not grant access when refresh leaves identity unchanged', async () => {
    setAuth(pendingIdentity)

    mocks.refreshIdentity.mockResolvedValue(pendingIdentity)

    render(application())

    await screen.findByText(
      'Account status requires confirmation',
    )

    expect(screen.queryByText('Protected content')).toBeNull()

    expect(mocks.refreshIdentity).toHaveBeenCalledTimes(1)
  })

  it('allows a manual retry after failed reconciliation', async () => {
    setAuth(pendingIdentity)

    const second = deferred()

    mocks.refreshIdentity
      .mockRejectedValueOnce(new Error('Refresh failed'))
      .mockReturnValueOnce(second.promise)

    const view = render(application())

    const retry = await screen.findByRole(
      'button',
      { name: 'Try again' },
    )

    fireEvent.click(retry)

    await waitFor(() => {
      expect(mocks.refreshIdentity).toHaveBeenCalledTimes(2)
    })

    expect(mocks.refreshOnboarding).toHaveBeenCalledTimes(1)

    expect(screen.queryByText('Protected content')).toBeNull()

    await act(async () => {
      setAuth(readyIdentity)
      second.resolve(readyIdentity)
      view.rerender(application())
    })

    expect(screen.getByText('Protected content')).toBeTruthy()
  })

  it('does not duplicate reconciliation under StrictMode', async () => {
    const request = deferred()

    setAuth(pendingIdentity)

    mocks.refreshIdentity.mockReturnValue(request.promise)

    const view = render(application(true))

    await waitFor(() => {
      expect(mocks.refreshIdentity).toHaveBeenCalledTimes(1)
    })

    view.rerender(application(true))

    await act(async () => {})

    expect(mocks.refreshIdentity).toHaveBeenCalledTimes(1)

    expect(screen.queryByText('Protected content')).toBeNull()
  })

  it('does not reconcile an account awaiting device approval', async () => {
    setAuth(pendingIdentity)

    setOnboarding({
      verificationReady: false,
      destination: ROUTES.ONBOARDING_STATUS,
      data: {
        identity: pendingIdentity,
        state: 'DEVICE_APPROVAL_PENDING',
        verificationAccessGranted: false,
      },
    })

    render(application())

    await screen.findByText('Onboarding destination')

    expect(screen.queryByText('Protected content')).toBeNull()

    expect(mocks.refreshIdentity).not.toHaveBeenCalled()
  })

  it('rejects access after session invalidation during reconciliation', async () => {
    const request = deferred()

    setAuth(pendingIdentity)

    mocks.refreshIdentity.mockReturnValue(request.promise)

    const view = render(application())

    await waitFor(() => {
      expect(mocks.refreshIdentity).toHaveBeenCalledTimes(1)
    })

    await act(async () => {
      controller.abort()

      setAuth(null, {
        status: 'signed-out',
        isAuthenticated: false,
        sessionVersion: 2,
      })

      view.rerender(application())

      request.resolve(readyIdentity)
    })

    await screen.findByText('Login destination')

    expect(screen.queryByText('Protected content')).toBeNull()
  })

  it('ignores late reconciliation failure after session replacement', async () => {
    const request = deferred()

    setAuth(pendingIdentity)

    mocks.refreshIdentity.mockReturnValue(request.promise)

    const view = render(application())

    await waitFor(() => {
      expect(mocks.refreshIdentity).toHaveBeenCalledTimes(1)
    })

    await act(async () => {
      controller.abort()

      controller = new AbortController()

      setAuth(readyIdentity, {
        sessionVersion: 2,
      })

      view.rerender(application())

      request.reject(new Error('Old session failure'))
    })

    expect(screen.getByText('Protected content')).toBeTruthy()

    expect(
      screen.queryByText('Account status requires confirmation'),
    ).toBeNull()
  })

  it('preserves existing simulated authentication behaviour', async () => {
    setAuth({
      userId: 'demo_user',
      deviceId: 'demo_device',
      simulated: true,
    })

    setOnboarding({
      phase: 'idle',
      data: null,
      verificationReady: false,
    })

    render(application())

    expect(screen.getByText('Protected content')).toBeTruthy()

    await act(async () => {})

    expect(mocks.refreshIdentity).not.toHaveBeenCalled()
  })

  it('withholds protected content while onboarding status is loading', async () => {
    setOnboarding({
      phase: 'loading',
      data: null,
      verificationReady: false,
    })

    render(application())

    expect(screen.queryByText('Protected content')).toBeNull()

    expect(screen.getByRole('status')).toBeTruthy()

    await act(async () => {})

    expect(mocks.refreshIdentity).not.toHaveBeenCalled()
  })

  it('does not grant access when onboarding retrieval fails', async () => {
    setOnboarding({
      phase: 'error',
      data: null,
      verificationReady: false,
      error: 'Account status unavailable',
    })

    render(application())

    expect(screen.queryByText('Protected content')).toBeNull()

    expect(
      screen.getByText('Unable to verify account access'),
    ).toBeTruthy()

    fireEvent.click(
      screen.getByRole('button', { name: 'Try again' }),
    )

    expect(mocks.refreshOnboarding).toHaveBeenCalledTimes(1)

    expect(mocks.refreshIdentity).not.toHaveBeenCalled()
  })
})
