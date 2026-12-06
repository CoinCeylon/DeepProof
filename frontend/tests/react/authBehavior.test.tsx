import {
  act,
  renderHook,
} from '@testing-library/react'

import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import type { ReactNode } from 'react'

import {
  AuthProvider,
} from '../../src/context/AuthProvider'

import {
  useAuth,
} from '../../src/hooks/useAuth'

import type {
  SessionSelection,
} from '../../src/types/auth'

import { StrictMode } from 'react'

// 1. Shared test fixtures.

const FIRST: SessionSelection = {
  userId: 'user_alex',
  deviceId: 'device_alex_1',
}

const SECOND: SessionSelection = {
  userId: 'user_sam',
  deviceId: 'device_sam_1',
}

const FIRST_TOKEN = 'test-token-alex'
const SECOND_TOKEN = 'test-token-sam'

const START_TIME = new Date(
  '2026-12-01T08:00:00Z',
)

const fetchMock = vi.fn<typeof fetch>()

function wrapper({
  children,
}: {
  children: ReactNode
}) {
  return (
    <AuthProvider>
      {children}
    </AuthProvider>
  )
}

function setup() {
  return renderHook(
    () => useAuth(),
    { wrapper },
  )
}

function jsonResponse(
  value: unknown,
  status = 200,
): Response {
  return new Response(
    JSON.stringify(value),
    {
      status,
      headers: {
        'Content-Type': 'application/json',
      },
    },
  )
}

function sessionResponse(
  selection = FIRST,
  token = FIRST_TOKEN,
  expiresIn = 3600,
): Response {
  return jsonResponse({
    ...selection,
    simulated: true,
    accessToken: token,
    tokenType: 'Bearer',
    expiresIn,
  })
}

function identityResponse(
  selection = FIRST,
): Response {
  return jsonResponse({
    ...selection,
    simulated: true,
  })
}

function errorResponse(
  status: number,
  code: string,
): Response {
  return jsonResponse({
    detail: {
      code,
      message: 'Test service error.',
    },
  }, status)
}

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason?: unknown) => void

  const promise = new Promise<T>(
    (resolvePromise, rejectPromise) => {
      resolve = resolvePromise
      reject = rejectPromise
    },
  )

  return {
    promise,
    resolve,
    reject,
  }
}

function requestOptions(index: number): RequestInit {
  const call = fetchMock.mock.calls[index]

  if (!call) {
    throw new Error('Expected fetch call was missing.')
  }

  return call[1] ?? {}
}

function authorization(index: number): string | null {
  return new Headers(
    requestOptions(index).headers,
  ).get('Authorization')
}

function decode(value: unknown): unknown {
  return value
}

async function authenticate(
  hook: ReturnType<typeof setup>,
  selection = FIRST,
  token = FIRST_TOKEN,
  expiresIn = 3600,
) {
  fetchMock.mockResolvedValueOnce(
    sessionResponse(selection, token, expiresIn),
  )

  await act(async () => {
    await hook.result.current.selectIdentity(selection)
  })
}

function expectSignedOut(
  hook: ReturnType<typeof setup>,
) {
  expect(hook.result.current.identity).toBeNull()

  expect(hook.result.current.status).toBe(
    'signed-out',
  )

  expect(
    hook.result.current.isAuthenticated,
  ).toBe(false)
}

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
})

// 2. Identity selection.

