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

import { AccountOnboardingStatusRoute } from '../../src/routes/AccountOnboardingStatusRoute'
import { createAccountDeviceService } from '../../src/services/accountDeviceApi'
import type { ApiClient } from '../../src/services/apiClient'

const mocks = vi.hoisted(() => ({
  auth: vi.fn(),
  onboarding: vi.fn(),
  request: vi.fn(),
  refresh: vi.fn(),
}))

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: mocks.auth,
}))

vi.mock('../../src/hooks/useAccountOnboarding', () => ({
  useAccountOnboarding: mocks.onboarding,
}))

vi.mock('../../src/utils/onboardingPresentation', () => ({
  buildOnboardingPresentation: () => ({}),
}))

vi.mock('../../src/pages/OnboardingStatusPage', () => ({
  OnboardingStatusPage: ({
    feedback,
    onRefresh,
  }: {
    feedback?: string
    onRefresh?: () => void
  }) => (
    <section>
      <span>{feedback}</span>
      <button onClick={onRefresh}>
        Refresh Status
      </button>
    </section>
  ),
}))

const timestamp = '2026-12-07T00:00:00.000001Z'

const validApproval = {
  circleId: 'circle_test',
  deviceId: 'device_test',
  memberId: 'member_test',
  status: 'PENDING_APPROVAL',
  requestedAt: timestamp,
  updatedAt: timestamp,
  decidedByMemberId: null,
}

function makeData() {
  return {
    state: 'DEVICE_APPROVAL_REQUIRED',
    canRequestDeviceApproval: true,
    identity: {
      userId: 'user_test',
      circleId: 'circle_test',
      deviceId: 'device_test',
      simulated: false,
    },
    membership: {
      status: 'ACTIVE',
    },
  }
}

let controller: AbortController

function setAuth(version = 1) {
  mocks.auth.mockReturnValue({
    apiClient: { request: mocks.request },
    isAuthenticated: true,
    sessionVersion: version,
    sessionSignal: controller.signal,
  })
}

function setStatus(data: unknown, phase = 'ready') {
  mocks.onboarding.mockReturnValue({
    enabled: true,
    phase,
    data,
    destination: '/onboarding/status',
    refresh: mocks.refresh,
    error: null,
  })
}

function setup() {
  return render(
    <StrictMode>
      <AccountOnboardingStatusRoute />
    </StrictMode>,
  )
}

async function settle() {
  await act(async () => {
    await Promise.resolve()
    await Promise.resolve()
  })
}

beforeEach(() => {
  vi.resetAllMocks()

  controller = new AbortController()

  setAuth()
  setStatus(makeData())

  mocks.request.mockImplementation(
    async (_path, decode) => decode(validApproval),
  )
})

afterEach(() => {
  cleanup()
  controller.abort()
})

describe('Automatic initial device approval route', () => {
  it('automatically submits exactly once under StrictMode', async () => {
    setup()

    await waitFor(() => {
      expect(mocks.refresh).toHaveBeenCalledTimes(1)
    })

    expect(mocks.request).toHaveBeenCalledTimes(1)

    expect(mocks.request).toHaveBeenCalledWith(
      '/api/circles/circle_test/devices/initial-approval-request',
      expect.any(Function),
      expect.objectContaining({
        method: 'POST',
        expectedStatus: 200,
        signal: expect.any(AbortSignal),
      }),
    )
  })

  it('does not submit again after a status refresh', async () => {
    const view = setup()

    await waitFor(() => {
      expect(mocks.refresh).toHaveBeenCalledTimes(1)
    })

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Refresh Status',
      }),
    )

    view.rerender(
      <StrictMode>
        <AccountOnboardingStatusRoute />
      </StrictMode>,
    )

    await settle()

    expect(mocks.request).toHaveBeenCalledTimes(1)
  })

  it.each([
    'DEVICE_APPROVAL_PENDING',
    'DEVICE_APPROVAL_REJECTED',
    'MEMBERSHIP_PENDING',
    'MEMBERSHIP_REJECTED',
    'DEVICE_UNAVAILABLE',
    'VERIFICATION_READY',
  ])('does not submit in state %s', async (state) => {
    setStatus({
      ...makeData(),
      state,
    })

    setup()
    await settle()

    expect(mocks.request).not.toHaveBeenCalled()
  })

  it('requires authoritative approval permission', async () => {
    setStatus({
      ...makeData(),
      canRequestDeviceApproval: false,
    })

    setup()
    await settle()

    expect(mocks.request).not.toHaveBeenCalled()
  })

  it.each(['SUSPENDED', 'REMOVED'])(
    'does not submit for %s membership',
    async (status) => {
      setStatus({
        ...makeData(),
        membership: { status },
      })

      setup()
      await settle()

      expect(mocks.request).not.toHaveBeenCalled()
    },
  )

  it('does not submit for simulated identities', async () => {
    const data = makeData()

    setStatus({
      ...data,
      identity: {
        ...data.identity,
        simulated: true,
      },
    })

    setup()
    await settle()

    expect(mocks.request).not.toHaveBeenCalled()
  })

  it.each(['circleId', 'deviceId', 'userId'])(
    'requires a valid %s',
    async (field) => {
      const data = makeData()

      setStatus({
        ...data,
        identity: {
          ...data.identity,
          [field]: null,
        },
      })

      setup()
      await settle()

      expect(mocks.request).not.toHaveBeenCalled()
    },
  )

  it('does not submit with an aborted session', async () => {
    controller.abort()

    setup()
    await settle()

    expect(mocks.request).not.toHaveBeenCalled()
  })

  it('does not retry a rejected submission', async () => {
    mocks.request.mockRejectedValue(
      new Error('Approval rejected'),
    )

    const view = setup()

    await waitFor(() => {
      expect(
        screen.getByText(/Refresh Status before|Refresh Status to/),
      ).toBeTruthy()
    })

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Refresh Status',
      }),
    )

    view.rerender(
      <StrictMode>
        <AccountOnboardingStatusRoute />
      </StrictMode>,
    )

    await settle()

    expect(mocks.request).toHaveBeenCalledTimes(1)
  })

  it('discards a late response after session invalidation', async () => {
    let resolve!: (value: unknown) => void

    mocks.request.mockImplementation(
      () => new Promise(r => {
        resolve = r
      }),
    )

    setup()

    await waitFor(() => {
      expect(mocks.request).toHaveBeenCalledTimes(1)
    })

    controller.abort()

    await act(async () => {
      resolve(validApproval)
    })

    expect(mocks.refresh).not.toHaveBeenCalled()
  })
})

describe('Initial approval response binding', () => {
  function serviceFor(response: unknown) {
    const request = vi.fn(
      async (_path, decode) => decode(response),
    )

    return createAccountDeviceService(
      { request } as unknown as ApiClient,
    )
  }

  it('accepts a valid pending approval response', async () => {
    const service = serviceFor(validApproval)

    await expect(
      service.requestInitialDeviceApproval(
        'circle_test',
        'device_test',
      ),
    ).resolves.toEqual(validApproval)
  })

  it.each([
    { circleId: 'circle_other' },
    { deviceId: 'device_other' },
    { status: 'TRUSTED' },
    { status: 'REJECTED' },
    { status: 'REVOKED' },
    { requestedAt: 'invalid' },
    { updatedAt: 'invalid' },
    { memberId: '' },
  ])('rejects mismatched response %j', async (change) => {
    const service = serviceFor({
      ...validApproval,
      ...change,
    })

    await expect(
      service.requestInitialDeviceApproval(
        'circle_test',
        'device_test',
      ),
    ).rejects.toThrow()
  })
})
