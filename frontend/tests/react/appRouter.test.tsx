/**
 * DeepProof - Application Router Tests
 *
 * Verifies the actual application routing hierarchy,
 * protected page access, public routes, redirects,
 * dynamic route matching and authentication transitions.
 *
 * Authentication fixtures are restricted to automated
 * tests and do not introduce production simulation controls.
 */

import {
  fireEvent,
  render,
  screen,
} from '@testing-library/react'

import {
  MemoryRouter,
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
  AppRouter,
} from '../../src/routes/AppRouter'

// 1. Authentication fixtures.

const TEST_IDENTITY: AuthIdentity = {
  userId: 'user_alex',
  deviceId: 'device_alex_1',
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
    selectIdentity: vi.fn(async () => {}),

    refreshIdentity: vi.fn(
      async () => TEST_IDENTITY,
    ),

    signOut: vi.fn(async () => {}),

    ...overrides,
  }
}

function authenticatedContext(
  overrides: Partial<AuthContextValue> = {},
): AuthContextValue {
  return createAuthContext({
    identity: TEST_IDENTITY,
    status: 'authenticated',
    isAuthenticated: true,
    sessionVersion: 1,
    ...overrides,
  })
}

function createDirectReviewFixture(
  challengeId: string,
): import('../../src/types/decision').DirectReview {
  const requestId =
    'req_12345678-1234-4234-8234-123456789abc'

  return {
    requestId,
    challengeId,
    requestHash: 'a'.repeat(64),
    challengeState: 'issued',
    requestStatus: 'delivered',
    policyVersion: 1,
    isExpectedSender: true,
    expiresAt: new Date(Date.now() + 600000).toISOString(),

    requestDetails: {
      schemaVersion: '1.1',
      requestId,
      circleId: 'circle-1',
      requesterId: 'requester-1',
      expectedSenderId: TEST_IDENTITY.userId,
      channel: 'text',
      requestType: 'MONEY_TRANSFER',
      amountMinor: 485000,
      currency: 'LKR',
      recipientName: 'Example recipient',
      destinationAccount: '123456789',
      description: 'Example locked request',
      policyVersion: 1,
      createdAt: new Date().toISOString(),
    },
  }
}

/*
 * Isolate the decision workflow for routing tests.
 * The actual router, guards, adapter and presentation
 * component remain mounted.
 */
vi.mock('../../src/hooks/useDirectDecision', () => ({
  useDirectDecision: vi.fn((
    challengeId: string,
  ): ReturnType<
    typeof import('../../src/hooks/useDirectDecision').useDirectDecision
  > => ({
    status: null,
    review: createDirectReviewFixture(challengeId),
    loading: false,
    error: null,
    errorCode: null,
    submitting: false,
    result: null,
    blocked: false,
    canRespond: true,
    submit: vi.fn(async () => {}),
    reload: vi.fn(),
  })),
}))

import { useDirectDecision } from '../../src/hooks/useDirectDecision'

// 2. Independent route expectations.
//
// Literal paths are intentional. The tests should detect
// unintended changes to the public routing contract,
// rather than deriving every expectation from ROUTES.

const REQUEST_ID =
  'req_12345678-1234-4234-8234-123456789abc'

const CHALLENGE_ID =
  'ch_87654321-4321-4321-8321-cba987654321'

const LOGIN_HEADING = 'Welcome back'

const PROTECTED_PAGES = [
  {
    path: '/dashboard',
    heading: 'Dashboard',
  },
  {
    path: '/requests',
    heading: 'My Requests',
  },
  {
    path: `/requests/${REQUEST_ID}`,
    heading: 'Request Details',
  },
  {
    path: '/inbox',
    heading: 'Inbox',
  },
  {
    path: `/inbox/direct/${CHALLENGE_ID}`,
    heading: 'Review Request',
  },
  {
    path: `/inbox/corroboration/${REQUEST_ID}`,
    heading: 'Corroborator Review',
  },
  {
    path: '/circle/members',
    heading: 'Circle Management',
  },
  {
    path: '/circle/devices',
    heading: 'Circle Management',
  },
  {
    path: '/circle/rules',
    heading: 'Circle Management',
  },
  {
    path: '/receipts',
    heading: 'Receipts',
  },
  {
    path: '/receipts/verify',
    heading: 'Receipts',
  },
  {
    path: '/profile',
    heading: 'Profile and Settings',
  },
] as const

// 3. Location observation.
//
// A span avoids introducing an implicit status role
// that could conflict with AuthTransition.

function LocationProbe() {
  const location = useLocation()

  return (
    <span data-testid="current-location">
      {location.pathname}
    </span>
  )
}