describe('Authentication identity selection', () => {
  it('establishes an authenticated session', async () => {
    const hook = setup()

    const previousSignal =
      hook.result.current.sessionSignal

    await authenticate(hook)

    expect(hook.result.current.identity).toEqual({
      ...FIRST,
      simulated: true,
    })

    expect(hook.result.current.status).toBe(
      'authenticated',
    )

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(true)

    expect(previousSignal.aborted).toBe(true)

    expect(
      hook.result.current.sessionSignal.aborted,
    ).toBe(false)

    expect(
      hook.result.current.sessionVersion,
    ).toBeGreaterThan(0)

    expect(fetchMock.mock.calls[0]?.[0]).toBe(
      '/api/demo/session',
    )

    expect(requestOptions(0).method).toBe('POST')

    expect(authorization(0)).toBeNull()

    expect(
      JSON.parse(String(requestOptions(0).body)),
    ).toEqual(FIRST)

    expect(hook.result.current).not.toHaveProperty(
      'accessToken',
    )
  })

  it.each([
    { userId: '', deviceId: 'device_1' },
    { userId: ' ', deviceId: 'device_1' },
    { userId: 'user_1', deviceId: '' },
    { userId: 'user_1', deviceId: ' ' },
  ])('rejects invalid identity selection %j', async selection => {
    const hook = setup()

    await act(async () => {
      await expect(
        hook.result.current.selectIdentity(selection),
      ).rejects.toMatchObject({
        info: {
          status: 422,
          code: 'INVALID_IDENTITY_SELECTION',
        },
      })
    })

    expect(fetchMock).not.toHaveBeenCalled()

    expectSignedOut(hook)
  })

  it('exposes switching state during selection', async () => {
    const hook = setup()
    const pending = deferred<Response>()

    fetchMock.mockReturnValueOnce(pending.promise)

    let operation!: Promise<void>

    act(() => {
      operation =
        hook.result.current.selectIdentity(FIRST)
    })

    expect(hook.result.current.status).toBe(
      'switching',
    )

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(false)

    await act(async () => {
      pending.resolve(sessionResponse())
      await operation
    })

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(true)
  })

  it('clears local state after failed selection', async () => {
    const hook = setup()

    fetchMock.mockResolvedValueOnce(
      errorResponse(403, 'IDENTITY_FORBIDDEN'),
    )

    await act(async () => {
      await expect(
        hook.result.current.selectIdentity(FIRST),
      ).rejects.toMatchObject({
        info: {
          status: 403,
        },
      })
    })

    expectSignedOut(hook)
  })

  it('rejects a mismatched session response', async () => {
    const hook = setup()

    fetchMock.mockResolvedValueOnce(
      sessionResponse(SECOND, SECOND_TOKEN),
    )

    await act(async () => {
      await expect(
        hook.result.current.selectIdentity(FIRST),
      ).rejects.toMatchObject({
        info: {
          code: 'INVALID_RESPONSE',
        },
      })
    })

    expectSignedOut(hook)
  })
})

// 3. Identity switching and concurrent operations.

describe('Session switching and concurrency', () => {
  it('replaces the active identity and token', async () => {
    const hook = setup()

    await authenticate(hook)

    const previousSignal =
      hook.result.current.sessionSignal

    const previousVersion =
      hook.result.current.sessionVersion

    const previousClient =
      hook.result.current.apiClient

    await authenticate(
      hook,
      SECOND,
      SECOND_TOKEN,
    )

    expect(authorization(1)).toBe(
      `Bearer ${FIRST_TOKEN}`,
    )

    expect(hook.result.current.identity).toEqual({
      ...SECOND,
      simulated: true,
    })

    expect(previousSignal.aborted).toBe(true)

    expect(
      hook.result.current.sessionVersion,
    ).toBeGreaterThan(previousVersion)

    expect(
      hook.result.current.apiClient,
    ).toBe(previousClient)

    fetchMock.mockResolvedValueOnce(
      jsonResponse({ success: true }),
    )

    await act(async () => {
      await hook.result.current.apiClient.request(
        '/api/test',
        decode,
      )
    })

    expect(authorization(2)).toBe(
      `Bearer ${SECOND_TOKEN}`,
    )
  })

  it('does not restore the previous session after failed switching', async () => {
    const hook = setup()

    await authenticate(hook)

    const previousSignal =
      hook.result.current.sessionSignal

    fetchMock.mockResolvedValueOnce(
      errorResponse(403, 'SWITCH_FORBIDDEN'),
    )

    await act(async () => {
      await expect(
        hook.result.current.selectIdentity(SECOND),
      ).rejects.toMatchObject({
        info: { status: 403 },
      })
    })

    expect(previousSignal.aborted).toBe(true)

    expectSignedOut(hook)
  })

  it('rejects overlapping identity selections', async () => {
    const hook = setup()
    const pending = deferred<Response>()

    fetchMock.mockReturnValueOnce(pending.promise)

    let operation!: Promise<void>

    act(() => {
      operation =
        hook.result.current.selectIdentity(FIRST)
    })

    await act(async () => {
      await expect(
        hook.result.current.selectIdentity(SECOND),
      ).rejects.toMatchObject({
        info: {
          status: 409,
          code: 'SESSION_OPERATION_IN_PROGRESS',
        },
      })

      pending.resolve(sessionResponse())
      await operation
    })

    expect(fetchMock).toHaveBeenCalledTimes(1)

    expect(
      hook.result.current.identity?.userId,
    ).toBe(FIRST.userId)
  })

  it('rejects sign-out during identity selection', async () => {
    const hook = setup()
    const pending = deferred<Response>()

    fetchMock.mockReturnValueOnce(pending.promise)

    let operation!: Promise<void>

    act(() => {
      operation =
        hook.result.current.selectIdentity(FIRST)
    })

    await act(async () => {
      await expect(
        hook.result.current.signOut(),
      ).rejects.toMatchObject({
        info: {
          code: 'SESSION_OPERATION_IN_PROGRESS',
        },
      })

      pending.resolve(sessionResponse())
      await operation
    })

    expect(fetchMock).toHaveBeenCalledTimes(1)

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(true)
  })
})

