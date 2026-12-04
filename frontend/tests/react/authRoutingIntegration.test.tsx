/**
 * DeepProof - Authentication and Routing Integration Tests
 *
 * Uses the actual authentication provider, authentication hook,
 * route guards and application router.
 *
 * Only HTTP responses are mocked.
 * Test controls are not included in the production application.
 */

import {
  StrictMode,
} from 'react'

import {
  act,
  render,
  screen,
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
  useLocation,
} from 'react-router'

import {
  AuthProvider,
} from '../../src/context/AuthProvider'

import type {
  AuthContextValue,
} from '../../src/context/AuthContext'

import {
  useAuth,
} from '../../src/hooks/useAuth'

import {
  AppRouter,
} from '../../src/routes/AppRouter'

import type {
  SessionSelection,
} from '../../src/types/auth'


// 1. Shared test fixtures.

const FIRST: SessionSelection = {
  userId: 'user_alex',
  deviceId: 'device_alex_1',
}

const SECOND: SessionSelection = {
  userId: 'user_sam',
  deviceId: 'device_sam_1',
}

const SECOND_DEVICE: SessionSelection = {
  userId: FIRST.userId,
  deviceId: 'device_alex_2',
}

const FIRST_TOKEN = 'test-token-alex'
const SECOND_TOKEN = 'test-token-sam'
const SECOND_DEVICE_TOKEN = 'test-token-alex-device-2'

const LOGIN_HEADING = 'Welcome to DeepProof'

const fetchMock = vi.fn<typeof fetch>()

const dashboardFetchMock = vi.fn<typeof fetch>()

const identityListFetchMock = vi.fn<typeof fetch>()

const unexpectedRequests: string[] = []


// 2. HTTP response fixtures.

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

  const promise = new Promise<T>(
    resolvePromise => {
      resolve = resolvePromise
    },
  )

  return {
    promise,
    resolve,
  }
}


// 3. Fetch inspection helpers.

function requestOptions(
  index: number,
): RequestInit {
  const call = fetchMock.mock.calls[index]

  if (!call) {
    throw new Error('Expected fetch call was missing.')
  }

  return call[1] ?? {}
}

function authorization(
  index: number,
): string | null {
  return new Headers(
    requestOptions(index).headers,
  ).get('Authorization')
}


function expectDashboardAuthorization(
  token: string,
) {
  const calls = dashboardFetchMock.mock.calls

  expect(calls.length).toBeGreaterThan(0)

  const latestCall = calls[calls.length - 1]

  expect(latestCall?.[0]).toBe('/api/requests')

  expect(latestCall?.[1]?.method).toBe('GET')

  expect(
    new Headers(
      latestCall?.[1]?.headers,
    ).get('Authorization'),
  ).toBe(`Bearer ${token}`)
}

function decode(value: unknown): unknown {
  return value
}


// 4. Test-only authentication observer.
//
// This component exposes the real authentication context
// to the test harness without modifying production pages.

interface AuthObserverProps {
  readonly onContext: (
    context: AuthContextValue,
  ) => void
}

function AuthObserver({
  onContext,
}: AuthObserverProps) {
  const context = useAuth()
  const location = useLocation()

  return (
    <ContextCapture
      context={context}
      onContext={onContext}
      pathname={location.pathname}
    />
  )
}

interface ContextCaptureProps {
  readonly context: AuthContextValue
  readonly onContext: (
    context: AuthContextValue,
  ) => void
  readonly pathname: string
}

function ContextCapture({
  context,
  onContext,
  pathname,
}: ContextCaptureProps) {
  return (
    <span
      ref={element => {
        if (element !== null) {
          onContext(context)
        }
      }}
      data-testid="integration-location"
    >
      {pathname}
    </span>
  )
}


// 5. Real application integration harness.

