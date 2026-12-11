import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import {
  MemoryRouter,
  Route,
  Routes,
  useLocation,
} from 'react-router'

import { MyRequestsContent } from '../../src/pages/MyRequestsPage'
import { mockDashboardResponse } from '../../src/mocks/dashboardMockData'
import {
  mockRequestCircles,
  mockSendersByCircle,
  mockRequestValidationConfig,
} from '../../src/mocks/requestCreationMockData'

const REQUEST_ID =
  'req_12345678-1234-4234-8234-123456789abc'

const refresh = vi.fn()

vi.mock(
  '../../src/components/requests/ConnectedRequestCreation',
  () => ({
    ConnectedRequestCreation: ({
      onClose,
      onCreated,
      onUncertain,
    }: {
      onClose: () => void
      onCreated: (requestId: string) => void
      onUncertain: () => void
    }) => (
      <section aria-label="Connected creation test boundary">
        <button onClick={onClose}>
          Close connected form
        </button>

        <button
          onClick={() =>
            onCreated(
              'req_12345678-1234-4234-8234-123456789abc',
            )
          }
        >
          Complete connected creation
        </button>

        <button onClick={onUncertain}>
          Simulate uncertain submission
        </button>
      </section>
    ),
  }),
)

vi.mock(
  '../../src/components/requests/RequestCreationWorkflow',
  () => ({
    RequestCreationWorkflow: () => (
      <section aria-label="Preview creation test boundary" />
    ),
  }),
)

function LocationProbe() {
  const location = useLocation()

  return (
    <output data-testid="current-location">
      {location.pathname + location.search}
    </output>
  )
}

function currentLocation() {
  return screen.getByTestId('current-location').textContent
}

function renderPage(
  entry = '/requests',
  connected = true,
  previewOptions = false,
) {
  return render(
    <MemoryRouter initialEntries={[entry]}>
      <LocationProbe />

      <Routes>
        <Route
          path="/requests"
          element={
            <MyRequestsContent
              state={{
                status: 'success',
                data: mockDashboardResponse,
              }}
              refresh={refresh}
              connectedCreation={connected}
              {...(previewOptions
                ? {
                    creationOptions: {
                      circles: mockRequestCircles,
                      sendersByCircle: mockSendersByCircle,
                      config: mockRequestValidationConfig,
                    },
                  }
                : {})}
            />
          }
        />

        <Route
          path="/requests/:requestId"
          element={<h1>Request details destination</h1>}
        />
      </Routes>
    </MemoryRouter>,
  )
}

function connectedForm() {
  return screen.queryByRole('region', {
    name: 'Connected creation test boundary',
  })
}

function previewForm() {
  return screen.queryByRole('region', {
    name: 'Preview creation test boundary',
  })
}

function openForm() {
  fireEvent.click(
    screen.getByRole('button', {
      name: 'Check a Request',
    }),
  )
}

beforeEach(() => {
  refresh.mockClear()
})

afterEach(() => {
  cleanup()
})

describe('My Requests connected creation integration', () => {
  it('does not open a creation form initially', () => {
    renderPage()

    expect(connectedForm()).toBeNull()
    expect(previewForm()).toBeNull()
    expect(refresh).not.toHaveBeenCalled()
  })

  it('opens the shared connected form from the button', () => {
    renderPage()
    openForm()

    expect(connectedForm()).not.toBeNull()
    expect(previewForm()).toBeNull()
    expect(currentLocation()).toContain('create=true')
  })

  it('supports direct navigation to the creation URL', () => {
    renderPage('/requests?create=true')

    expect(connectedForm()).not.toBeNull()
    expect(previewForm()).toBeNull()
  })

  it('does not display the old unavailable placeholder', () => {
    renderPage('/requests?create=true')

    expect(
      screen.queryByText(
        /request creation form is not available yet/i,
      ),
    ).toBeNull()
  })

  it('closes without refreshing or changing the request list', () => {
    renderPage()
    openForm()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Close connected form',
      }),
    )

    expect(connectedForm()).toBeNull()
    expect(currentLocation()).toBe('/requests')
    expect(refresh).not.toHaveBeenCalled()
  })

  it('preserves the selected lifecycle filter when opening', () => {
    renderPage('/requests?status=pending')
    openForm()

    const params = new URLSearchParams(
      currentLocation()?.split('?')[1],
    )

    expect(params.get('status')).toBe('pending')
    expect(params.get('create')).toBe('true')
  })

  it('preserves the selected lifecycle filter when closing', () => {
    renderPage('/requests?status=completed&create=true')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Close connected form',
      }),
    )

    expect(currentLocation()).toBe(
      '/requests?status=completed',
    )
    expect(connectedForm()).toBeNull()
  })

  it('refreshes and navigates using the full canonical request ID', () => {
    renderPage('/requests?create=true')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Complete connected creation',
      }),
    )

    expect(refresh).toHaveBeenCalledTimes(1)

    expect(currentLocation()).toBe(
      `/requests/${REQUEST_ID}`,
    )

    expect(
      screen.getByRole('heading', {
        name: 'Request details destination',
      }),
    ).not.toBeNull()

    expect(connectedForm()).toBeNull()
  })

  it('closes and reconciles the list after uncertain submission', () => {
    renderPage('/requests?create=true')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Simulate uncertain submission',
      }),
    )

    expect(refresh).toHaveBeenCalledTimes(1)
    expect(currentLocation()).toBe('/requests')
    expect(connectedForm()).toBeNull()
  })

  it('preserves filters during uncertain submission reconciliation', () => {
    renderPage('/requests?status=pending&create=true')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Simulate uncertain submission',
      }),
    )

    expect(refresh).toHaveBeenCalledTimes(1)
    expect(currentLocation()).toBe(
      '/requests?status=pending',
    )
  })

  it('allows the form to reopen after cancellation', () => {
    renderPage()
    openForm()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Close connected form',
      }),
    )

    openForm()

    expect(connectedForm()).not.toBeNull()
    expect(refresh).not.toHaveBeenCalled()
  })

  it('keeps preview creation isolated from connected creation', () => {
    renderPage('/requests?create=true', false, true)

    expect(previewForm()).not.toBeNull()
    expect(connectedForm()).toBeNull()
    expect(refresh).not.toHaveBeenCalled()
  })

  it('never opens both preview and connected workflows', () => {
    renderPage('/requests?create=true', true, true)

    expect(connectedForm()).not.toBeNull()
    expect(previewForm()).toBeNull()
  })

  it('does not activate connected creation in preview without options', () => {
    renderPage('/requests?create=true', false, false)

    expect(connectedForm()).toBeNull()
    expect(previewForm()).toBeNull()
  })
})