// 4. Authenticated API requests and error handling.

describe('Session-scoped API client', () => {
  it('rejects authenticated requests without a session', async () => {
    const hook = setup()

    await expect(
      hook.result.current.apiClient.request(
        '/api/test',
        decode,
      ),
    ).rejects.toMatchObject({
      info: {
        status: 401,
        code: 'AUTHENTICATION_REQUIRED',
      },
    })

    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('attaches the active session token', async () => {
    const hook = setup()

    await authenticate(hook)

    fetchMock.mockResolvedValueOnce(
      jsonResponse({ success: true }),
    )

    const response =
      await hook.result.current.apiClient.request(
        '/api/test',
        decode,
      )

    expect(response).toEqual({ success: true })

    expect(authorization(1)).toBe(
      `Bearer ${FIRST_TOKEN}`,
    )

    expect(
      requestOptions(1).signal,
    ).toBe(hook.result.current.sessionSignal)
  })

  it('does not attach a token to public requests', async () => {
    const hook = setup()

    await authenticate(hook)

    fetchMock.mockResolvedValueOnce(
      jsonResponse({ public: true }),
    )

    await hook.result.current.apiClient.request(
      '/api/public',
      decode,
      { authenticated: false },
    )

    expect(authorization(1)).toBeNull()

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(true)
  })

  it('clears the active session on authenticated HTTP 401', async () => {
    const hook = setup()

    await authenticate(hook)

    const previousSignal =
      hook.result.current.sessionSignal

    fetchMock.mockResolvedValueOnce(
      errorResponse(401, 'INVALID_SESSION'),
    )

    await act(async () => {
      await expect(
        hook.result.current.apiClient.request(
          '/api/test',
          decode,
        ),
      ).rejects.toMatchObject({
        info: { status: 401 },
      })
    })

    expectSignedOut(hook)

    expect(previousSignal.aborted).toBe(true)
  })

  it('preserves the session on public HTTP 401', async () => {
    const hook = setup()

    await authenticate(hook)

    fetchMock.mockResolvedValueOnce(
      errorResponse(401, 'PUBLIC_REQUEST_REFUSED'),
    )

    await act(async () => {
      await expect(
        hook.result.current.apiClient.request(
          '/api/public',
          decode,
          { authenticated: false },
        ),
      ).rejects.toMatchObject({
        info: { status: 401 },
      })
    })

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(true)
  })

  it.each([403, 409, 503])(
    'preserves the active session on HTTP %i',
    async status => {
      const hook = setup()

      await authenticate(hook)

      const previousSignal =
        hook.result.current.sessionSignal

      fetchMock.mockResolvedValueOnce(
        errorResponse(status, `TEST_${status}`),
      )

      await act(async () => {
        await expect(
          hook.result.current.apiClient.request(
            '/api/test',
            decode,
          ),
        ).rejects.toMatchObject({
          info: { status },
        })
      })

      expect(
        hook.result.current.isAuthenticated,
      ).toBe(true)

      expect(previousSignal.aborted).toBe(false)
    },
  )

  it('preserves the session after a network failure', async () => {
    const hook = setup()

    await authenticate(hook)

    fetchMock.mockRejectedValueOnce(
      new TypeError('Network unavailable'),
    )

    await expect(
      hook.result.current.apiClient.request(
        '/api/test',
        decode,
      ),
    ).rejects.toMatchObject({
      info: {
        status: 0,
        code: 'NETWORK_ERROR',
      },
    })

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(true)
  })

  it('preserves caller-provided cancellation', async () => {
    const hook = setup()

    await authenticate(hook)

    const controller = new AbortController()

    controller.abort()

    await expect(
      hook.result.current.apiClient.request(
        '/api/test',
        decode,
        { signal: controller.signal },
      ),
    ).rejects.toMatchObject({
      name: 'AbortError',
    })

    expect(fetchMock).toHaveBeenCalledTimes(1)

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(true)
  })
})

// 5. Pending requests and stale responses.

describe('Session isolation and stale responses', () => {
  it.each([200, 401])(
    'rejects a stale HTTP %i response after switching',
    async status => {
      const hook = setup()

      await authenticate(hook)

      const pending = deferred<Response>()

      fetchMock.mockReturnValueOnce(pending.promise)

      const operation =
        hook.result.current.apiClient.request(
          '/api/test',
          decode,
        )

      const rejection = expect(operation)
        .rejects.toMatchObject({
          name: 'AbortError',
        })

      // Allow token retrieval to complete and fetch to start.
      await Promise.resolve()

      expect(fetchMock).toHaveBeenCalledTimes(2)

      const oldSignal = requestOptions(1).signal

      await authenticate(
        hook,
        SECOND,
        SECOND_TOKEN,
      )

      expect(oldSignal?.aborted).toBe(true)

      await act(async () => {
        pending.resolve(
          status === 200
            ? jsonResponse({ stale: true })
            : errorResponse(401, 'INVALID_SESSION'),
        )

        await rejection
      })

      expect(
        hook.result.current.identity?.userId,
      ).toBe(SECOND.userId)

      expect(
        hook.result.current.isAuthenticated,
      ).toBe(true)
    },
  )

  it('aborts pending requests when signing out', async () => {
    const hook = setup()

    await authenticate(hook)

    const pending = deferred<Response>()

    fetchMock.mockReturnValueOnce(pending.promise)

    const operation =
      hook.result.current.apiClient.request(
        '/api/test',
        decode,
      )

    const rejection = expect(operation)
      .rejects.toMatchObject({
        name: 'AbortError',
      })

    await Promise.resolve()

    expect(fetchMock).toHaveBeenCalledTimes(2)

    const signal = requestOptions(1).signal

    fetchMock.mockResolvedValueOnce(
      jsonResponse({ signedOut: true }),
    )

    await act(async () => {
      await hook.result.current.signOut()
    })

    expect(signal?.aborted).toBe(true)

    pending.resolve(
      jsonResponse({ stale: true }),
    )

    await rejection

    expectSignedOut(hook)
  })
})

// 6. Identity refresh.

describe('Authenticated identity refresh', () => {
  it('returns the matching authenticated identity', async () => {
    const hook = setup()

    await authenticate(hook)

    fetchMock.mockResolvedValueOnce(
      identityResponse(),
    )

    await act(async () => {
      await expect(
        hook.result.current.refreshIdentity(),
      ).resolves.toEqual({
        ...FIRST,
        simulated: true,
      })
    })

    expect(authorization(1)).toBe(
      `Bearer ${FIRST_TOKEN}`,
    )

    expect(requestOptions(1).method).toBe('GET')
  })

  it('clears the session on identity mismatch', async () => {
    const hook = setup()

    await authenticate(hook)

    fetchMock.mockResolvedValueOnce(
      identityResponse(SECOND),
    )

    await act(async () => {
      await expect(
        hook.result.current.refreshIdentity(),
      ).rejects.toMatchObject({
        info: {
          code: 'SESSION_IDENTITY_MISMATCH',
        },
      })
    })

    expectSignedOut(hook)
  })

  it.each([401, 403])(
    'clears the session on identity refresh HTTP %i',
    async status => {
      const hook = setup()

      await authenticate(hook)

      fetchMock.mockResolvedValueOnce(
        errorResponse(status, 'IDENTITY_REFUSED'),
      )

      await act(async () => {
        await expect(
          hook.result.current.refreshIdentity(),
        ).rejects.toMatchObject({
          info: { status },
        })
      })

      expectSignedOut(hook)
    },
  )
})

// 7. Session expiry and timer safety.

describe('Session expiry protection', () => {
  it('automatically clears an expired session', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(START_TIME)

    const hook = setup()

    await authenticate(
      hook,
      FIRST,
      FIRST_TOKEN,
      10,
    )

    const signal =
      hook.result.current.sessionSignal

    await act(async () => {
      await vi.advanceTimersByTimeAsync(9999)
    })

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(true)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1)
    })

    expectSignedOut(hook)

    expect(signal.aborted).toBe(true)
  })

  it('rejects an API response received after expiry', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(START_TIME)

    const hook = setup()

    await authenticate(
      hook,
      FIRST,
      FIRST_TOKEN,
      10,
    )

    const pending = deferred<Response>()

    fetchMock.mockReturnValueOnce(pending.promise)

    const operation =
      hook.result.current.apiClient.request(
        '/api/test',
        decode,
      )

    const rejection = expect(operation)
      .rejects.toMatchObject({
        info: {
          code: 'SESSION_EXPIRED',
        },
      })

    await Promise.resolve()

    expect(fetchMock).toHaveBeenCalledTimes(2)

    // Change the wall clock without executing expiry timers.
    vi.setSystemTime(
      START_TIME.getTime() + 10_000,
    )

    await act(async () => {
      pending.resolve(
        jsonResponse({ success: true }),
      )

      await rejection
    })

    expectSignedOut(hook)
  })

  it('rejects an identity response received after expiry', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(START_TIME)

    const hook = setup()

    await authenticate(
      hook,
      FIRST,
      FIRST_TOKEN,
      10,
    )

    const pending = deferred<Response>()

    fetchMock.mockReturnValueOnce(pending.promise)

    const operation =
      hook.result.current.refreshIdentity()

    const rejection = expect(operation)
      .rejects.toMatchObject({
        info: {
          code: 'SESSION_EXPIRED',
        },
      })

    await Promise.resolve()

    expect(fetchMock).toHaveBeenCalledTimes(2)

    vi.setSystemTime(
      START_TIME.getTime() + 10_000,
    )

    await act(async () => {
      pending.resolve(identityResponse())

      await rejection
    })

    expectSignedOut(hook)
  })

  it('handles expiry durations exceeding the maximum timeout', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(START_TIME)

    const hook = setup()

    const expirySeconds = 2_147_484

    await authenticate(
      hook,
      FIRST,
      FIRST_TOKEN,
      expirySeconds,
    )

    await act(async () => {
      await vi.advanceTimersByTimeAsync(
        2_147_483_647,
      )
    })

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(true)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(353)
    })

    expectSignedOut(hook)
  })
})