function setup(initialPath = '/') {
  let currentContext: AuthContextValue | null = null

  const captureContext = (
    context: AuthContextValue,
  ) => {
    currentContext = context
  }

  const view = render(
    <StrictMode>
      <AuthProvider>
        <MemoryRouter
          initialEntries={[initialPath]}
        >
          <AuthObserver
            onContext={captureContext}
          />

          <AppRouter />
        </MemoryRouter>
      </AuthProvider>
    </StrictMode>,
  )

  return {
    ...view,

    getAuth(): AuthContextValue {
      if (currentContext === null) {
        throw new Error(
          'Authentication context is unavailable.',
        )
      }

      return currentContext
    },
  }
}


// 6. Shared assertion helpers.

function expectLocation(pathname: string) {
  expect(
    screen.getByTestId(
      'integration-location',
    ).textContent,
  ).toBe(pathname)
}

function expectHeading(name: string) {
  expect(
    screen.getByRole('heading', {
      level: 1,
      name,
    }),
  ).toBeInTheDocument()
}

function expectHeadingAbsent(name: string) {
  expect(
    screen.queryByRole('heading', {
      level: 1,
      name,
    }),
  ).not.toBeInTheDocument()
}

function expectSignedOut(
  app: ReturnType<typeof setup>,
) {
  expect(app.getAuth().status).toBe('signed-out')
  expect(app.getAuth().identity).toBeNull()
  expect(app.getAuth().isAuthenticated).toBe(false)

  expectLocation('/login')
  expectHeading(LOGIN_HEADING)
  expectHeadingAbsent('Dashboard')
}

async function authenticate(
  app: ReturnType<typeof setup>,
  selection = FIRST,
  token = FIRST_TOKEN,
  expiresIn = 3600,
) {
  fetchMock.mockResolvedValueOnce(
    sessionResponse(
      selection,
      token,
      expiresIn,
    ),
  )

  await act(async () => {
    await app.getAuth().selectIdentity(selection)
  })
}

beforeEach(() => {
  fetchMock.mockReset()
  dashboardFetchMock.mockReset()

  identityListFetchMock.mockReset()
  unexpectedRequests.length = 0

  fetchMock.mockImplementation(async (input, init) => {
    unexpectedRequests.push(
      `${init?.method ?? 'GET'} ${String(input)}`,
    )

    throw new Error('Unexpected HTTP request.')
  })

  dashboardFetchMock.mockImplementation(async () => {
    return jsonResponse({
      requests: [],
    })
  })

  identityListFetchMock.mockImplementation(async () => {
    return jsonResponse({
      simulated: true,
      identities: [
        {
          ...FIRST,
          fullName: 'Alex',
          deviceName: 'Alex Phone',
        },
        {
          ...SECOND,
          fullName: 'Sam',
          deviceName: 'Sam Phone',
        },
        {
          ...SECOND_DEVICE,
          fullName: 'Alex',
          deviceName: 'Alex Tablet',
        },
      ],
    })
  })

  const routedFetch: typeof fetch = (input, init) => {
    const path = String(input)
    const method = init?.method ?? 'GET'

    if (
      path === '/api/demo/identities' &&
      method === 'GET'
    ) {
      return identityListFetchMock(input, init)
    }

    if (
      path === '/api/requests' &&
      method === 'GET'
    ) {
      return dashboardFetchMock(input, init)
    }

    if (
      (
        path === '/api/demo/session' &&
        ['GET', 'POST', 'DELETE'].includes(method)
      ) ||
      (
        path === '/api/test' &&
        method === 'GET'
      )
    ) {
      return fetchMock(input, init)
    }

    unexpectedRequests.push(`${method} ${path}`)

    return Promise.reject(
      new Error('Unexpected HTTP endpoint.'),
    )
  }

  vi.stubGlobal('fetch', routedFetch)
})

afterEach(() => {
  expect(unexpectedRequests).toEqual([])
})


// 7. Initial authentication and application entry.

