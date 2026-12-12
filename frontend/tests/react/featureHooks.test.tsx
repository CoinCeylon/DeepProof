import { StrictMode } from 'react'
import type { ReactNode } from 'react'

import {
  act,
  renderHook,
  waitFor,
} from '@testing-library/react'

import {
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import { AuthContext } from '../../src/context/AuthContext'
import type {
  AuthContextValue,
} from '../../src/context/AuthContext'

import {
  ApiError,
  createApiClient,
} from '../../src/services/apiClient'

import {
  useRequestService,
} from '../../src/hooks/useRequestService'

import {
  useChallengeService,
} from '../../src/hooks/useChallengeService'

import {
  useAuthenticatedQuery,
} from '../../src/hooks/useAuthenticatedQuery'

import {
  useAuthenticatedMutation,
} from '../../src/hooks/useAuthenticatedMutation'

import {
  useServerCountdown,
} from '../../src/hooks/useServerCountdown'

import {
  isAbortError,
  isMutationOutcomeUncertain,
  toFeatureError,
} from '../../src/utils/featureErrors'

import {
  createServerClockSnapshot,
} from '../../src/utils/time'

// 1. Isolated authentication fixtures.

function createSession(version = 1) {
  const controller = new AbortController()

  const identity = {
    userId: `test_user_${version}`,
    deviceId: `test_device_${version}`,
    simulated: true as const,
  }

  const context: AuthContextValue = {
    identity,
    status: 'authenticated',
    isAuthenticated: true,
    sessionVersion: version,
    sessionSignal: controller.signal,
    apiClient: createApiClient(
      () => 'test-only-token',
    ),
    loginAccount: vi.fn(async () => {}),
    registerAccountDevice: vi.fn(async () => {
      throw new Error('Unexpected device registration')
    }),
    bindAccountDevice: vi.fn(async () => {
      throw new Error('Unexpected device binding')
    }),
    invalidateSession: vi.fn(),
    selectIdentity: vi.fn(async () => {}),
    refreshIdentity: vi.fn(async () => identity),
    signOut: vi.fn(async () => {}),
  }

  return { context, controller }
}

function createHarness(strict = false) {
  let session = createSession()

  function wrapper({
    children,
  }: {
    children: ReactNode
  }) {
    const content = (
      <AuthContext.Provider value={session.context}>
        {children}
      </AuthContext.Provider>
    )

    return strict
      ? <StrictMode>{content}</StrictMode>
      : content
  }

  return {
    wrapper,

    replaceSession() {
      session.controller.abort()

      session = createSession(
        session.context.sessionVersion + 1,
      )
    },

    signOut() {
      session.controller.abort()

      session.context = {
        ...session.context,
        identity: null,
        status: 'signed-out',
        isAuthenticated: false,
      }
    },
  }
}

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: unknown) => void

  const promise = new Promise<T>((yes, no) => {
    resolve = yes
    reject = no
  })

  return { promise, resolve, reject }
}

function networkError() {
  return new ApiError({
    status: 0,
    code: 'NETWORK_ERROR',
    message: 'Internal test detail.',
  })
}

// 2. Service hooks.

describe('Feature service hooks', () => {
  it('provides request service operations', () => {
    const { wrapper } = createHarness()

    const { result } = renderHook(
      () => useRequestService(),
      { wrapper },
    )

    expect(result.current.createRequest)
      .toBeTypeOf('function')

    expect(result.current.getMyRequests)
      .toBeTypeOf('function')

    expect(result.current.getRequestDetails)
      .toBeTypeOf('function')

    expect(result.current.getWaitingStatus)
      .toBeTypeOf('function')

    expect(result.current.requestEarlyCorroboration)
      .toBeTypeOf('function')

    expect(result.current.cancelRequest)
      .toBeTypeOf('function')
  })

  it('preserves the request service on rerender', () => {
    const { wrapper } = createHarness()

    const { result, rerender } = renderHook(
      () => useRequestService(),
      { wrapper },
    )

    const previous = result.current

    rerender()

    expect(result.current).toBe(previous)
  })

  it('provides challenge service operations', () => {
    const { wrapper } = createHarness()

    const { result } = renderHook(
      () => useChallengeService(),
      { wrapper },
    )

    expect(result.current.getInbox)
      .toBeTypeOf('function')

    expect(result.current.getChallengeDetails)
      .toBeTypeOf('function')
  })

  it('preserves the challenge service on rerender', () => {
    const { wrapper } = createHarness()

    const { result, rerender } = renderHook(
      () => useChallengeService(),
      { wrapper },
    )

    const previous = result.current

    rerender()

    expect(result.current).toBe(previous)
  })

  it('recreates services when the API client changes', () => {
    const harness = createHarness()

    const { result, rerender } = renderHook(
      () => ({
        requests: useRequestService(),
        challenges: useChallengeService(),
      }),
      { wrapper: harness.wrapper },
    )

    const previous = result.current

    harness.replaceSession()
    rerender()

    expect(result.current.requests)
      .not.toBe(previous.requests)

    expect(result.current.challenges)
      .not.toBe(previous.challenges)
  })
})

