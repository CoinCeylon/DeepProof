/**
 * DeepProof - Authentication Route Guard Tests
 *
 * Verifies authentication boundaries, navigation,
 * session transitions and protected state isolation.
 *
 * Mock authentication contexts are used exclusively
 * within the automated testing environment.
 */

import { useState } from 'react'

import {
  fireEvent,
  render,
  screen,
} from '@testing-library/react'

import {
  MemoryRouter,
  Route,
  Routes,
  Link,
  Outlet,
  useLocation,
} from 'react-router'

import {
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  AuthContext,
} from '../../src/context/AuthContext'

import type {
  AuthContextValue,
} from '../../src/context/AuthContext'

import type {
  AuthIdentity,
} from '../../src/types/auth'

import {
  createApiClient,
} from '../../src/services/apiClient'

import {
  ProtectedRoute,
  PublicOnlyRoute,
  RootRedirect,
} from '../../src/routes/AuthGuards'

import {
  ROUTES,
} from '../../src/routes/paths'

// 1. Authentication fixtures.

const FIRST_IDENTITY: AuthIdentity = {
  userId: 'user_alex',
  deviceId: 'device_alex_1',
  simulated: true,
}

const SECOND_IDENTITY: AuthIdentity = {
  userId: 'user_sam',
  deviceId: 'device_sam_1',
  simulated: true,
}

function createAuthContext(
  overrides: Partial<AuthContextValue> = {},
): AuthContextValue {
  return {
    identity: null,
    status: 'signed-out',
    isAuthenticated: false,
    sessionVersion: 0,
    sessionSignal: new AbortController().signal,

    apiClient: createApiClient(() => null),

    loginAccount: vi.fn(async () => {}),
    registerAccountDevice: vi.fn(async () => {
      throw new Error('Unexpected device registration')
    }),
    bindAccountDevice: vi.fn(async () => {
      throw new Error('Unexpected device binding')
    }),
    invalidateSession: vi.fn(),
    selectIdentity: vi.fn(
      async () => {},
    ),

    refreshIdentity: vi.fn(
      async () => FIRST_IDENTITY,
    ),

    signOut: vi.fn(
      async () => {},
    ),

    ...overrides,
  }
}

function authenticatedContext(
  overrides: Partial<AuthContextValue> = {},
): AuthContextValue {
  return createAuthContext({
    identity: FIRST_IDENTITY,
    status: 'authenticated',
    isAuthenticated: true,
    sessionVersion: 1,
    ...overrides,
  })
}

// 2. Test components.

function LocationProbe() {
  const location = useLocation()

  return (
    <span data-testid="current-location">
      {location.pathname}
    </span>
  )
}

function ProtectedTestPage() {
  const [value, setValue] = useState('')

  return (
    <section>
      <h1>Protected Test Page</h1>

      <label htmlFor="private-input">
        Private session value
      </label>

      <input
        id="private-input"
        value={value}
        onChange={event => {
          setValue(event.target.value)
        }}
      />
    </section>
  )
}

function ProtectedTestLayout() {
  const [value, setValue] = useState('')

  return (
    <section>
      <label htmlFor="layout-input">
        Protected layout value
      </label>

      <input
        id="layout-input"
        value={value}
        onChange={event => {
          setValue(event.target.value)
        }}
      />

      <Link to={ROUTES.REQUESTS}>
        Open requests
      </Link>

      <Outlet />
    </section>
  )
}

// 3. Test routing hierarchy.

function GuardHarness({
  auth,
  initialPath,
}: {
  auth: AuthContextValue
  initialPath: string
}) {
  return (
    <AuthContext.Provider value={auth}>
      <MemoryRouter initialEntries={[initialPath]}>

        <LocationProbe />

        <Routes>
          <Route
            path={ROUTES.ROOT}
            element={<RootRedirect />}
          />

          <Route element={<PublicOnlyRoute />}>
            <Route
              path={ROUTES.LOGIN}
              element={<h1>Login Test Page</h1>}
            />
          </Route>

          <Route element={<ProtectedRoute />}>
            <Route element={<ProtectedTestLayout />}>
              <Route
                path={ROUTES.DASHBOARD}
                element={<ProtectedTestPage />}
              />

              <Route
                path={ROUTES.REQUESTS}
                element={<h1>Requests Test Page</h1>}
              />
            </Route>
          </Route>
        </Routes>

      </MemoryRouter>
    </AuthContext.Provider>
  )
}

function setup(
  auth: AuthContextValue,
  initialPath: string = ROUTES.DASHBOARD,
) {
  const view = render(
    <GuardHarness
      auth={auth}
      initialPath={initialPath}
    />,
  )

  return {
    ...view,

    updateAuth(next: AuthContextValue) {
      view.rerender(
        <GuardHarness
          auth={next}
          initialPath={initialPath}
        />,
      )
    },
  }
}