describe('Real authentication and application entry', () => {
  it('redirects unauthenticated root access to login', () => {
    const app = setup('/')

    expectSignedOut(app)

    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('protects direct access to a protected page', () => {
    const app = setup('/requests')

    expectSignedOut(app)

    expectHeadingAbsent('My Requests')

    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('navigates to dashboard after successful authentication', async () => {
    const app = setup('/login')

    await authenticate(app)
    expectDashboardAuthorization(FIRST_TOKEN)

    expectLocation('/dashboard')
    expectHeading('Dashboard')
    expectHeadingAbsent(LOGIN_HEADING)

    expect(app.getAuth().identity).toEqual({
      ...FIRST,
      simulated: true,
    })

    expect(
      app.getAuth().isAuthenticated,
    ).toBe(true)

    expect(
      fetchMock.mock.calls[0]?.[0],
    ).toBe('/api/demo/session')

    expect(requestOptions(0).method).toBe('POST')
    expect(authorization(0)).toBeNull()

    expect(
      JSON.parse(String(requestOptions(0).body)),
    ).toEqual(FIRST)
  })

  it('displays the authentication transition while establishing a session', async () => {
    const app = setup('/login')
    const pending = deferred<Response>()

    fetchMock.mockReturnValueOnce(pending.promise)

    let operation!: Promise<void>

    act(() => {
      operation =
        app.getAuth().selectIdentity(FIRST)
    })

    expect(
      app.getAuth().status,
    ).toBe('switching')

    expect(
      screen.getByText(
        'Establishing your session...',
      ),
    ).toBeInTheDocument()

    expectHeadingAbsent(LOGIN_HEADING)
    expectHeadingAbsent('Dashboard')

    await act(async () => {
      pending.resolve(sessionResponse())
      await operation
    })

    expectLocation('/dashboard')
    expectHeading('Dashboard')
  })

  it('returns to login after authentication is refused', async () => {
    const app = setup('/login')

    fetchMock.mockResolvedValueOnce(
      errorResponse(403, 'IDENTITY_FORBIDDEN'),
    )

    await act(async () => {
      await expect(
        app.getAuth().selectIdentity(FIRST),
      ).rejects.toMatchObject({
        info: {
          status: 403,
        },
      })
    })

    expectSignedOut(app)
  })

  it('refuses a mismatched authentication response', async () => {
    const app = setup('/login')

    fetchMock.mockResolvedValueOnce(
      sessionResponse(SECOND, SECOND_TOKEN),
    )

    await act(async () => {
      await expect(
        app.getAuth().selectIdentity(FIRST),
      ).rejects.toMatchObject({
        info: {
          code: 'INVALID_RESPONSE',
        },
      })
    })

    expectSignedOut(app)
  })
})


// 8. Session switching and protected content isolation.

describe('Real session switching and route isolation', () => {
  it.each([
    {
      label: 'another user',
      selection: SECOND,
      token: SECOND_TOKEN,
    },
    {
      label: 'another registered device',
      selection: SECOND_DEVICE,
      token: SECOND_DEVICE_TOKEN,
    },
  ])(
    'removes the previous protected page when switching to $label',
    async ({ selection, token }) => {
      const app = setup('/login')

      await authenticate(app)

      const previousHeading =
        screen.getByRole('heading', {
          level: 1,
          name: 'Dashboard',
        })

      const previousSignal =
        app.getAuth().sessionSignal

      const previousVersion =
        app.getAuth().sessionVersion

      const pending = deferred<Response>()

      fetchMock.mockReturnValueOnce(
        pending.promise,
      )

      let operation!: Promise<void>

      act(() => {
        operation =
          app.getAuth().selectIdentity(selection)
      })

      expect(previousSignal.aborted).toBe(true)

      expect(
        previousHeading,
      ).not.toBeInTheDocument()

      expectHeadingAbsent('Dashboard')

      expect(
        screen.getByText(
          'Establishing your session...',
        ),
      ).toBeInTheDocument()

      await act(async () => {
        pending.resolve(
          sessionResponse(selection, token),
        )

        await operation
      })

      expectLocation('/dashboard')
      expectHeading('Dashboard')

      expect(
        app.getAuth().identity,
      ).toEqual({
        ...selection,
        simulated: true,
      })

      expect(
        app.getAuth().sessionVersion,
      ).toBeGreaterThan(previousVersion)

      expect(
        app.getAuth().sessionSignal.aborted,
      ).toBe(false)

      expect(
        screen.getByRole('heading', {
          level: 1,
          name: 'Dashboard',
        }),
      ).not.toBe(previousHeading)

      expect(authorization(1)).toBe(
        `Bearer ${FIRST_TOKEN}`,
      )

      fetchMock.mockResolvedValueOnce(
        jsonResponse({ success: true }),
      )

      await act(async () => {
        await app.getAuth().apiClient.request(
          '/api/test',
          decode,
        )
      })

      expect(authorization(2)).toBe(
        `Bearer ${token}`,
      )
      expectDashboardAuthorization(token)

      expect(fetchMock.mock.calls[1]?.[0])
  .toBe('/api/demo/session')

expect(requestOptions(1).method)
  .toBe('POST')

expect(fetchMock.mock.calls[2]?.[0])
  .toBe('/api/test')

    },
  )

  it('does not restore protected content after failed switching', async () => {
    const app = setup('/login')

    await authenticate(app)

    const previousSignal =
      app.getAuth().sessionSignal

    fetchMock.mockResolvedValueOnce(
      errorResponse(403, 'SWITCH_FORBIDDEN'),
    )

    await act(async () => {
      await expect(
        app.getAuth().selectIdentity(SECOND),
      ).rejects.toMatchObject({
        info: {
          status: 403,
        },
      })
    })

    expect(previousSignal.aborted).toBe(true)

    expectSignedOut(app)
  })

  it('preserves the protected page after a matching identity refresh', async () => {
    const app = setup('/login')

    await authenticate(app)

    const previousHeading =
      screen.getByRole('heading', {
        level: 1,
        name: 'Dashboard',
      })

    const previousVersion =
      app.getAuth().sessionVersion

    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        ...FIRST,
        simulated: true,
      }),
    )

    await act(async () => {
      await app.getAuth().refreshIdentity()
    })

    expectLocation('/dashboard')

    expect(
      app.getAuth().sessionVersion,
    ).toBe(previousVersion)

    expect(
      screen.getByRole('heading', {
        level: 1,
        name: 'Dashboard',
      }),
    ).toBe(previousHeading)
  })
})


// 9. Sign-out and session revocation.

describe('Real sign-out and protected route removal', () => {
  it('removes protected content before sign-out completes', async () => {
    const app = setup('/login')

    await authenticate(app)

    const previousSignal =
      app.getAuth().sessionSignal

    const pending = deferred<Response>()

    fetchMock.mockReturnValueOnce(
      pending.promise,
    )

    let operation!: Promise<void>

    act(() => {
      operation = app.getAuth().signOut()
    })

    expect(previousSignal.aborted).toBe(true)

    expectHeadingAbsent('Dashboard')

    expect(
      screen.getByText('Signing out...'),
    ).toBeInTheDocument()

    await act(async () => {
      pending.resolve(
        jsonResponse({ signedOut: true }),
      )

      await operation
    })

    expectSignedOut(app)

expect(fetchMock.mock.calls[1]?.[0])
  .toBe('/api/demo/session')

expect(requestOptions(1).method).toBe(
  'DELETE',
)

    expect(authorization(1)).toBe(
      `Bearer ${FIRST_TOKEN}`,
    )
  })

  it('remains signed out if server-side revocation fails', async () => {
    const app = setup('/login')

    await authenticate(app)

    fetchMock.mockResolvedValueOnce(
      errorResponse(503, 'SERVICE_UNAVAILABLE'),
    )

    await act(async () => {
      await expect(
        app.getAuth().signOut(),
      ).rejects.toMatchObject({
        info: {
          status: 503,
        },
      })
    })

    expectSignedOut(app)
  })
})


// 10. Automatic session expiry.

describe('Real session expiry and application routing', () => {
  it('redirects to login when the active session expires', async () => {
    vi.useFakeTimers()

    vi.setSystemTime(
      new Date('2026-12-01T08:00:00Z'),
    )

    const app = setup('/login')

    await authenticate(
      app,
      FIRST,
      FIRST_TOKEN,
      10,
    )

    const previousSignal =
      app.getAuth().sessionSignal

    await act(async () => {
      await vi.advanceTimersByTimeAsync(9999)
    })

    expectLocation('/dashboard')
    expectHeading('Dashboard')

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1)
    })

    expect(previousSignal.aborted).toBe(true)

    expectSignedOut(app)
  })
})


