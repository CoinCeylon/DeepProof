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
  useChallengeHistory,
} from '../../src/hooks/useChallengeHistory'

const mocks = vi.hoisted(() => ({
  auth: {
    identity: {
      userId: 'user-a',
      deviceId: 'device-a',
      simulated: false,
    },
    isAuthenticated: true,
    sessionVersion: 1,
    sessionSignal: new AbortController().signal,
    apiClient: {},
  },
  getHistory: vi.fn(),
}))

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: () => mocks.auth,
}))

vi.mock('../../src/services/challengeHistoryApi', () => ({
  createChallengeHistoryService: () => ({
    getHistory: mocks.getHistory,
  }),
}))

function history(marker: string) {
  return {
    challenges: [{ requesterName: marker }],
  }
}

function deferred<T>() {
  let resolve!: (value: T) => void

  const promise = new Promise<T>(yes => {
    resolve = yes
  })

  return { promise, resolve }
}

describe('Challenge history session isolation', () => {
  beforeEach(() => {
    mocks.getHistory.mockReset()

    mocks.auth = {
      identity: {
        userId: 'user-a',
        deviceId: 'device-a',
        simulated: false,
      },
      isAuthenticated: true,
      sessionVersion: 1,
      sessionSignal: new AbortController().signal,
      apiClient: {},
    }
  })

  it('loads real account history', async () => {
    mocks.getHistory.mockResolvedValue(history('ACCOUNT_A'))

    const { result } = renderHook(useChallengeHistory)

    await waitFor(() => {
      expect(result.current.state).toEqual({
        status: 'success',
        data: history('ACCOUNT_A'),
      })
    })

    expect(mocks.getHistory).toHaveBeenCalledWith(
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

    const { result } = renderHook(useChallengeHistory)

    await act(async () => {
      await Promise.resolve()
    })

    expect(result.current.state.status).toBe('idle')
    expect(mocks.getHistory).not.toHaveBeenCalled()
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
    mocks.getHistory.mockResolvedValueOnce(
      history('OLD_PRIVATE_HISTORY'),
    )

    const next = deferred<ReturnType<typeof history>>()

    mocks.getHistory.mockReturnValue(next.promise)

    const { result, rerender } =
      renderHook(useChallengeHistory)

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

    mocks.getHistory
      .mockReturnValueOnce(old.promise)
      .mockReturnValueOnce(next.promise)

    const { result, rerender } =
      renderHook(useChallengeHistory)

    const oldSignal =
      mocks.getHistory.mock.calls[0]![0] as AbortSignal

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
    mocks.getHistory.mockResolvedValueOnce(
      history('OLD_HISTORY'),
    )

    const { result } = renderHook(useChallengeHistory)

    await waitFor(() => {
      expect(result.current.state.status).toBe('success')
    })

    mocks.getHistory.mockRejectedValueOnce(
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
    mocks.getHistory.mockReturnValue(
      new Promise(() => {}),
    )

    const { unmount } = renderHook(useChallengeHistory)

    const signal =
      mocks.getHistory.mock.calls[0]![0] as AbortSignal

    unmount()

    expect(signal.aborted).toBe(true)
  })
})
