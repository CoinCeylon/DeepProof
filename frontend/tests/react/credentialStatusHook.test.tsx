import {
  act,
  cleanup,
  renderHook,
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
  useCredentialStatus,
} from '../../src/hooks/useCredentialStatus'

const mocks = vi.hoisted(() => ({
  auth: vi.fn(),
  request: vi.fn(),
}))

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: mocks.auth,
}))

const identity = {
  userId: 'user_test',
  deviceId: 'device_test',
  circleId: 'circle_test',
  memberId: 'member_test',
  simulated: false,
  membershipStatus: 'ACTIVE',
  deviceStatus: 'ACTIVE',
  circleTrustStatus: 'TRUSTED',
  verificationAccessGranted: true,
} as const

const ready = {
  memberId: 'member_test',
  status: 'READY',
  ready: true,
  credentialId: 'credential_test',
  credentialVersion: 1,
  commitmentVersion: 1,
  expiresAt: '2027-12-08T00:00:00.000001Z',
}

let controller: AbortController

const apiClient = {
  request: mocks.request,
}

function setAuth(
  changes: Record<string, unknown> = {},
) {
  mocks.auth.mockReturnValue({
    identity,
    status: 'authenticated',
    isAuthenticated: true,
    sessionVersion: 1,
    sessionSignal: controller.signal,
    apiClient,
    ...changes,
  })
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

  mocks.request.mockImplementation(
    async (_path, decode) => decode(ready),
  )
})

afterEach(() => {
  cleanup()
  controller.abort()
})

describe('Session-scoped credential status hook', () => {
  it('loads the real credential status', async () => {
    const { result } = renderHook(
      () => useCredentialStatus(),
    )

    await waitFor(() => {
      expect(result.current.phase).toBe('ready')
    })

    expect(result.current.data).toEqual(ready)
    expect(result.current.enabled).toBe(true)
  })

  it.each([
    { membershipStatus: 'PENDING' },
    { membershipStatus: 'REMOVED' },
    { deviceStatus: 'SUSPENDED' },
    { circleTrustStatus: 'NOT_APPROVED' },
    { circleTrustStatus: 'REJECTED' },
    { verificationAccessGranted: false },
    { simulated: true },
    { circleId: null },
    { memberId: null },
    { deviceId: null },
  ])('blocks ineligible identity %j', async change => {
    setAuth({
      identity: {
        ...identity,
        ...change,
      },
    })

    const { result } = renderHook(
      () => useCredentialStatus(),
    )

    await settle()

    expect(result.current.phase).toBe('idle')
    expect(result.current.data).toBeNull()
    expect(mocks.request).not.toHaveBeenCalled()
  })

  it('blocks unauthenticated access', async () => {
    setAuth({
      identity: null,
      isAuthenticated: false,
      status: 'unauthenticated',
    })

    const { result } = renderHook(
      () => useCredentialStatus(),
    )

    await settle()

    expect(result.current.phase).toBe('idle')
    expect(mocks.request).not.toHaveBeenCalled()
  })

  it('blocks an already aborted session', async () => {
    controller.abort()

    const { result } = renderHook(
      () => useCredentialStatus(),
    )

    await settle()

    expect(result.current.phase).toBe('idle')
    expect(mocks.request).not.toHaveBeenCalled()
  })

  it('returns an error without exposing stale data', async () => {
    mocks.request.mockRejectedValue(
      new Error('Unavailable'),
    )

    const { result } = renderHook(
      () => useCredentialStatus(),
    )

    await waitFor(() => {
      expect(result.current.phase).toBe('error')
    })

    expect(result.current.data).toBeNull()
    expect(mocks.request).toHaveBeenCalledTimes(1)
  })

  it('refreshes and replaces the previous result', async () => {
    const { result } = renderHook(
      () => useCredentialStatus(),
    )

    await waitFor(() => {
      expect(result.current.phase).toBe('ready')
    })

    const revoked = {
      ...ready,
      status: 'REVOKED',
      ready: false,
    }

    mocks.request.mockImplementation(
      async (_path, decode) => decode(revoked),
    )

    act(() => result.current.refresh())

    await waitFor(() => {
      expect(result.current.data?.status).toBe('REVOKED')
    })

    expect(result.current.data?.ready).toBe(false)
    expect(mocks.request).toHaveBeenCalledTimes(2)
  })

  it('discards a response after session invalidation', async () => {
    let resolve!: (value: unknown) => void

    mocks.request.mockImplementation(
      () => new Promise(r => {
        resolve = r
      }),
    )

    const { result, rerender } = renderHook(
      () => useCredentialStatus(),
    )

    await waitFor(() => {
      expect(mocks.request).toHaveBeenCalledTimes(1)
    })

    controller.abort()

    rerender()

    await act(async () => {
      resolve(ready)
    })

    expect(result.current.phase).toBe('idle')
    expect(result.current.data).toBeNull()
  })

  it('clears credential information after trust loss', async () => {
    const { result, rerender } = renderHook(
      () => useCredentialStatus(),
    )

    await waitFor(() => {
      expect(result.current.phase).toBe('ready')
    })

    setAuth({
      identity: {
        ...identity,
        circleTrustStatus: 'REJECTED',
        verificationAccessGranted: false,
      },
    })

    rerender()

    expect(result.current.phase).toBe('idle')
    expect(result.current.data).toBeNull()
  })

  it('does not reuse an old result after trust restoration', async () => {
    const { result, rerender } = renderHook(
      () => useCredentialStatus(),
    )

    await waitFor(() => {
      expect(result.current.phase).toBe('ready')
    })

    setAuth({
      identity: {
        ...identity,
        circleTrustStatus: 'REJECTED',
        verificationAccessGranted: false,
      },
    })

    rerender()
    await settle()

    mocks.request.mockImplementation(
      () => new Promise(() => {}),
    )

    setAuth()
    rerender()

    expect(result.current.phase).toBe('loading')
    expect(result.current.data).toBeNull()
  })

  it('isolates credential data across account changes', async () => {
    const { result, rerender } = renderHook(
      () => useCredentialStatus(),
    )

    await waitFor(() => {
      expect(result.current.phase).toBe('ready')
    })

    controller.abort()
    controller = new AbortController()

    mocks.request.mockImplementation(
      () => new Promise(() => {}),
    )

    setAuth({
      sessionVersion: 2,
      identity: {
        ...identity,
        userId: 'user_other',
        deviceId: 'device_other',
        memberId: 'member_other',
      },
    })

    rerender()

    expect(result.current.phase).toBe('loading')
    expect(result.current.data).toBeNull()
  })

  it('rejects a response belonging to another member', async () => {
    mocks.request.mockImplementation(
      async (_path, decode) => decode({
        ...ready,
        memberId: 'member_other',
      }),
    )

    const { result } = renderHook(
      () => useCredentialStatus(),
    )

    await waitFor(() => {
      expect(result.current.phase).toBe('error')
    })

    expect(result.current.data).toBeNull()
  })
})


