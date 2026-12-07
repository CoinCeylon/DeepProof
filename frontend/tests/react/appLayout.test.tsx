/**
 * DeepProof - Shared Application Layout Tests
 *
 * Tests the actual protected application layout,
 * navigation, accessibility and session isolation.
 *
 * Authentication fixtures exist only within tests.
 */

import {
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react'

import {
  MemoryRouter,
  useLocation,
  useNavigate,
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

// 2. Independent navigation expectations.

const PRIMARY_DESTINATIONS = [
  {
    label: 'Dashboard',
    path: '/dashboard',
    heading: 'Dashboard',
  },
  {
    label: 'My Requests',
    path: '/requests',
    heading: 'My Requests',
  },
  {
    label: 'Inbox',
    path: '/inbox',
    heading: 'Inbox',
  },
  {
    label: 'Circle',
    path: '/circle/members',
    heading: 'Circle Members',
  },
  {
    label: 'Receipts',
    path: '/receipts',
    heading: 'My Receipts',
  },
  {
    label: 'Profile',
    path: '/profile',
    heading: 'Profile and Settings',
  },
] as const

const NESTED_DESTINATIONS = [
  {
    path: '/requests/req_test',
    label: 'My Requests',
  },
  {
    path: '/inbox/direct/ch_test',
    label: 'Inbox',
  },
  {
    path: '/inbox/corroboration/req_test',
    label: 'Inbox',
  },
  {
    path: '/circle/devices',
    label: 'Circle',
  },
  {
    path: '/circle/rules',
    label: 'Circle',
  },
  {
    path: '/receipts/verify',
    label: 'Receipts',
  },
] as const

// 3. Test-only navigation controls.

function NavigationProbe() {
  const location = useLocation()
  const navigate = useNavigate()

  return (
    <div>
      <span data-testid="current-location">
        {location.pathname}
      </span>

      <button
        type="button"
        onClick={() => navigate('/requests')}
      >
        Test navigate
      </button>

      <button
        type="button"
        onClick={() => navigate(-1)}
      >
        Test back
      </button>

      <button
        type="button"
        onClick={() => navigate(1)}
      >
        Test forward
      </button>
    </div>
  )
}

// 4. Application test harness.

function LayoutHarness({
  auth,
  initialPath,
}: {
  auth: AuthContextValue
  initialPath: string
}) {
  return (
    <AuthContext.Provider value={auth}>
      <MemoryRouter initialEntries={[initialPath]}>
        <NavigationProbe />
        <AppRouter />
      </MemoryRouter>
    </AuthContext.Provider>
  )
}

function setup(
  initialPath = '/dashboard',
  auth = authenticatedContext(),
) {
  const view = render(
    <LayoutHarness
      auth={auth}
      initialPath={initialPath}
    />,
  )

  return {
    ...view,

    updateAuth(next: AuthContextValue) {
      view.rerender(
        <LayoutHarness
          auth={next}
          initialPath={initialPath}
        />,
      )
    },
  }
}

// 5. Shared assertions.

function primaryNavigation() {
  return screen.getByRole('navigation', {
    name: 'Primary navigation',
    hidden: true,
  })
}

function navigationLink(label: string) {
  if (label === 'Profile') {
    return screen.getByRole('link', {
      name: 'Open profile and settings',
    })
  }

  return within(primaryNavigation()).getByRole(
    'link',
    {
      name: label,
      hidden: true,
    },
  )
}

function menuToggle() {
  const button = document.querySelector<HTMLButtonElement>(
    '.app-menu-toggle',
  )

  if (!button) {
    throw new Error('Navigation toggle is missing.')
  }

  return button
}

function navigationContainer() {
  const container = document.getElementById(
    'app-navigation-container',
  )

  if (!container) {
    throw new Error('Navigation container is missing.')
  }

  return container
}

function expectLocation(path: string) {
  expect(
    screen.getByTestId('current-location').textContent,
  ).toBe(path)
}

function expectActiveNavigation(label: string) {
  const activeLink = navigationLink(label)

  expect(activeLink).toHaveAttribute(
    'aria-current',
    'page',
  )

  expect(activeLink).toHaveClass(
    label === 'Profile'
      ? 'app-profile-active'
      : 'app-nav-link-active',
  )

  const activeLinks = within(
    screen.getByRole('banner'),
  )
    .getAllByRole('link', { hidden: true })
    .filter(
      (link) =>
        link.getAttribute('aria-current') === 'page',
    )

  expect(activeLinks).toHaveLength(1)
}

function expectMenuOpen() {
  expect(menuToggle()).toHaveAttribute(
    'aria-expanded',
    'true',
  )

  expect(menuToggle()).toHaveAttribute(
    'aria-label',
    'Close navigation',
  )

  expect(navigationContainer()).toHaveClass(
    'app-navigation-open',
  )
}

function expectMenuClosed() {
  expect(menuToggle()).toHaveAttribute(
    'aria-expanded',
    'false',
  )

  expect(menuToggle()).toHaveAttribute(
    'aria-label',
    'Open navigation',
  )

  expect(navigationContainer()).not.toHaveClass(
    'app-navigation-open',
  )
}

function expectLayoutAbsent() {
  expect(
    document.querySelector('.app-shell'),
  ).not.toBeInTheDocument()

  expect(
    screen.queryByRole('navigation', {
      name: 'Primary navigation',
      hidden: true,
    }),
  ).not.toBeInTheDocument()

  expect(
    screen.queryByRole('banner'),
  ).not.toBeInTheDocument()
}

// 6. Shared layout rendering - 5 tests.

describe('Shared application layout', () => {
  it('renders the DeepProof brand', () => {
    setup()

    expect(
      screen.getByRole('link', {
        name: 'DeepProof',
        hidden: true,
      }),
    ).toHaveAttribute('href', '/dashboard')
  })

  it('renders the application header landmark', () => {
    setup()

    expect(
      screen.getByRole('banner'),
    ).toBeInTheDocument()
  })

  it('renders five primary navigation links', () => {
    setup()

    const links = within(
      primaryNavigation(),
    ).getAllByRole('link', {
      hidden: true,
    })

    expect(links).toHaveLength(5)

    expect(
      links.map((link) => link.textContent?.trim()),
    ).toEqual([
      'Dashboard',
      'My Requests',
      'Inbox',
      'Circle',
      'Receipts',
    ])
  })

  it('renders the protected page inside main content', () => {
    setup('/requests')

    const main = screen.getByRole('main')

    expect(main).toHaveAttribute(
      'id',
      'app-main-content',
    )

    expect(
      within(main).getByRole('heading', {
        level: 1,
        name: 'My Requests',
      }),
    ).toBeInTheDocument()
  })

  it('renders a skip-to-content link', () => {
    setup()

    expect(
      screen.getByRole('link', {
        name: 'Skip to main content',
      }),
    ).toHaveAttribute(
      'href',
      '#app-main-content',
    )
  })
})

// 7. Primary navigation - 6 tests.

describe('Primary navigation destinations', () => {
  it.each(PRIMARY_DESTINATIONS)(
    'navigates to $label',
    ({ label, path, heading }) => {
      setup(
        label === 'Dashboard'
          ? '/requests'
          : '/dashboard',
      )

      fireEvent.click(navigationLink(label))

      expectLocation(path)

      expect(
        within(
          screen.getByRole('main'),
        ).getByRole('heading', {
          level: 1,
          name: heading,
        }),
      ).toBeInTheDocument()

      expectActiveNavigation(label)
    },
  )
})

// 8. Nested route active indicators - 6 tests.

describe('Nested route navigation indicators', () => {
  it.each(NESTED_DESTINATIONS)(
    'keeps $label active at $path',
    ({ path, label }) => {
      setup(path)

      expectLocation(path)

      expectActiveNavigation(label)

      expect(
        within(
          screen.getByRole('banner'),
        ).getByText(label),
      ).toBeInTheDocument()
    },
  )
})

// 9. Header navigation - 3 tests.

describe('Application header navigation', () => {
  it('indicates the current navigation section', () => {
    setup('/requests')

    expectActiveNavigation('My Requests')
  })

  it('updates the header after navigation', () => {
    setup()

    fireEvent.click(navigationLink('Inbox'))

    const header = within(
      screen.getByRole('banner'),
    )

    expect(
      header.getByText('Inbox'),
    ).toBeInTheDocument()

    expect(
      header.getByRole('link', {
        name: 'Dashboard',
      }),
    ).not.toHaveAttribute('aria-current')

    expectActiveNavigation('Inbox')
  })

  it('opens profile from the account link', () => {
    setup()

    fireEvent.click(
      screen.getByRole('link', {
        name: 'Open profile and settings',
      }),
    )

    expectLocation('/profile')

    expectActiveNavigation('Profile')

    expect(
      screen.getByRole('heading', {
        level: 1,
        name: 'Profile and Settings',
      }),
    ).toBeInTheDocument()
  })
})

// 10. Mobile navigation state - 6 tests.
//
// These tests validate component state and DOM
// attributes, not actual CSS viewport behaviour.

describe('Mobile navigation state', () => {
  it('starts with navigation closed', () => {
    setup()

    expectMenuClosed()

    expect(menuToggle()).toHaveAttribute(
      'aria-controls',
      navigationContainer().id,
    )
  })

  it('opens navigation using the toggle', () => {
    setup()

    fireEvent.click(menuToggle())

    expectMenuOpen()
  })

  it('closes navigation using the toggle', () => {
    setup()

    fireEvent.click(menuToggle())
    fireEvent.click(menuToggle())

    expectMenuClosed()
  })

  it('closes navigation after selecting a destination', () => {
    setup()

    fireEvent.click(menuToggle())

    expectMenuOpen()

    fireEvent.click(
      navigationLink('My Requests'),
    )

    expectLocation('/requests')

    expectMenuClosed()
  })

  it('closes navigation after external route changes', () => {
    setup()

    fireEvent.click(menuToggle())

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Test navigate',
      }),
    )

    expectLocation('/requests')

    expectMenuClosed()
  })

  it('does not restore stale menu state on Back or Forward', () => {
    setup()

    fireEvent.click(menuToggle())

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Test navigate',
      }),
    )

    expectMenuClosed()

    fireEvent.click(menuToggle())

    expectMenuOpen()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Test back',
      }),
    )

    expectLocation('/dashboard')

    expectMenuClosed()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Test forward',
      }),
    )

    expectLocation('/requests')

    expectMenuClosed()
  })
})