function expectLocation(path: string) {
  expect(
    screen.getByTestId('current-location').textContent,
  ).toBe(path)
}

function privateInput() {
  return screen.getByRole('textbox', {
    name: 'Private session value',
  })
}

function enterPrivateValue() {
  fireEvent.change(privateInput(), {
    target: {
      value: 'Previous session information',
    },
  })

  expect(privateInput()).toHaveValue(
    'Previous session information',
  )
}

function expectProtectedContentHidden() {
  expect(
    screen.queryByRole('heading', {
      name: 'Protected Test Page',
    }),
  ).not.toBeInTheDocument()

  expect(
    screen.queryByRole('textbox', {
      name: 'Private session value',
    }),
  ).not.toBeInTheDocument()

  expect(
    screen.queryByRole('textbox', {
      name: 'Protected layout value',
    }),
  ).not.toBeInTheDocument()
}

// 4. Root redirection.

describe('Root authentication redirect', () => {
  it('displays the public homepage for signed-out users', () => {
    setup(createAuthContext(), ROUTES.ROOT)

    expectLocation(ROUTES.ROOT)

    expect(
      screen.getAllByRole('link').some(
        link => link.getAttribute('href') === ROUTES.LOGIN,
      ),
    ).toBe(true)

    expect(
      screen.queryByRole('heading', {
        name: 'Login Test Page',
      }),
    ).not.toBeInTheDocument()
  })

  it('redirects authenticated users to dashboard', () => {
    setup(authenticatedContext(), ROUTES.ROOT)

    expectLocation(ROUTES.DASHBOARD)

    expect(privateInput()).toBeInTheDocument()
  })
})

// 5. Public-only route protection.

describe('Public-only route guard', () => {
  it('allows signed-out users to access login', () => {
    setup(createAuthContext(), ROUTES.LOGIN)

    expectLocation(ROUTES.LOGIN)

    expect(
      screen.getByRole('heading', {
        name: 'Login Test Page',
      }),
    ).toBeInTheDocument()
  })

  it('redirects authenticated users away from login', () => {
    setup(authenticatedContext(), ROUTES.LOGIN)

    expectLocation(ROUTES.DASHBOARD)

    expect(
      screen.queryByRole('heading', {
        name: 'Login Test Page',
      }),
    ).not.toBeInTheDocument()
  })
})

// 6. Protected route conditions.

describe('Protected route guard', () => {
  it('redirects signed-out users to login', () => {
    setup(createAuthContext())

    expectLocation(ROUTES.LOGIN)

    expectProtectedContentHidden()
  })

  it('allows valid authenticated sessions', () => {
    setup(authenticatedContext())

    expectLocation(ROUTES.DASHBOARD)

    expect(privateInput()).toBeInTheDocument()
  })

  it('rejects authenticated status without identity', () => {
    setup(authenticatedContext({
      identity: null,
    }))

    expectLocation(ROUTES.LOGIN)

    expectProtectedContentHidden()
  })

  it('rejects a false authentication flag', () => {
    setup(authenticatedContext({
      isAuthenticated: false,
    }))

    expectLocation(ROUTES.LOGIN)

    expectProtectedContentHidden()
  })

  it('rejects signed-out status despite retained identity', () => {
    setup(authenticatedContext({
      status: 'signed-out',
    }))

    expectLocation(ROUTES.LOGIN)

    expectProtectedContentHidden()
  })

  it('rejects an aborted authenticated session', () => {
    const controller = new AbortController()

    controller.abort()

    setup(authenticatedContext({
      sessionSignal: controller.signal,
    }))

    expectLocation(ROUTES.LOGIN)

    expectProtectedContentHidden()
  })
})

// 7. Authentication transitions.

describe('Authentication transition protection', () => {
  const transitions = [
    ['switching', 'Establishing your session...'],
    ['signing-out', 'Signing out...'],
  ] as const

  const paths = [
    ROUTES.ROOT,
    ROUTES.LOGIN,
    ROUTES.DASHBOARD,
  ]

  const transitionCases = transitions.flatMap(
    ([status, message]) =>
      paths.map(path => ({
        status,
        message,
        path,
      })),
  )

  it.each(transitionCases)(
    'displays $status transition at $path',
    ({ status, message, path }) => {
      setup(
        authenticatedContext({ status }),
        path,
      )

      expectLocation(path)

      expect(
        screen.getByRole('status'),
      ).toHaveTextContent(message)

      expect(
        screen.getByRole('main', {
          name: 'Authentication transition',
        }),
      ).toHaveAttribute('aria-busy', 'true')

      expectProtectedContentHidden()

      expect(
        screen.queryByRole('heading', {
          name: 'Login Test Page',
        }),
      ).not.toBeInTheDocument()
    },
  )
})

// 8. Session-specific component isolation.

