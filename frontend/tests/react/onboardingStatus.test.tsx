/**
 * DeepProof - Onboarding Status Tests
 *
 * Tests presentation and conditional actions.
 *
 * Test fixtures are not production backend states.
 */

import {
  fireEvent,
  render,
  screen,
} from '@testing-library/react'

import {
  MemoryRouter,
  Route,
  Routes,
} from 'react-router'

import {
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  OnboardingStatusPage,
} from '../../src/pages/OnboardingStatusPage'

import type {
  OnboardingPresentation,
} from '../../src/pages/OnboardingStatusPage'

// 1. Presentation fixture

const READY_PRESENTATION: OnboardingPresentation = {
  circleName: 'Test Trusted Circle',

  membership: {
    label: 'Active membership',
    description: 'Membership is active.',
    tone: 'positive',
  },

  device: {
    label: 'Circle-trusted device',
    description: 'Device trust is confirmed.',
    tone: 'positive',
  },

  credential: {
    label: 'Not provisioned',
    description: 'Corroboration is unavailable.',
    tone: 'neutral',
  },

  access: {
    label: 'Verification access available',
    description: 'Applicable workflows are available.',
    tone: 'positive',
  },

  canContinue: true,
  canRetryProvisioning: false,
}

// 2. Render helper

function renderPage(
  presentation?: OnboardingPresentation,
  onRefresh?: () => void,
  onRetryProvisioning?: () => void,
) {
  return render(
    <MemoryRouter
      initialEntries={['/onboarding/status']}
    >
      <Routes>
        <Route
          path="/onboarding/status"
          element={
            <OnboardingStatusPage
              presentation={presentation}
              onRefresh={onRefresh}
              onRetryProvisioning={onRetryProvisioning}
            />
          }
        />

        <Route
          path="/dashboard"
          element={<h1>Dashboard</h1>}
        />
      </Routes>
    </MemoryRouter>,
  )
}

// 3. Presentation and action behaviour

describe('OnboardingStatusPage', () => {
  it('displays the onboarding heading', () => {
    renderPage()

    expect(
      screen.getByRole('heading', {
        name: 'Onboarding Status',
        level: 1,
      }),
    ).toBeInTheDocument()
  })

  it('displays the wireframe progress label', () => {
    renderPage()

    expect(
      screen.getByText(
        'Step 3 of 3 · Account readiness',
      ),
    ).toBeInTheDocument()
  })

  it('displays the four required status cards', () => {
    renderPage()

    for (const heading of [
      'Membership',
      'Device',
      'Corroboration Credential',
      'Access Restrictions',
    ]) {
      expect(
        screen.getByRole('heading', {
          name: heading,
          level: 2,
        }),
      ).toBeInTheDocument()
    }
  })

  it('does not invent a trusted circle', () => {
    renderPage()

    expect(
      screen.getByText(
        'Trusted circle unavailable',
      ),
    ).toBeInTheDocument()
  })

  it('disables continuation when access is unknown', () => {
    renderPage()

    expect(
      screen.getByRole('button', {
        name: 'Continue to Dashboard',
      }),
    ).toBeDisabled()
  })

  it('displays supplied circle information', () => {
    renderPage(READY_PRESENTATION)

    expect(
      screen.getByText('Test Trusted Circle'),
    ).toBeInTheDocument()
  })

  it('keeps credential readiness separate from access', () => {
    renderPage(READY_PRESENTATION)

    expect(
      screen.getByText('Not provisioned'),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: 'Continue to Dashboard',
      }),
    ).toBeEnabled()
  })

  it('continues to the dashboard when access is permitted', () => {
    renderPage(READY_PRESENTATION)

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Continue to Dashboard',
      }),
    )

    expect(
      screen.getByRole('heading', {
        name: 'Dashboard',
      }),
    ).toBeInTheDocument()
  })

  it('does not allow continuation when access is restricted', () => {
    renderPage({
      ...READY_PRESENTATION,
      canContinue: false,
    })

    expect(
      screen.getByRole('button', {
        name: 'Continue to Dashboard',
      }),
    ).toBeDisabled()
  })

  it('disables refresh without an integrated handler', () => {
    renderPage()

    expect(
      screen.getByRole('button', {
        name: 'Refresh Status',
      }),
    ).toBeDisabled()
  })

  it('invokes the supplied refresh handler', () => {
    const refresh = vi.fn()

    renderPage(READY_PRESENTATION, refresh)

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Refresh Status',
      }),
    )

    expect(refresh).toHaveBeenCalledTimes(1)
  })

  it('does not expose retry without permission', () => {
    renderPage(
      READY_PRESENTATION,
      undefined,
      vi.fn(),
    )

    expect(
      screen.queryByRole('button', {
        name: 'Retry Provisioning',
      }),
    ).not.toBeInTheDocument()
  })

  it('does not expose retry without an integrated handler', () => {
    renderPage({
      ...READY_PRESENTATION,
      canRetryProvisioning: true,
    })

    expect(
      screen.queryByRole('button', {
        name: 'Retry Provisioning',
      }),
    ).not.toBeInTheDocument()
  })

  it('invokes retry when permitted and connected', () => {
    const retry = vi.fn()

    renderPage(
      {
        ...READY_PRESENTATION,
        canRetryProvisioning: true,
      },
      undefined,
      retry,
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Retry Provisioning',
      }),
    )

    expect(retry).toHaveBeenCalledTimes(1)
  })
})