// 11. Keyboard accessibility - 3 tests.

describe('Layout keyboard accessibility', () => {
  it('closes navigation when Escape is pressed', () => {
    setup()

    fireEvent.click(menuToggle())

    expectMenuOpen()

    fireEvent.keyDown(
      navigationContainer(),
      { key: 'Escape' },
    )

    expectMenuClosed()
  })

  it('restores focus to the menu toggle after Escape', () => {
    setup()

    fireEvent.click(menuToggle())

    fireEvent.keyDown(
      navigationLink('Inbox'),
      { key: 'Escape' },
    )

    expectMenuClosed()

    expect(menuToggle()).toHaveFocus()
  })

  it('moves focus to main content using the skip link', () => {
    setup()

    fireEvent.click(menuToggle())

    fireEvent.click(
      screen.getByRole('link', {
        name: 'Skip to main content',
      }),
    )

    expectMenuClosed()

    expect(
      screen.getByRole('main'),
    ).toHaveFocus()

    expectLocation('/dashboard')
  })
})

// 12. Authentication and session isolation - 5 tests.

describe('Protected layout session isolation', () => {
  it('does not expose the layout to signed-out users', () => {
    setup(
      '/dashboard',
      createAuthContext(),
    )

    expectLocation('/login')

    expectLayoutAbsent()
  })

  it('removes the layout during session switching', () => {
    const view = setup()

    fireEvent.click(menuToggle())

    view.updateAuth(
      createAuthContext({
        status: 'switching',
        sessionVersion: 2,
      }),
    )

    expectLayoutAbsent()

    expect(
      screen.getByRole('status'),
    ).toHaveTextContent(
      'Establishing your session...',
    )
  })

  it('removes the layout during sign-out', () => {
    const view = setup()

    fireEvent.click(menuToggle())

    view.updateAuth(
      createAuthContext({
        status: 'signing-out',
        sessionVersion: 2,
      }),
    )

    expectLayoutAbsent()

    expect(
      screen.getByRole('status'),
    ).toHaveTextContent('Signing out...')

    view.updateAuth(
      createAuthContext({
        sessionVersion: 2,
      }),
    )

    expectLocation('/login')

    expectLayoutAbsent()
  })

  it('resets layout state when the session version changes', () => {
    const view = setup()

    const originalLayout =
      document.querySelector('.app-shell')

    expect(originalLayout).toBeInTheDocument()

    fireEvent.click(menuToggle())

    expectMenuOpen()

    view.updateAuth(
      authenticatedContext({
        sessionVersion: 2,
      }),
    )

    const replacementLayout =
      document.querySelector('.app-shell')

    expect(replacementLayout).toBeInTheDocument()

    expect(replacementLayout).not.toBe(
      originalLayout,
    )

    expect(originalLayout).not.toBeInTheDocument()

    expectMenuClosed()
  })

  it('removes the layout when the session is aborted', () => {
    const controller = new AbortController()

    const auth = authenticatedContext({
      sessionSignal: controller.signal,
    })

    const view = setup('/dashboard', auth)

    fireEvent.click(menuToggle())

    controller.abort()

    view.updateAuth({ ...auth })

    expectLocation('/login')

    expectLayoutAbsent()
  })
})