describe('Protected session state isolation', () => {
  it('resets protected state when the session version changes', () => {
    const initial = authenticatedContext()

    const view = setup(initial)

    enterPrivateValue()

    const previousInput = privateInput()

    view.updateAuth({
      ...initial,
      sessionVersion: 2,
      sessionSignal: new AbortController().signal,
    })

    expect(privateInput()).toHaveValue('')

    expect(privateInput()).not.toBe(previousInput)
  })

  it('resets protected state when another user authenticates', () => {
    const initial = authenticatedContext()

    const view = setup(initial)

    enterPrivateValue()

    view.updateAuth({
      ...initial,
      identity: SECOND_IDENTITY,
      sessionVersion: 2,
      sessionSignal: new AbortController().signal,
    })

    expect(privateInput()).toHaveValue('')
  })

  it('resets state when the same user changes device', () => {
    const initial = authenticatedContext()

    const view = setup(initial)

    enterPrivateValue()

    view.updateAuth({
      ...initial,
      identity: {
        ...FIRST_IDENTITY,
        deviceId: 'device_alex_2',
      },
      sessionVersion: 2,
      sessionSignal: new AbortController().signal,
    })

    expect(privateInput()).toHaveValue('')
  })

  it('resets protected layout state across sessions', () => {
    const initial = authenticatedContext()

    const view = setup(initial)

    fireEvent.change(
      screen.getByRole('textbox', {
        name: 'Protected layout value',
      }),
      {
        target: {
          value: 'Previous layout information',
        },
      },
    )

    view.updateAuth({
      ...initial,
      sessionVersion: 2,
      sessionSignal: new AbortController().signal,
    })

    expect(
      screen.getByRole('textbox', {
        name: 'Protected layout value',
      }),
    ).toHaveValue('')
  })

  it('preserves protected state within the same session', () => {
    const initial = authenticatedContext()

    const view = setup(initial)

    enterPrivateValue()

    const previousInput = privateInput()

    view.updateAuth({
      ...initial,
    })

    expect(privateInput()).toHaveValue(
      'Previous session information',
    )

    expect(privateInput()).toBe(previousInput)
  })

  it('preserves state when matching identity data is refreshed', () => {
    const initial = authenticatedContext()

    const view = setup(initial)

    enterPrivateValue()

    view.updateAuth({
      ...initial,
      identity: {
        ...FIRST_IDENTITY,
      },
    })

    expect(privateInput()).toHaveValue(
      'Previous session information',
    )
  })

  it('preserves shared layout state during normal navigation', () => {
    setup(authenticatedContext())

    const layoutInput = screen.getByRole(
      'textbox',
      {
        name: 'Protected layout value',
      },
    )

    fireEvent.change(layoutInput, {
      target: {
        value: 'Current session information',
      },
    })

    fireEvent.click(
      screen.getByRole('link', {
        name: 'Open requests',
      }),
    )

    expectLocation(ROUTES.REQUESTS)

    expect(
      screen.getByRole('heading', {
        name: 'Requests Test Page',
      }),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('textbox', {
        name: 'Protected layout value',
      }),
    ).toBe(layoutInput)

    expect(layoutInput).toHaveValue(
      'Current session information',
    )
  })

  it('removes protected state during identity switching', () => {
    const initial = authenticatedContext()

    const view = setup(initial)

    enterPrivateValue()

    view.updateAuth(createAuthContext({
      status: 'switching',
      sessionVersion: 2,
    }))

    expectProtectedContentHidden()

    expect(
      screen.getByRole('status'),
    ).toHaveTextContent(
      'Establishing your session...',
    )

    view.updateAuth(authenticatedContext({
      identity: SECOND_IDENTITY,
      sessionVersion: 3,
    }))

    expectLocation(ROUTES.DASHBOARD)

    expect(privateInput()).toHaveValue('')
  })

  it('removes protected state during sign-out', () => {
    const view = setup(authenticatedContext())

    enterPrivateValue()

    view.updateAuth(createAuthContext({
      status: 'signing-out',
      sessionVersion: 2,
    }))

    expectProtectedContentHidden()

    expect(
      screen.getByRole('status'),
    ).toHaveTextContent('Signing out...')

    view.updateAuth(createAuthContext({
      sessionVersion: 2,
    }))

    expectLocation(ROUTES.LOGIN)

    expectProtectedContentHidden()
  })

  it('removes protected content after session invalidation', () => {
    const view = setup(authenticatedContext())

    enterPrivateValue()

    view.updateAuth(createAuthContext({
      sessionVersion: 2,
    }))

    expectLocation(ROUTES.LOGIN)

    expectProtectedContentHidden()
  })

  it('removes protected content when the session is aborted', () => {
    const controller = new AbortController()

    const initial = authenticatedContext({
      sessionSignal: controller.signal,
    })

    const view = setup(initial)

    enterPrivateValue()

    controller.abort()

    view.updateAuth({
      ...initial,
    })

    expectLocation(ROUTES.LOGIN)

    expectProtectedContentHidden()
  })
})