// 8. Sign-out and provider cleanup.

describe('Session revocation and cleanup', () => {
  it('revokes the server session and clears local authentication', async () => {
    const hook = setup()

    await authenticate(hook)

    const previousSignal =
      hook.result.current.sessionSignal

    fetchMock.mockResolvedValueOnce(
      jsonResponse({ signedOut: true }),
    )

    await act(async () => {
      await hook.result.current.signOut()
    })

    expect(fetchMock.mock.calls[1]?.[0]).toBe(
      '/api/demo/session',
    )

    expect(requestOptions(1).method).toBe('DELETE')

    expect(authorization(1)).toBe(
      `Bearer ${FIRST_TOKEN}`,
    )

    expect(previousSignal.aborted).toBe(true)

    expectSignedOut(hook)
  })

  it('clears local authentication even when revocation fails', async () => {
    const hook = setup()

    await authenticate(hook)

    fetchMock.mockResolvedValueOnce(
      errorResponse(503, 'SERVICE_UNAVAILABLE'),
    )

    await act(async () => {
      await expect(
        hook.result.current.signOut(),
      ).rejects.toMatchObject({
        info: { status: 503 },
      })
    })

    expectSignedOut(hook)
  })

  it('aborts pending identity selection during unmount', async () => {
    const hook = setup()

    const pending = deferred<Response>()

    fetchMock.mockReturnValueOnce(pending.promise)

    let operation!: Promise<void>

    act(() => {
      operation =
        hook.result.current.selectIdentity(FIRST)
    })

    const rejection = expect(operation)
      .rejects.toMatchObject({
        name: 'AbortError',
      })

    expect(fetchMock).toHaveBeenCalledTimes(1)

    const signal = requestOptions(0).signal

    hook.unmount()

    expect(signal?.aborted).toBe(true)

    pending.resolve(sessionResponse())

    await rejection
  })
})


 // 9. Additional authentication edge cases.