// 4. Application router test harness.

function RouterHarness({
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

        <AppRouter />

      </MemoryRouter>
    </AuthContext.Provider>
  )
}

function setup(
  initialPath: string,
  auth: AuthContextValue = createAuthContext(),
) {
  const view = render(
    <RouterHarness
      auth={auth}
      initialPath={initialPath}
    />,
  )

  return {
    ...view,

    updateAuth(next: AuthContextValue) {
      view.rerender(
        <RouterHarness
          auth={next}
          initialPath={initialPath}
        />,
      )
    },
  }
}

// 5. Shared assertions.

function expectLocation(path: string) {
  expect(
    screen.getByTestId('current-location').textContent,
  ).toBe(path)
}

function expectHeading(heading: string) {
  expect(
    screen.getByRole('heading', {
      level: 1,
      name: heading,
    }),
  ).toBeInTheDocument()
}

function expectHeadingAbsent(heading: string) {
  expect(
    screen.queryByRole('heading', {
      level: 1,
      name: heading,
    }),
  ).not.toBeInTheDocument()
}

// 6. Application entry and login routing.

describe('Application entry routes', () => {
  it('renders the public homepage for signed-out users', () => {
    setup('/')

    expectLocation('/')
    expectHeading('Verify Requests Before You Act')
    expectHeadingAbsent(LOGIN_HEADING)
    expectHeadingAbsent('Dashboard')
  })

  it('redirects authenticated root access to dashboard', () => {
    setup('/', authenticatedContext())

    expectLocation('/dashboard')

    expectHeading('Dashboard')
  })

  it('allows signed-out access to login', () => {
    setup('/login')

    expectLocation('/login')

    expectHeading(LOGIN_HEADING)
  })

  it('redirects authenticated login access to dashboard', () => {
    setup('/login', authenticatedContext())

    expectLocation('/dashboard')

    expectHeading('Dashboard')

    expectHeadingAbsent(LOGIN_HEADING)
  })
})

// 7. Authenticated application page access.

describe('Authenticated application routes', () => {
  it.each(PROTECTED_PAGES)(
    'renders $heading at $path',
    ({ path, heading }) => {
      setup(path, authenticatedContext())

      expectLocation(path)

      expectHeading(heading)

      expectHeadingAbsent(LOGIN_HEADING)
    },
  )
})

// 8. Unauthenticated application page access.

describe('Unauthenticated application routes', () => {
  it.each(PROTECTED_PAGES)(
    'protects $path from signed-out access',
    ({ path, heading }) => {
      setup(path)

      expectLocation('/login')

      expectHeading(LOGIN_HEADING)

      expectHeadingAbsent(heading)
    },
  )
})

// 9. Trusted circle entry route.

describe('Trusted circle routing', () => {
  it('redirects authenticated circle access to members', () => {
    setup('/circle', authenticatedContext())

    expectLocation('/circle/members')

    expectHeading('Circle Management')
  })

  it('protects the circle entry route', () => {
    setup('/circle')

    expectLocation('/login')

    expectHeading(LOGIN_HEADING)

    expectHeadingAbsent('Circle Management')
  })
})

// 10. Dynamic route matching.
//
// These tests verify route selection only.
// Resource existence, ID validation and access control
// remain responsibilities of feature pages and APIs.

describe('Dynamic application routes', () => {
  it('matches a different request identifier', () => {
    const path =
      '/requests/req_aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee'

    setup(path, authenticatedContext())

    expectLocation(path)

    expectHeading('Request Details')
  })

  it('matches a different direct challenge identifier', () => {
    const path =
      '/inbox/direct/ch_aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee'

    setup(path, authenticatedContext())

    expectLocation(path)

    expectHeading('Review Request')

    expect(useDirectDecision).toHaveBeenCalledWith(
      path.split('/').pop(),
    )
  })

  it('matches a different corroboration request identifier', () => {
    const path =
      '/inbox/corroboration/req_aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee'

    setup(path, authenticatedContext())

    expectLocation(path)

    expectHeading('Corroborator Review')
  })

  it('does not interpret receipt verification as another page', () => {
    setup('/receipts/verify', authenticatedContext())

    expectLocation('/receipts/verify')

    expectHeading('Receipts')

    expect(screen.getByRole('navigation', { name: 'Receipt navigation' }).querySelector('button[aria-current="page"]')?.textContent).toBe('Verify Receipt')
  })

  it('rejects an incomplete direct review route', () => {
    setup('/inbox/direct', authenticatedContext())

    expectLocation('/inbox/direct')

    expectHeading('Page Not Found')

    expectHeadingAbsent('Review Request')
  })

  it('rejects an incomplete corroboration review route', () => {
    setup('/inbox/corroboration', authenticatedContext())

    expectLocation('/inbox/corroboration')

    expectHeading('Page Not Found')

    expectHeadingAbsent('Corroborator Review')
  })

  it('rejects unexpected nested request paths', () => {
    const path = `/requests/${REQUEST_ID}/unexpected`

    setup(path, authenticatedContext())

    expectLocation(path)

    expectHeading('Page Not Found')

    expectHeadingAbsent('Request Details')
  })
})