// 11. API authentication failures and route invalidation.

describe('Real API authentication failure routing', () => {
  it('redirects to login after an authenticated HTTP 401', async () => {
    const app = setup('/login')

    await authenticate(app)

    const previousSignal =
      app.getAuth().sessionSignal

    fetchMock.mockResolvedValueOnce(
      errorResponse(401, 'INVALID_SESSION'),
    )

    await act(async () => {
      await expect(
        app.getAuth().apiClient.request(
          '/api/test',
          decode,
        ),
      ).rejects.toMatchObject({
        info: {
          status: 401,
        },
      })
    })

    expect(previousSignal.aborted).toBe(true)

    expectSignedOut(app)
  })

  it.each([403, 409, 503])(
    'preserves protected navigation after HTTP %i',
    async status => {
      const app = setup('/login')

      await authenticate(app)

      const previousSignal =
        app.getAuth().sessionSignal

      fetchMock.mockResolvedValueOnce(
        errorResponse(status, `TEST_${status}`),
      )

      await act(async () => {
        await expect(
          app.getAuth().apiClient.request(
            '/api/test',
            decode,
          ),
        ).rejects.toMatchObject({
          info: {
            status,
          },
        })
      })

      expect(previousSignal.aborted).toBe(false)

      expect(
        app.getAuth().isAuthenticated,
      ).toBe(true)

      expectLocation('/dashboard')
      expectHeading('Dashboard')
    },
  )

  it('invalidates protected navigation after an identity mismatch', async () => {
    const app = setup('/login')

    await authenticate(app)

    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        ...SECOND,
        simulated: true,
      }),
    )

    await act(async () => {
      await expect(
        app.getAuth().refreshIdentity(),
      ).rejects.toMatchObject({
        info: {
          code: 'SESSION_IDENTITY_MISMATCH',
        },
      })
    })

    expectSignedOut(app)
  })
})