// 3. Authenticated queries.

describe('Authenticated queries', () => {
  it('starts loading and publishes successful data', async () => {
    const { wrapper } = createHarness()
    const pending = deferred<string>()

    const query = vi.fn(
      () => pending.promise,
    )

    const { result } = renderHook(
      () => useAuthenticatedQuery(query),
      { wrapper },
    )

    expect(result.current.state.status)
      .toBe('loading')

    await act(async () => {
      pending.resolve('server-data')
    })

    expect(result.current.state).toEqual({
      status: 'success',
      data: 'server-data',
    })
  })

  it('does not fetch when disabled', () => {
    const { wrapper } = createHarness()

    const query = vi.fn(async () => 'data')

    const { result } = renderHook(
      () => useAuthenticatedQuery(query, false),
      { wrapper },
    )

    expect(result.current.state.status)
      .toBe('idle')

    expect(query).not.toHaveBeenCalled()
  })

  it('does not fetch when signed out', () => {
    const harness = createHarness()

    harness.signOut()

    const query = vi.fn(async () => 'data')

    const { result } = renderHook(
      () => useAuthenticatedQuery(query),
      { wrapper: harness.wrapper },
    )

    expect(result.current.state.status)
      .toBe('idle')

    expect(query).not.toHaveBeenCalled()
  })

  it('publishes a normalised network error', async () => {
    const { wrapper } = createHarness()

    const query = vi.fn(async () => {
      throw networkError()
    })

    const { result } = renderHook(
      () => useAuthenticatedQuery(query),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.state)
        .toMatchObject({
          status: 'error',
          error: {
            code: 'NETWORK_ERROR',
          },
        })
    })

    expect(query).toHaveBeenCalledTimes(1)
  })

  it('handles an unexpected AbortError', async () => {
    const { wrapper } = createHarness()

    const query = vi.fn(async () => {
      throw new DOMException(
        'Unexpected abort',
        'AbortError',
      )
    })

    const { result } = renderHook(
      () => useAuthenticatedQuery(query),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.state.status)
        .toBe('error')
    })
  })

  it('refreshes using a new request', async () => {
    const { wrapper } = createHarness()

    const query = vi.fn<() => Promise<string>>()
      .mockResolvedValueOnce('first')
      .mockResolvedValueOnce('second')

    const { result } = renderHook(
      () => useAuthenticatedQuery(query),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.state).toEqual({
        status: 'success',
        data: 'first',
      })
    })

    await act(async () => {
      result.current.refresh()
    })

    expect(result.current.state).toEqual({
      status: 'success',
      data: 'second',
    })

    expect(query).toHaveBeenCalledTimes(2)
  })

  it('ignores an obsolete response after refresh', async () => {
    const { wrapper } = createHarness()

    const first = deferred<string>()
    const second = deferred<string>()

    const query = vi.fn<
      (signal: AbortSignal) => Promise<string>
    >()
      .mockReturnValueOnce(first.promise)
      .mockReturnValueOnce(second.promise)

    const { result } = renderHook(
      () => useAuthenticatedQuery(query),
      { wrapper },
    )

    act(() => {
      result.current.refresh()
    })

    expect(query.mock.calls[0]?.[0].aborted)
      .toBe(true)

    await act(async () => {
      second.resolve('current')
    })

    await act(async () => {
      first.resolve('obsolete')
    })

    expect(result.current.state).toEqual({
      status: 'success',
      data: 'current',
    })
  })

  it('discards cached data when reactivated', async () => {
    const { wrapper } = createHarness()

    const pending = deferred<string>()

    const query = vi.fn<() => Promise<string>>()
      .mockResolvedValueOnce('old')
      .mockReturnValueOnce(pending.promise)

    const { result, rerender } = renderHook(
      ({ enabled }) =>
        useAuthenticatedQuery(query, enabled),
      {
        wrapper,
        initialProps: { enabled: true },
      },
    )

    await waitFor(() => {
      expect(result.current.state.status)
        .toBe('success')
    })

    rerender({ enabled: false })

    expect(result.current.state.status)
      .toBe('idle')

    rerender({ enabled: true })

    expect(result.current.state.status)
      .toBe('loading')

    await act(async () => {
      pending.resolve('fresh')
    })

    expect(result.current.state).toEqual({
      status: 'success',
      data: 'fresh',
    })
  })

  it('ignores data from a replaced session', async () => {
    const harness = createHarness()

    const first = deferred<string>()
    const second = deferred<string>()

    const query = vi.fn<
      (signal: AbortSignal) => Promise<string>
    >()
      .mockReturnValueOnce(first.promise)
      .mockReturnValueOnce(second.promise)

    const { result, rerender } = renderHook(
      () => useAuthenticatedQuery(query),
      { wrapper: harness.wrapper },
    )

    harness.replaceSession()
    rerender()

    expect(query.mock.calls[0]?.[0].aborted)
      .toBe(true)

    await act(async () => {
      first.resolve('previous-user')
    })

    expect(result.current.state.status)
      .toBe('loading')

    await act(async () => {
      second.resolve('current-user')
    })

    expect(result.current.state).toEqual({
      status: 'success',
      data: 'current-user',
    })
  })

  it('aborts requests on unmount', () => {
    const { wrapper } = createHarness()

    const pending = deferred<string>()

    const query = vi.fn(
      (_signal: AbortSignal) => {
        void _signal
        return pending.promise
      },
    )

    const { unmount } = renderHook(
      () => useAuthenticatedQuery(query),
      { wrapper },
    )

    const signal = query.mock.calls[0]?.[0]

    unmount()

    expect(signal?.aborted).toBe(true)
  })

  it('handles StrictMode effect cleanup', async () => {
  const { wrapper } = createHarness()

  const query = vi.fn(
    async (_signal: AbortSignal) => {
      void _signal
      return 'data'
    },
  )

  const { result } = renderHook(
    () => useAuthenticatedQuery(query),
    {
      wrapper,
      reactStrictMode: true,
    },
  )

  await waitFor(() => {
    expect(result.current.state).toEqual({
      status: 'success',
      data: 'data',
    })
  })

  expect(query).toHaveBeenCalledTimes(2)

  expect(query.mock.calls[0]?.[0].aborted)
    .toBe(true)

  expect(query.mock.calls[1]?.[0].aborted)
    .toBe(false)
})
})

