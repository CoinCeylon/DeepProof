import {
  render,
  screen,
  fireEvent,
} from '@testing-library/react'

import {
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  MemoryRouter,
  Routes,
  Route,
} from 'react-router'

import {
  AccountLoginRoute,
} from '../../src/routes/AccountAuthRoutes'

import { ROUTES } from '../../src/routes/paths'

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: () => ({
    loginAccount: vi.fn(),
  }),
}))

vi.mock('../../src/pages/AccountLoginPage', () => ({
  AccountLoginPage: () => (
    <h1>Account Login</h1>
  ),
}))

function renderLogin(state: unknown = null) {
  return render(
    <MemoryRouter
      initialEntries={[
        {
          pathname: ROUTES.LOGIN,
          state,
        },
      ]}
    >
      <Routes>
        <Route
          path={ROUTES.LOGIN}
          element={<AccountLoginRoute />}
        />
      </Routes>
    </MemoryRouter>,
  )
}

describe('Device Reported confirmation', () => {
  it('displays normal login without a report marker', () => {
    renderLogin()

    expect(
      screen.getByRole('heading', {
        name: 'Account Login',
      }),
    ).toBeTruthy()

    expect(
      screen.queryByRole('heading', {
        name: 'Device Reported',
      }),
    ).toBeNull()
  })

  it('displays the reported-device confirmation', () => {
    renderLogin({
      deviceReported: true,
    })

    expect(
      screen.getByRole('heading', {
        name: 'Device Reported',
      }),
    ).toBeTruthy()

    expect(
      screen.getByText(
        /previous session has ended/i,
      ),
    ).toBeTruthy()

    expect(
      screen.getByText(
        /accepted verification evidence remains preserved/i,
      ),
    ).toBeTruthy()

    expect(
      screen.queryByRole('heading', {
        name: 'Account Login',
      }),
    ).toBeNull()
  })

  it('returns to login when confirmation is dismissed', () => {
    renderLogin({
      deviceReported: true,
    })

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Continue to Login',
      }),
    )

    expect(
      screen.getByRole('heading', {
        name: 'Account Login',
      }),
    ).toBeTruthy()

    expect(
      screen.queryByRole('heading', {
        name: 'Device Reported',
      }),
    ).toBeNull()
  })

  it('does not accept a non-boolean report marker', () => {
    renderLogin({
      deviceReported: 'true',
    })

    expect(
      screen.getByRole('heading', {
        name: 'Account Login',
      }),
    ).toBeTruthy()

    expect(
      screen.queryByRole('heading', {
        name: 'Device Reported',
      }),
    ).toBeNull()
  })
})