import {
  act,
  renderHook,
  waitFor,
} from '@testing-library/react'
import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'
import {
  useCompletedCorroborations,
} from '../../src/hooks/useCompletedCorroborations'

const mocks = vi.hoisted(() => ({
  auth: {
    identity: {
      userId: 'user-a',
      deviceId: 'device-a',
      simulated: false,
      memberId: 'member-a',
      circleId: 'circle-a',
      membershipStatus: 'ACTIVE',
      deviceStatus: 'ACTIVE',
      circleTrustStatus: 'TRUSTED',
      verificationAccessGranted: true,
    },
    isAuthenticated: true,
    sessionVersion: 1,
    sessionSignal: new AbortController().signal,
    apiClient: {},
  },
  getCompleted: vi.fn(),
}))

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: () => mocks.auth,
}))

vi.mock('../../src/services/corroborationQueryApi', () => ({
  createCorroborationQueryService: () => ({
    getCompleted: mocks.getCompleted,
  }),
}))

function history(marker: string) {
  return {
    completed: [{ requesterId: 'external-requester', expectedSenderId: 'external-sender', requesterName: marker }],
  }
}

function deferred<T>() {
  let resolve!: (value: T) => void

  const promise = new Promise<T>(yes => {
    resolve = yes
  })

  return { promise, resolve }
}

describe('Completed corroboration history session isolation', () => {
  beforeEach(() => {
    mocks.getCompleted.mockReset()

    mocks.auth = {
      identity: {
        userId: 'user-a',
        deviceId: 'device-a',
        simulated: false,
        memberId: 'member-a',
        circleId: 'circle-a',
        membershipStatus: 'ACTIVE',
        deviceStatus: 'ACTIVE',
        circleTrustStatus: 'TRUSTED',
        verificationAccessGranted: true,
      },
      isAuthenticated: true,
      sessionVersion: 1,
      sessionSignal: new AbortController().signal,
      apiClient: {},
    }
  })

  it('loads real account history', async () => {
    mocks.getCompleted.mockResolvedValue(history('ACCOUNT_A'))

    const { result } = renderHook(useCompletedCorroborations)

    await waitFor(() => {
      expect(result.current.state).toEqual({
        status: 'success',
        data: history('ACCOUNT_A'),
      })
    })

    expect(mocks.getCompleted).toHaveBeenCalledWith(
      expect.any(AbortSignal),
    )
  })

  it.each([
    'simulated',
    'unauthenticated',
    'aborted',
    'unbound',
  ])('does not retrieve history when %s', async condition => {
    if (condition === 'simulated') {
      mocks.auth.identity.simulated = true
    }

    if (condition === 'unauthenticated') {
      mocks.auth.isAuthenticated = false
    }

    if (condition === 'aborted') {
      const controller = new AbortController()
      controller.abort()
      mocks.auth.sessionSignal = controller.signal
    }

    if (condition === 'unbound') {
      mocks.auth.identity.deviceId = ''
    }

    const { result } = renderHook(useCompletedCorroborations)

    await act(async () => {
      await Promise.resolve()
    })

    expect(result.current.state.status).toBe('idle')
    expect(mocks.getCompleted).not.toHaveBeenCalled()
  })

  it.each([
    'account',
    'device',
    'session-version',
    'session-signal',
    'api-client',
    'logout',
    'simulated',
  ])('clears cached history after %s changes', async change => {
    mocks.getCompleted.mockResolvedValueOnce(
      history('OLD_PRIVATE_HISTORY'),
    )

    const next = deferred<ReturnType<typeof history>>()

    mocks.getCompleted.mockReturnValue(next.promise)

    const { result, rerender } =
      renderHook(useCompletedCorroborations)

    await waitFor(() => {
      expect(result.current.state.status).toBe('success')
    })

    if (change === 'account') {
      mocks.auth.identity.userId = 'user-b'
    }

    if (change === 'device') {
      mocks.auth.identity.deviceId = 'device-b'
    }

    if (change === 'session-version') {
      mocks.auth.sessionVersion++
    }

    if (change === 'session-signal') {
      mocks.auth.sessionSignal =
        new AbortController().signal
    }

    if (change === 'api-client') {
      mocks.auth.apiClient = {}
    }

    if (change === 'logout') {
      mocks.auth.isAuthenticated = false
    }

    if (change === 'simulated') {
      mocks.auth.identity.simulated = true
    }

    rerender()

    expect(JSON.stringify(result.current.state))
      .not.toContain('OLD_PRIVATE_HISTORY')

    if (change === 'logout' || change === 'simulated') {
      expect(result.current.state.status).toBe('idle')
    } else {
      expect(result.current.state.status).toBe('loading')

      await act(async () => {
        next.resolve(history('NEW_HISTORY'))
      })

      await waitFor(() => {
        expect(result.current.state).toEqual({
          status: 'success',
          data: history('NEW_HISTORY'),
        })
      })
    }
  })

  it('ignores late responses from the previous account', async () => {
    const old = deferred<ReturnType<typeof history>>()
    const next = deferred<ReturnType<typeof history>>()

    mocks.getCompleted
      .mockReturnValueOnce(old.promise)
      .mockReturnValueOnce(next.promise)

    const { result, rerender } =
      renderHook(useCompletedCorroborations)

    const oldSignal =
      mocks.getCompleted.mock.calls[0]![0] as AbortSignal

    mocks.auth.identity.userId = 'user-b'
    mocks.auth.sessionVersion++

    rerender()

    expect(oldSignal.aborted).toBe(true)

    await act(async () => {
      next.resolve(history('ACCOUNT_B'))
    })

    await waitFor(() => {
      expect(result.current.state).toEqual({
        status: 'success',
        data: history('ACCOUNT_B'),
      })
    })

    await act(async () => {
      old.resolve(history('ACCOUNT_A_PRIVATE'))
    })

    expect(result.current.state).toEqual({
      status: 'success',
      data: history('ACCOUNT_B'),
    })
  })

  it('clears old history when refresh fails', async () => {
    mocks.getCompleted.mockResolvedValueOnce(
      history('OLD_HISTORY'),
    )

    const { result } = renderHook(useCompletedCorroborations)

    await waitFor(() => {
      expect(result.current.state.status).toBe('success')
    })

    mocks.getCompleted.mockRejectedValueOnce(
      new Error('Unavailable'),
    )

    act(() => {
      result.current.refresh()
    })

    expect(result.current.state.status).toBe('loading')

    await waitFor(() => {
      expect(result.current.state.status).toBe('error')
    })

    expect(JSON.stringify(result.current.state))
      .not.toContain('OLD_HISTORY')
  })

  it('aborts history retrieval when unmounted', () => {
    mocks.getCompleted.mockReturnValue(
      new Promise(() => {}),
    )

    const { unmount } = renderHook(useCompletedCorroborations)

    const signal =
      mocks.getCompleted.mock.calls[0]![0] as AbortSignal

    unmount()

    expect(signal.aborted).toBe(true)
  })
})