// 4. Authenticated mutations.

describe('Authenticated mutations', () => {
  it('starts idle without submitting', () => {
    const { wrapper } = createHarness()

    const mutation = vi.fn(
      async (input: string) => input,
    )

    const { result } = renderHook(
      () => useAuthenticatedMutation(mutation),
      { wrapper },
    )

    expect(result.current.state.status)
      .toBe('idle')

    expect(mutation).not.toHaveBeenCalled()
  })

  it('publishes a successful submission', async () => {
    const { wrapper } = createHarness()

    const mutation = vi.fn(
      async (input: string) => input,
    )

    const { result } = renderHook(
      () => useAuthenticatedMutation(mutation),
      { wrapper },
    )

    await act(async () => {
      expect(
        await result.current.execute('request'),
      ).toEqual({
        status: 'success',
        data: 'request',
      })
    })

    expect(result.current.state).toEqual({
      status: 'success',
      data: 'request',
    })

    expect(mutation).toHaveBeenCalledTimes(1)
  })

  it('blocks concurrent duplicate submissions', async () => {
    const { wrapper } = createHarness()

    const pending = deferred<string>()

    const mutation = vi.fn(
      (_input: string) => {
        void _input
        return pending.promise
      },
    )

    const { result } = renderHook(
      () => useAuthenticatedMutation(mutation),
      { wrapper },
    )

    await act(async () => {
      const first = result.current.execute('first')

      expect(
        await result.current.execute('duplicate'),
      ).toEqual({ status: 'ignored' })

      expect(mutation).toHaveBeenCalledTimes(1)

      pending.resolve('accepted')

      await first
    })

    expect(result.current.state.status)
      .toBe('success')
  })

  it('exposes pending state and refuses reset', async () => {
    const { wrapper } = createHarness()

    const pending = deferred<string>()

    const mutation = vi.fn(
      (_input: string) => {
        void _input
        return pending.promise
      },
    )

    const { result } = renderHook(
      () => useAuthenticatedMutation(mutation),
      { wrapper },
    )

    act(() => {
      void result.current.execute('request')
    })

    expect(result.current.state.status)
      .toBe('pending')

    expect(result.current.reset()).toBe(false)

    expect(
      result.current.acknowledgeReconciliation(),
    ).toBe(false)

    await act(async () => {
      pending.resolve('accepted')
    })
  })

  it('blocks retry after an uncertain network failure', async () => {
    const { wrapper } = createHarness()

    const mutation = vi.fn(
      async (_input: string) => {
        void _input
        throw networkError()
      },
    )

    const { result } = renderHook(
      () => useAuthenticatedMutation(mutation),
      { wrapper },
    )

    await act(async () => {
      expect(
        await result.current.execute('request'),
      ).toMatchObject({
        status: 'error',
        outcomeUncertain: true,
      })

      expect(
        await result.current.execute('retry'),
      ).toEqual({ status: 'ignored' })
    })

    expect(result.current.reset()).toBe(false)

    expect(mutation).toHaveBeenCalledTimes(1)
  })

  it('preserves uncertainty across callback changes', async () => {
    const { wrapper } = createHarness()

    const first = vi.fn(
      async (_input: string): Promise<string> => {
        void _input
        throw networkError()
      },
    )

    const second = vi.fn(
      async (input: string) => input,
    )

    const { result, rerender } = renderHook(
      ({ operation }) =>
        useAuthenticatedMutation(operation),
      {
        wrapper,
        initialProps: { operation: first },
      },
    )

    await act(async () => {
      await result.current.execute('request')
    })

    rerender({ operation: second })

    await act(async () => {
      expect(
        await result.current.execute('retry'),
      ).toEqual({ status: 'ignored' })
    })

    expect(second).not.toHaveBeenCalled()
  })

  it('preserves pending protection across callback changes', async () => {
    const { wrapper } = createHarness()

    const pending = deferred<string>()

    const first = vi.fn(
      (_input: string) => {
        void _input
        return pending.promise
      },
    )

    const second = vi.fn(
      async (input: string) => input,
    )

    const { result, rerender } = renderHook(
      ({ operation }) =>
        useAuthenticatedMutation(operation),
      {
        wrapper,
        initialProps: { operation: first },
      },
    )

    act(() => {
      void result.current.execute('first')
    })

    rerender({ operation: second })

    await act(async () => {
      expect(
        await result.current.execute('duplicate'),
      ).toEqual({ status: 'ignored' })

      pending.resolve('accepted')
    })

    expect(second).not.toHaveBeenCalled()

    expect(result.current.state).toEqual({
      status: 'success',
      data: 'accepted',
    })
  })

  it('allows another operation after explicit reconciliation', async () => {
    const { wrapper } = createHarness()

    const mutation = vi.fn<
      (input: string) => Promise<string>
    >()
      .mockRejectedValueOnce(networkError())
      .mockResolvedValueOnce('accepted')

    const { result } = renderHook(
      () => useAuthenticatedMutation(mutation),
      { wrapper },
    )

    await act(async () => {
      await result.current.execute('request')
    })

    act(() => {
      expect(
        result.current.acknowledgeReconciliation(),
      ).toBe(true)
    })

    expect(result.current.state.status)
      .toBe('idle')

    await act(async () => {
      expect(
        await result.current.execute('reconciled'),
      ).toEqual({
        status: 'success',
        data: 'accepted',
      })
    })

    expect(mutation).toHaveBeenCalledTimes(2)
  })

  it('does not mark a validation refusal as uncertain', async () => {
    const { wrapper } = createHarness()

    const mutation = vi.fn(
      async (_input: string) => {
        void _input
        throw new ApiError({
          status: 422,
          code: 'VALIDATION_ERROR',
          message: 'Invalid fields.',
        })
      },
    )

    const { result } = renderHook(
      () => useAuthenticatedMutation(mutation),
      { wrapper },
    )

    await act(async () => {
      expect(
        await result.current.execute('request'),
      ).toMatchObject({
        status: 'error',
        outcomeUncertain: false,
      })
    })
  })

  it('refuses unauthenticated submissions', async () => {
    const harness = createHarness()

    harness.signOut()

    const mutation = vi.fn(
      async (input: string) => input,
    )

    const { result } = renderHook(
      () => useAuthenticatedMutation(mutation),
      { wrapper: harness.wrapper },
    )

    await act(async () => {
      expect(
        await result.current.execute('request'),
      ).toEqual({ status: 'ignored' })
    })

    expect(mutation).not.toHaveBeenCalled()
  })

  it('aborts pending submissions on session replacement', async () => {
    const harness = createHarness()

    const pending = deferred<string>()

    const mutation = vi.fn(
      (_input: string, _signal: AbortSignal) => {
        void _input
        void _signal
        return pending.promise
      },
    )

    const { result, rerender } = renderHook(
      () => useAuthenticatedMutation(mutation),
      { wrapper: harness.wrapper },
    )

    let operation:
      ReturnType<typeof result.current.execute> | undefined

    act(() => {
      operation = result.current.execute('request')
    })

    harness.replaceSession()
    rerender()

    expect(mutation.mock.calls[0]?.[1].aborted)
      .toBe(true)

    await act(async () => {
      pending.resolve('old-session-data')

      expect(await operation)
        .toEqual({ status: 'aborted' })
    })

    expect(result.current.state.status)
      .toBe('idle')
  })

  it('aborts pending submissions on unmount', async () => {
    const { wrapper } = createHarness()

    const pending = deferred<string>()

    const mutation = vi.fn(
      (_input: string, _signal: AbortSignal) => {
        void _input
        void _signal
        return pending.promise
      },
    )

    const { result, unmount } = renderHook(
      () => useAuthenticatedMutation(mutation),
      { wrapper },
    )

    let operation:
      ReturnType<typeof result.current.execute> | undefined

    act(() => {
      operation = result.current.execute('request')
    })

    unmount()

    expect(mutation.mock.calls[0]?.[1].aborted)
      .toBe(true)

    pending.resolve('late-result')

    expect(await operation)
      .toEqual({ status: 'aborted' })
  })

  it('supports submissions under StrictMode', async () => {
    const { wrapper } = createHarness(true)

    const mutation = vi.fn(
      async (input: string) => input,
    )

    const { result } = renderHook(
      () => useAuthenticatedMutation(mutation),
      { wrapper },
    )

    await act(async () => {
      expect(
        await result.current.execute('request'),
      ).toEqual({
        status: 'success',
        data: 'request',
      })
    })

    expect(mutation).toHaveBeenCalledTimes(1)
  })
})