describe('Wireframe-aligned layout', () => {
  it('places the DeepProof logo inside the header', () => {
    setup()

    const header = screen.getByRole('banner')

    const brand = within(header).getByRole('link', {
      name: 'DeepProof',
    })

    expect(brand).toHaveAttribute('href', '/dashboard')

    const image = brand.querySelector('img')

    expect(image).toBeInTheDocument()
    expect(image).toHaveAttribute('alt', '')
    expect(image).toHaveAttribute('src')
  })

  it('renders navigation inside the header', () => {
    setup()

    expect(
      screen.getByRole('banner'),
    ).toContainElement(primaryNavigation())
  })

  it('does not render the superseded sidebar', () => {
    setup()

    expect(
      document.querySelector('.app-sidebar'),
    ).not.toBeInTheDocument()

    expect(
      document.getElementById('app-sidebar-container'),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByText('Workspace', { exact: true }),
    ).not.toBeInTheDocument()
  })

  it('renders the shared footer', () => {
  setup()

  const footer =
    screen.getByRole('contentinfo')

  expect(footer).toHaveTextContent(
    'Trust beyond appearances.',
  )

  expect(
    within(footer).getByRole('button', {
      name: 'Privacy',
    }),
  ).toBeInTheDocument()

  expect(
    within(footer).getByRole('button', {
      name: 'Terms',
    }),
  ).toBeInTheDocument()

  expect(footer).toHaveTextContent(
    'All rights reserved.',
  )
})
  it('renders exactly one profile destination', () => {
    setup()

    const links = within(
      screen.getByRole('banner'),
    ).getAllByRole('link', { hidden: true })

    expect(
      links.filter(
        (link) => link.getAttribute('href') === '/profile',
      ),
    ).toHaveLength(1)
  })

  it.each([
    ['/DASHBOARD', 'Dashboard'],
    ['/dashboard/', 'Dashboard'],
    ['/REQUESTS', 'My Requests'],
    ['/requests/', 'My Requests'],
    ['/CIRCLE/DEVICES', 'Circle'],
    ['/receipts/verify/', 'Receipts'],
    ['/PROFILE/', 'Profile'],
  ])('matches navigation at %s', (path, label) => {
    setup(path)

    expectActiveNavigation(label)
  })

  it('closes navigation when the brand is selected', () => {
    setup('/requests')

    fireEvent.click(menuToggle())

    fireEvent.click(
      screen.getByRole('link', { name: 'DeepProof' }),
    )

    expectLocation('/dashboard')
    expectMenuClosed()
  })

  it('closes navigation when profile is selected', () => {
    setup()

    fireEvent.click(menuToggle())
    fireEvent.click(navigationLink('Profile'))

    expectLocation('/profile')
    expectMenuClosed()
  })

  it('does not handle Escape outside the header', () => {
    setup()

    fireEvent.click(menuToggle())

    fireEvent.keyDown(screen.getByRole('main'), {
      key: 'Escape',
    })

    expectMenuOpen()
  })
})