describe('Authoritative onboarding credential transitions', () => {
  it('loads credentials when authoritative approval becomes ready', async () => {
    setAuth({
      identity: {
        ...identity,
        circleTrustStatus: 'NOT_APPROVED',
        verificationAccessGranted: false,
      },
    })

    const { result, rerender } = renderHook(
      ({ approved }: { approved: boolean }) =>
        useCredentialStatus(approved ? identity : null),
      {
        initialProps: { approved: false },
      },
    )

    await settle()

    expect(result.current.phase).toBe('idle')
    expect(result.current.data).toBeNull()
    expect(mocks.request).not.toHaveBeenCalled()

    rerender({ approved: true })

    await waitFor(() => {
      expect(result.current.phase).toBe('ready')
    })

    expect(result.current.data).toEqual(ready)
    expect(mocks.request).toHaveBeenCalledTimes(1)
  })

  it('does not fetch credentials before authoritative onboarding is ready', async () => {
    const { result } = renderHook(
      () => useCredentialStatus(null),
    )

    await settle()

    expect(result.current.enabled).toBe(false)
    expect(result.current.phase).toBe('idle')
    expect(result.current.data).toBeNull()
    expect(mocks.request).not.toHaveBeenCalled()
  })

  it('rejects authoritative onboarding from another account', async () => {
    const { result } = renderHook(
      () => useCredentialStatus({
        ...identity,
        userId: 'user_other',
      }),
    )

    await settle()

    expect(result.current.enabled).toBe(false)
    expect(result.current.data).toBeNull()
    expect(mocks.request).not.toHaveBeenCalled()
  })

  it('rejects authoritative onboarding from another device', async () => {
    const { result } = renderHook(
      () => useCredentialStatus({
        ...identity,
        deviceId: 'device_other',
      }),
    )

    await settle()

    expect(result.current.enabled).toBe(false)
    expect(result.current.data).toBeNull()
    expect(mocks.request).not.toHaveBeenCalled()
  })

  it('clears credential readiness when authoritative access is withdrawn', async () => {
    const { result, rerender } = renderHook(
      ({ approved }: { approved: boolean }) =>
        useCredentialStatus(approved ? identity : null),
      {
        initialProps: { approved: true },
      },
    )

    await waitFor(() => {
      expect(result.current.phase).toBe('ready')
    })

    expect(result.current.data).toEqual(ready)

    rerender({ approved: false })

    expect(result.current.enabled).toBe(false)
    expect(result.current.phase).toBe('idle')
    expect(result.current.data).toBeNull()

    await settle()

    expect(mocks.request).toHaveBeenCalledTimes(1)
  })
})
