import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'

import {
  MemoryRouter,
  Route,
  Routes,
  useLocation,
} from 'react-router'

import type {
  AccountOnboardingStatus,
  CreateCircleResponse,
} from '../../src/types/accountFoundation'

import type {
  AccountInviteMembersPageProps,
} from '../../src/pages/AccountInviteMembersPage'

import {
  AccountCircleOnboardingRoute,
} from '../../src/routes/AccountCircleOnboardingRoute'

const mocks = vi.hoisted(() => ({
  refreshIdentity: vi.fn(),
  refresh: vi.fn(),
  createCircle: vi.fn(),
  useOnboarding: vi.fn(),
}))

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: () => ({
    refreshIdentity: mocks.refreshIdentity,
  }),
}))

vi.mock('../../src/hooks/useAccountOnboarding', () => ({
  useAccountOnboarding: mocks.useOnboarding,
}))

vi.mock('../../src/pages/AccountCircleChoicePage', () => ({
  AccountCircleChoicePage: ({
    onCreateCircle,
  }: {
    onCreateCircle: () => void
  }) => (
    <button onClick={onCreateCircle}>
      Create Circle
    </button>
  ),
}))

vi.mock('../../src/pages/AccountCircleForms', () => ({
  AccountCreateCirclePage: ({
    onCreated,
  }: {
    onCreated: (result: CreateCircleResponse) => void
  }) => (
    <button
      onClick={() => {
        mocks.createCircle()
        onCreated(created)
      }}
    >
      Submit Circle
    </button>
  ),

  AccountJoinCirclePage: () => (
    <h1>Join Circle</h1>
  ),
}))

vi.mock('../../src/pages/AccountInviteMembersPage', () => ({
  AccountInviteMembersPage: ({
    circleId,
    canInviteMembers,
    onContinue,
  }: AccountInviteMembersPageProps) => (
    <section>
      <h1>Invite Members</h1>
      <span data-testid="circle-id">{circleId}</span>

      <button disabled={!canInviteMembers}>
        Generate Invitation
      </button>

      <button onClick={onContinue}>
        Invite Members Later
      </button>
    </section>
  ),
}))

const timestamp = '2026-12-07T00:00:00Z'

const initial: AccountOnboardingStatus = {
  state: 'CIRCLE_REQUIRED',

  identity: {
    userId: 'user_test',
    deviceId: 'device_test',
    circleId: null,
    memberId: null,
    membershipStatus: null,
    deviceStatus: 'SUSPENDED',
    circleTrustStatus: 'NOT_APPROVED',
    verificationAccessGranted: false,
    simulated: false,
  },

  circle: null,
  membership: null,
  membershipApplication: null,
  applicationCircle: null,
  canCreateCircle: true,
  canJoinCircle: true,
  canRequestDeviceApproval: false,
  verificationAccessGranted: false,
}

const created: CreateCircleResponse = {
  circle: {
    circleId: 'circle_test',
    circleName: 'Test Circle',
    description: null,
    createdByUserId: 'user_test',
    createdAt: timestamp,
  },

  membership: {
    memberId: 'member_test',
    circleId: 'circle_test',
    userId: 'user_test',
    status: 'ACTIVE',
    roles: ['ADMIN'],
    permissions: ['INVITE_MEMBER'],
    joinedAt: timestamp,
    updatedAt: timestamp,
  },

  identity: {
    ...initial.identity,
    circleId: 'circle_test',
    memberId: 'member_test',
    membershipStatus: 'ACTIVE',
    deviceStatus: 'ACTIVE',
    circleTrustStatus: 'TRUSTED',
    verificationAccessGranted: true,
  },
}

function createdStatus(
  permissions = ['INVITE_MEMBER'],
): AccountOnboardingStatus {
  return {
    ...initial,
    state: 'VERIFICATION_READY',
    identity: created.identity,
    circle: created.circle,
    membership: {
      ...created.membership,
      permissions,
    },
    canCreateCircle: false,
    canJoinCircle: false,
    verificationAccessGranted: true,
  }
}

function setStatus(data: AccountOnboardingStatus) {
  mocks.useOnboarding.mockReturnValue({
    enabled: true,
    phase: 'ready',
    data,
    error: null,
    verificationReady: data.verificationAccessGranted,
    destination: data.verificationAccessGranted
      ? '/dashboard'
      : '/onboarding/circle',
    service: {},
    refresh: mocks.refresh,
  })
}

function LocationProbe() {
  const location = useLocation()

  return (
    <span data-testid="location">
      {location.pathname}
    </span>
  )
}

function setup() {
  return render(
    <MemoryRouter initialEntries={['/onboarding/circle']}>
      <Routes>
        <Route
          path="/onboarding/circle"
          element={<AccountCircleOnboardingRoute />}
        />

        <Route
          path="/onboarding/status"
          element={<h1>Onboarding Status</h1>}
        />

        <Route
          path="/dashboard"
          element={<h1>Dashboard</h1>}
        />
      </Routes>

      <LocationProbe />
    </MemoryRouter>,
  )
}

function submitCircle() {
  fireEvent.click(
    screen.getByRole('button', {
      name: 'Create Circle',
    }),
  )

  fireEvent.click(
    screen.getByRole('button', {
      name: 'Submit Circle',
    }),
  )
}

describe('Account Circle onboarding route', () => {
  beforeEach(() => {
    vi.resetAllMocks()

    setStatus(initial)

    mocks.refreshIdentity.mockResolvedValue(
      created.identity,
    )

    mocks.refresh.mockImplementation(() => {
      setStatus(createdStatus())
    })
  })

  it('opens invitations after successful creation', async () => {
    setup()
    submitCircle()

    expect(
      await screen.findByRole('heading', {
        name: 'Invite Members',
      }),
    ).toBeInTheDocument()

    expect(
      screen.getByTestId('circle-id'),
    ).toHaveTextContent('circle_test')

    expect(mocks.createCircle).toHaveBeenCalledTimes(1)
  })

  it('preserves the created circle when identity refresh fails', async () => {
    mocks.refreshIdentity.mockRejectedValueOnce(
      new Error('Temporary refresh failure'),
    )

    setup()
    submitCircle()

    expect(
      await screen.findByRole('heading', {
        name: 'Account status requires confirmation',
      }),
    ).toBeInTheDocument()

    expect(mocks.refresh).not.toHaveBeenCalled()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Check status',
      }),
    )

    expect(
      await screen.findByRole('heading', {
        name: 'Invite Members',
      }),
    ).toBeInTheDocument()

    expect(
      screen.getByTestId('circle-id'),
    ).toHaveTextContent('circle_test')

    expect(mocks.createCircle).toHaveBeenCalledTimes(1)
    expect(mocks.refreshIdentity).toHaveBeenCalledTimes(2)
    expect(mocks.refresh).toHaveBeenCalledTimes(1)
  })

  it('continues from invitations to onboarding status', async () => {
    setup()
    submitCircle()

    fireEvent.click(
      await screen.findByRole('button', {
        name: 'Invite Members Later',
      }),
    )

    await waitFor(() => {
      expect(
        screen.getByTestId('location'),
      ).toHaveTextContent('/onboarding/status')
    })
  })

  it('does not grant invitation permission when absent', async () => {
    mocks.refresh.mockImplementation(() => {
      setStatus(createdStatus([]))
    })

    setup()
    submitCircle()

    expect(
      await screen.findByRole('button', {
        name: 'Generate Invitation',
      }),
    ).toBeDisabled()
  })
})