// 11. Unknown route fallback.

describe('Unknown application routes', () => {
  it('renders the fallback for signed-out users', () => {
    setup('/unknown-page')

    expectLocation('/unknown-page')

    expectHeading('Page Not Found')
  })

  it('renders the fallback for authenticated users', () => {
    setup('/unknown-page', authenticatedContext())

    expectLocation('/unknown-page')

    expectHeading('Page Not Found')
  })

  it('returns signed-out users from the fallback to the homepage', () => {
    setup('/unknown-page')

    fireEvent.click(
      screen.getByRole('link', {
        name: 'Return to DeepProof',
      }),
    )

    expectLocation('/')
    expectHeading('Verify Requests Before You Act')
    expectHeadingAbsent(LOGIN_HEADING)
    expectHeadingAbsent('Dashboard')
  })

  it('returns authenticated users from the fallback to dashboard', () => {
    setup('/unknown-page', authenticatedContext())

    fireEvent.click(
      screen.getByRole('link', {
        name: 'Return to DeepProof',
      }),
    )

    expectLocation('/dashboard')

    expectHeading('Dashboard')
  })
})

// 12. Authentication lifecycle routing.

describe('Application authentication transitions', () => {
  it('redirects to dashboard after authentication succeeds', () => {
    const view = setup('/login')

    view.updateAuth(createAuthContext({
      status: 'switching',
      sessionVersion: 1,
    }))

    expectLocation('/login')

    expectHeading(LOGIN_HEADING)
    expectHeadingAbsent('Dashboard')

    expectLocation('/login')

    view.updateAuth(authenticatedContext({
      sessionVersion: 2,
    }))

    expectLocation('/dashboard')

    expectHeading('Dashboard')
  })

  it('returns to login when authentication fails', () => {
    const view = setup('/login')

    view.updateAuth(createAuthContext({
      status: 'switching',
      sessionVersion: 1,
    }))

    expectHeading(LOGIN_HEADING)
    expectHeadingAbsent('Dashboard')

    view.updateAuth(createAuthContext({
      sessionVersion: 2,
    }))

    expectLocation('/login')

    expectHeading(LOGIN_HEADING)
  })

  it('hides request details during session switching', () => {
    const path = `/requests/${REQUEST_ID}`

    const view = setup(
      path,
      authenticatedContext(),
    )

    expectHeading('Request Details')

    view.updateAuth(createAuthContext({
      status: 'switching',
      sessionVersion: 2,
    }))

    expectLocation(path)

    expectHeadingAbsent('Request Details')

    expect(
      screen.getByRole('status'),
    ).toHaveTextContent(
      'Establishing your session...',
    )
  })

  it('hides protected content during sign-out', () => {
    const view = setup(
      '/receipts',
      authenticatedContext(),
    )

    expectHeading('Receipts')

    view.updateAuth(createAuthContext({
      status: 'signing-out',
      sessionVersion: 2,
    }))

    expectLocation('/receipts')

    expect(screen.queryByRole('region', { name: 'My Receipts' })).toBeNull()

    expect(
      screen.getByRole('status'),
    ).toHaveTextContent('Signing out...')

    view.updateAuth(createAuthContext({
      sessionVersion: 2,
    }))

    expectLocation('/login')

    expectHeading(LOGIN_HEADING)
  })

  it('redirects invalidated protected sessions to login', () => {
    const view = setup(
      '/circle/devices',
      authenticatedContext(),
    )

    expectHeading('Circle Management')

    view.updateAuth(createAuthContext({
      sessionVersion: 2,
    }))

    expectLocation('/login')

    expectHeading(LOGIN_HEADING)

    expectHeadingAbsent('Circle Management')
  })

  it('rejects protected access with an aborted session', () => {
    const controller = new AbortController()

    controller.abort()

    setup(
      '/receipts/verify',
      authenticatedContext({
        sessionSignal: controller.signal,
      }),
    )

    expectLocation('/login')

    expectHeading(LOGIN_HEADING)

    expectHeadingAbsent('Receipts')
  })
})