// 5. Server-based countdowns.

describe('Server countdown', () => {
  const serverTime = '2026-12-02T08:00:00Z'
  const expiry = '2026-12-02T08:00:10Z'

  it('shows an unavailable countdown without server data', () => {
    const { result } = renderHook(
      () => useServerCountdown(null, null),
    )

    expect(result.current).toEqual({
      remainingSeconds: null,
      formatted: '--:--',
      reachedZero: false,
    })
  })

  it('uses the supplied server clock', () => {
    vi.spyOn(performance, 'now')
      .mockReturnValue(1000)

    const snapshot = createServerClockSnapshot(
      serverTime,
      1000,
    )

    const { result } = renderHook(
      () => useServerCountdown(expiry, snapshot),
    )

    expect(result.current.remainingSeconds)
      .toBe(10)

    expect(result.current.formatted)
      .toBe('00:10')
  })

  it('updates according to elapsed monotonic time', () => {
    vi.useFakeTimers()

    const clock = vi.spyOn(performance, 'now')
      .mockReturnValue(1000)

    const snapshot = createServerClockSnapshot(
      serverTime,
      1000,
    )

    const { result } = renderHook(
      () => useServerCountdown(expiry, snapshot),
    )

    clock.mockReturnValue(4000)

    act(() => {
      vi.advanceTimersByTime(3000)
    })

    expect(result.current.remainingSeconds)
      .toBe(7)
  })

  it('clamps expired countdowns to zero', () => {
    vi.spyOn(performance, 'now')
      .mockReturnValue(20000)

    const snapshot = createServerClockSnapshot(
      serverTime,
      1000,
    )

    const { result } = renderHook(
      () => useServerCountdown(expiry, snapshot),
    )

    expect(result.current.remainingSeconds)
      .toBe(0)

    expect(result.current.reachedZero)
      .toBe(true)

    expect(result.current.formatted)
      .toBe('00:00')
  })

  it('accepts a replacement server snapshot', () => {
    vi.spyOn(performance, 'now')
      .mockReturnValue(1000)

    const first = createServerClockSnapshot(
      serverTime,
      1000,
    )

    const second = createServerClockSnapshot(
      '2026-12-02T08:00:05Z',
      1000,
    )

    const { result, rerender } = renderHook(
      ({ snapshot }) =>
        useServerCountdown(expiry, snapshot),
      { initialProps: { snapshot: first } },
    )

    expect(result.current.remainingSeconds)
      .toBe(10)

    rerender({ snapshot: second })

    expect(result.current.remainingSeconds)
      .toBe(5)
  })

  it('cleans up its interval on unmount', () => {
    vi.useFakeTimers()

    const snapshot = createServerClockSnapshot(
      serverTime,
    )

    const { unmount } = renderHook(
      () => useServerCountdown(expiry, snapshot),
    )

    expect(vi.getTimerCount()).toBe(1)

    unmount()

    expect(vi.getTimerCount()).toBe(0)
  })
})