describe('Completed corroboration scope security', () => {
  beforeEach(() => {
    mocks.getCompleted.mockReset()

    mocks.auth = {
      identity: {
        userId: 'user-a',
        deviceId: 'device-a',
        simulated: false,
        memberId: 'member-a',
        circleId: 'circle-a',
        membershipStatus: 'ACTIVE',
        deviceStatus: 'ACTIVE',
        circleTrustStatus: 'TRUSTED',
        verificationAccessGranted: true,
      },
      isAuthenticated: true,
      sessionVersion: 1,
      sessionSignal: new AbortController().signal,
      apiClient: {},
    }
  })

  it.each([
    'memberId',
    'circleId',
  ] as const)('isolates historical records after %s changes', async field => {
    mocks.getCompleted.mockResolvedValueOnce(history('PRIVATE_A'))

    const next = deferred<ReturnType<typeof history>>()

    mocks.getCompleted.mockReturnValue(next.promise)

    const { result, rerender } =
      renderHook(useCompletedCorroborations)

    await waitFor(() => {
      expect(result.current.state.status).toBe('success')
    })

    mocks.auth.identity[field] = 'different-scope'

    rerender()

    expect(result.current.state.status).toBe('loading')
    expect(JSON.stringify(result.current.state)).not.toContain('PRIVATE_A')

    await act(async () => {
      next.resolve(history('PRIVATE_B'))
    })

    await waitFor(() => {
      expect(result.current.state).toEqual({
        status: 'success',
        data: history('PRIVATE_B'),
      })
    })
  })

  it.each([
    ['membershipStatus', 'REMOVED'],
    ['deviceStatus', 'SUSPENDED'],
    ['circleTrustStatus', 'REJECTED'],
    ['verificationAccessGranted', false],
    ['memberId', ''],
    ['circleId', ''],
  ] as const)('blocks history after invalid %s', async (field, value) => {
    mocks.getCompleted.mockResolvedValue(history('PRIVATE_HISTORY'))

    const { result, rerender } =
      renderHook(useCompletedCorroborations)

    await waitFor(() => {
      expect(result.current.state.status).toBe('success')
    })

    Object.assign(mocks.auth.identity, {
      [field]: value,
    })

    rerender()

    expect(result.current.state.status).toBe('idle')
    expect(JSON.stringify(result.current.state)).not.toContain('PRIVATE_HISTORY')
  })

  it.each([
    'requesterId',
    'expectedSenderId',
  ] as const)('rejects history belonging to an excluded %s', async field => {
    mocks.getCompleted.mockResolvedValue({
      completed: [{
        requesterId: 'external-requester',
        expectedSenderId: 'external-sender',
        [field]: 'user-a',
      }],
    })

    const { result } =
      renderHook(useCompletedCorroborations)

    await waitFor(() => {
      expect(result.current.state.status).toBe('error')
    })
  })

  it('does not restore old history after trust is restored', async () => {
    mocks.getCompleted.mockResolvedValueOnce(history('OLD_PRIVATE_HISTORY'))

    const next = deferred<ReturnType<typeof history>>()

    mocks.getCompleted.mockReturnValue(next.promise)

    const { result, rerender } =
      renderHook(useCompletedCorroborations)

    await waitFor(() => {
      expect(result.current.state.status).toBe('success')
    })

    mocks.auth.identity.circleTrustStatus = 'REJECTED'
    rerender()

    expect(result.current.state.status).toBe('idle')

    mocks.auth.identity.circleTrustStatus = 'TRUSTED'
    rerender()

    expect(result.current.state.status).toBe('loading')
    expect(JSON.stringify(result.current.state)).not.toContain('OLD_PRIVATE_HISTORY')

    await act(async () => {
      next.resolve(history('FRESH_HISTORY'))
    })

    await waitFor(() => {
      expect(result.current.state).toEqual({
        status: 'success',
        data: history('FRESH_HISTORY'),
      })
    })
  })
})