// 12. Stale API responses and replacement sessions.

describe('Real stale response routing protection', () => {
  it.each([200, 401])(
    'prevents a stale HTTP %i response from affecting the replacement session',
    async status => {
      const app = setup('/login')

      await authenticate(app)

      const pending = deferred<Response>()

      fetchMock.mockReturnValueOnce(
        pending.promise,
      )

      const operation =
        app.getAuth().apiClient.request(
          '/api/test',
          decode,
        )

      const rejection = expect(operation)
        .rejects.toMatchObject({
          name: 'AbortError',
        })

      // Allow token retrieval and fetch to start.

      await Promise.resolve()

      expect(fetchMock).toHaveBeenCalledTimes(2)

      const previousSignal =
        requestOptions(1).signal

      await authenticate(
        app,
        SECOND,
        SECOND_TOKEN,
      )

      expectDashboardAuthorization(SECOND_TOKEN)

      expect(previousSignal?.aborted).toBe(true)

      const replacementVersion =
        app.getAuth().sessionVersion

      const replacementHeading =
        screen.getByRole('heading', {
          level: 1,
          name: 'Dashboard',
        })

      await act(async () => {
        pending.resolve(
          status === 200
            ? jsonResponse({ stale: true })
            : errorResponse(
                401,
                'INVALID_SESSION',
              ),
        )

        await rejection
      })

      expect(
        app.getAuth().identity?.userId,
      ).toBe(SECOND.userId)

      expect(
        app.getAuth().isAuthenticated,
      ).toBe(true)

      expect(
        app.getAuth().sessionVersion,
      ).toBe(replacementVersion)

      expectLocation('/dashboard')

      expect(
        screen.getByRole('heading', {
          level: 1,
          name: 'Dashboard',
        }),
      ).toBe(replacementHeading)
    },
  )
})