describe('Additional authentication edge cases', () => {
  // F3-A1. Caller cancellation after fetch starts.

  it.each([200, 401])(
    'rejects a cancelled in-flight HTTP %i response',
    async status => {
      const hook = setup()

      await authenticate(hook)

      const controller = new AbortController()
      const pending = deferred<Response>()

      fetchMock.mockReturnValueOnce(pending.promise)

      const sessionSignal =
        hook.result.current.sessionSignal

      const operation =
        hook.result.current.apiClient.request(
          '/api/test',
          decode,
          { signal: controller.signal },
        )

      const rejection = expect(operation)
        .rejects.toMatchObject({
          name: 'AbortError',
        })

      await Promise.resolve()

      expect(fetchMock).toHaveBeenCalledTimes(2)

      const combinedSignal = requestOptions(1).signal

      expect(combinedSignal?.aborted).toBe(false)

      controller.abort()

      expect(combinedSignal?.aborted).toBe(true)
      expect(sessionSignal.aborted).toBe(false)

      await act(async () => {
        pending.resolve(
          status === 200
            ? jsonResponse({ success: true })
            : errorResponse(401, 'INVALID_SESSION'),
        )

        await rejection
      })

      expect(
        hook.result.current.isAuthenticated,
      ).toBe(true)

      expect(
        hook.result.current.identity?.userId,
      ).toBe(FIRST.userId)
    },
  )

  // F3-A2. Stale identity refresh after switching.

  it.each([200, 401, 403])(
    'rejects a stale identity refresh HTTP %i response',
    async status => {
      const hook = setup()

      await authenticate(hook)

      const pending = deferred<Response>()

      fetchMock.mockReturnValueOnce(pending.promise)

      const operation =
        hook.result.current.refreshIdentity()

      const rejection = expect(operation)
        .rejects.toMatchObject({
          name: 'AbortError',
        })

      await Promise.resolve()

      expect(fetchMock).toHaveBeenCalledTimes(2)

      const oldSignal = requestOptions(1).signal

      await authenticate(
        hook,
        SECOND,
        SECOND_TOKEN,
      )

      expect(oldSignal?.aborted).toBe(true)

      const replacementSignal =
        hook.result.current.sessionSignal

      const replacementVersion =
        hook.result.current.sessionVersion

      await act(async () => {
        pending.resolve(
          status === 200
            ? identityResponse(FIRST)
            : errorResponse(status, 'IDENTITY_REFUSED'),
        )

        await rejection
      })

      expect(hook.result.current.identity).toEqual({
        ...SECOND,
        simulated: true,
      })

      expect(
        hook.result.current.isAuthenticated,
      ).toBe(true)

      expect(
        hook.result.current.sessionSignal,
      ).toBe(replacementSignal)

      expect(
        hook.result.current.sessionVersion,
      ).toBe(replacementVersion)

      expect(replacementSignal.aborted).toBe(false)
    },
  )

  // F3-A3. Identity selection during sign-out.

  it('rejects identity selection during sign-out', async () => {
    const hook = setup()

    await authenticate(hook)

    const pending = deferred<Response>()

    fetchMock.mockReturnValueOnce(pending.promise)

    let operation!: Promise<void>

    act(() => {
      operation = hook.result.current.signOut()
    })

    expect(hook.result.current.status).toBe(
      'signing-out',
    )

    expect(hook.result.current.identity).toBeNull()

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(false)

    await Promise.resolve()

    expect(fetchMock).toHaveBeenCalledTimes(2)

    expect(requestOptions(1).method).toBe('DELETE')

    await act(async () => {
      await expect(
        hook.result.current.selectIdentity(SECOND),
      ).rejects.toMatchObject({
        info: {
          status: 409,
          code: 'SESSION_OPERATION_IN_PROGRESS',
        },
      })

      pending.resolve(
        jsonResponse({ signedOut: true }),
      )

      await operation
    })

    expect(fetchMock).toHaveBeenCalledTimes(2)

    expectSignedOut(hook)

    // A completed sign-out must release the operation lock.

    await authenticate(
      hook,
      SECOND,
      SECOND_TOKEN,
    )

    expect(
      hook.result.current.identity?.userId,
    ).toBe(SECOND.userId)

    expect(authorization(2)).toBeNull()
  })

  // F3-A4. Previous session expiry timer isolation.

  it('does not expire a replacement session using the previous timer', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(START_TIME)

    const hook = setup()

    await authenticate(
      hook,
      FIRST,
      FIRST_TOKEN,
      10,
    )

    const oldSignal =
      hook.result.current.sessionSignal

    await act(async () => {
      await vi.advanceTimersByTimeAsync(5_000)
    })

    await authenticate(
      hook,
      SECOND,
      SECOND_TOKEN,
      20,
    )

    const replacementSignal =
      hook.result.current.sessionSignal

    expect(oldSignal.aborted).toBe(true)

    // Reach the original session's expiration time.

    await act(async () => {
      await vi.advanceTimersByTimeAsync(5_000)
    })

    expect(
      hook.result.current.identity?.userId,
    ).toBe(SECOND.userId)

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(true)

    expect(replacementSignal.aborted).toBe(false)

    // One millisecond before the replacement expires.

    await act(async () => {
      await vi.advanceTimersByTimeAsync(14_999)
    })

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(true)

    // Reach the replacement session's own expiry.

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1)
    })

    expectSignedOut(hook)

    expect(replacementSignal.aborted).toBe(true)
  })

  // F3-A5. Unsafe expiration timestamp rejection.

  it.each([
    Number.MAX_SAFE_INTEGER,
    Math.floor(Number.MAX_SAFE_INTEGER / 1000),
  ])(
    'rejects an unsafe session expiration duration of %s seconds',
    async expiresIn => {
      vi.useFakeTimers()
      vi.setSystemTime(START_TIME)

      const hook = setup()

      fetchMock.mockResolvedValueOnce(
        sessionResponse(
          FIRST,
          FIRST_TOKEN,
          expiresIn,
        ),
      )

      await act(async () => {
        await expect(
          hook.result.current.selectIdentity(FIRST),
        ).rejects.toMatchObject({
          info: {
            code: 'INVALID_RESPONSE',
          },
        })
      })

      expectSignedOut(hook)

      // A rejected session must not prevent later authentication.

      await authenticate(hook)

      expect(
        hook.result.current.isAuthenticated,
      ).toBe(true)
    },
  )

  // F3-A6. Authentication operations under StrictMode.

  it('supports the complete authentication lifecycle in StrictMode', async () => {
    const hook = renderHook(
      () => useAuth(),
      {
        wrapper: ({ children }: {
          children: ReactNode
        }) => (
          <StrictMode>
            <AuthProvider>
              {children}
            </AuthProvider>
          </StrictMode>
        ),
      },
    )

    expectSignedOut(hook)

    expect(
      hook.result.current.sessionSignal.aborted,
    ).toBe(false)

    // Establish the first session.

    await authenticate(hook)

    expect(
      hook.result.current.isAuthenticated,
    ).toBe(true)

    expect(fetchMock).toHaveBeenCalledTimes(1)

    const firstSignal =
      hook.result.current.sessionSignal

    // Execute an authenticated API request.

    fetchMock.mockResolvedValueOnce(
      jsonResponse({ success: true }),
    )

    await act(async () => {
      await expect(
        hook.result.current.apiClient.request(
          '/api/test',
          decode,
        ),
      ).resolves.toEqual({
        success: true,
      })
    })

    expect(authorization(1)).toBe(
      `Bearer ${FIRST_TOKEN}`,
    )

    // Refresh the authenticated identity.

    fetchMock.mockResolvedValueOnce(
      identityResponse(FIRST),
    )

    await act(async () => {
      await expect(
        hook.result.current.refreshIdentity(),
      ).resolves.toEqual({
        ...FIRST,
        simulated: true,
      })
    })

    expect(requestOptions(2).method).toBe('GET')

    // Switch to a replacement identity.

    await authenticate(
      hook,
      SECOND,
      SECOND_TOKEN,
    )

    expect(firstSignal.aborted).toBe(true)

    expect(
      hook.result.current.identity?.userId,
    ).toBe(SECOND.userId)

    expect(authorization(3)).toBe(
      `Bearer ${FIRST_TOKEN}`,
    )

    const replacementSignal =
      hook.result.current.sessionSignal

    // Revoke the replacement session.

    fetchMock.mockResolvedValueOnce(
      jsonResponse({ signedOut: true }),
    )

    await act(async () => {
      await hook.result.current.signOut()
    })

    expectSignedOut(hook)

    expect(replacementSignal.aborted).toBe(true)

    expect(requestOptions(4).method).toBe('DELETE')

    expect(authorization(4)).toBe(
      `Bearer ${SECOND_TOKEN}`,
    )

    // StrictMode must not duplicate these network operations.

    expect(fetchMock).toHaveBeenCalledTimes(5)

    const finalSignal =
      hook.result.current.sessionSignal

    expect(finalSignal.aborted).toBe(false)

    hook.unmount()

    expect(finalSignal.aborted).toBe(true)
  })
})