// 6. Feature error utilities.

describe('Feature errors', () => {
  it('recognises AbortError', () => {
    expect(
      isAbortError(
        new DOMException('Aborted', 'AbortError'),
      ),
    ).toBe(true)

    expect(isAbortError(new Error('Other')))
      .toBe(false)
  })

  it('normalises network errors', () => {
    expect(toFeatureError(networkError()))
      .toEqual({
        status: 0,
        code: 'NETWORK_ERROR',
        message:
          'Unable to reach the service. Check your connection.',
      })
  })

  it('suppresses internal server error messages', () => {
    const error = toFeatureError(
      new ApiError({
        status: 500,
        code: 'INTERNAL_ERROR',
        message: 'Sensitive internal detail.',
      }),
    )

    expect(error.message)
      .toBe('The service is temporarily unavailable.')
  })

  it('preserves application validation errors', () => {
    const info = {
      status: 422,
      code: 'VALIDATION_ERROR',
      message: 'Invalid fields.',
      fieldErrors: {
        description: ['Required.'],
      },
    }

    expect(toFeatureError(new ApiError(info)))
      .toEqual(info)
  })

  it('normalises authentication errors', () => {
    const error = toFeatureError(
      new ApiError({
        status: 401,
        code: 'INVALID_SESSION',
        message: 'Session expired.',
      }),
    )

    expect(error.message)
      .toBe(
        'Your session is unavailable. Please sign in again.',
      )
  })

  it('suppresses unexpected exception details', () => {
    expect(
      toFeatureError(new Error('Private detail')),
    ).toEqual({
      status: 0,
      code: 'UNEXPECTED_ERROR',
      message: 'Something went wrong. Please try again.',
    })
  })

  it.each([
    [0, 'NETWORK_ERROR'],
    [500, 'INTERNAL_ERROR'],
    [503, 'SERVICE_UNAVAILABLE'],
    [200, 'INVALID_RESPONSE'],
    [201, 'UNEXPECTED_STATUS'],
  ])(
    'marks HTTP %i / %s as uncertain',
    (status, code) => {
      expect(
        isMutationOutcomeUncertain({
          status,
          code,
          message: 'Test error.',
        }),
      ).toBe(true)
    },
  )

  it.each([
    [400, 'BAD_REQUEST'],
    [401, 'INVALID_SESSION'],
    [403, 'FORBIDDEN'],
    [409, 'LIFECYCLE_CONFLICT'],
    [422, 'VALIDATION_ERROR'],
  ])(
    'does not classify HTTP %i / %s as uncertain',
    (status, code) => {
      expect(
        isMutationOutcomeUncertain({
          status,
          code,
          message: 'Test error.',
        }),
      ).toBe(false)
    },
  )
})
