import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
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
  AuthContext,
} from '../../src/context/AuthContext'

import type {
  AuthContextValue,
} from '../../src/context/AuthContext'

import type {
  AuthIdentity,
} from '../../src/types/auth'

import type {
  CircleView,
  CircleDevice,
  ClockView,
  CompromiseResponse,
} from '../../src/types/foundation'

import {
  createApiClient,
} from '../../src/services/apiClient'

import {
  GlobalDemoClock,
} from '../../src/components/foundation/GlobalDemoClock'

import {
  GlobalDemoControls,
} from '../../src/components/foundation/GlobalDemoControls'

import {
  CircleManagement,
} from '../../src/components/foundation/CircleManagement'

import {
  FoundationPanel,
} from '../../src/components/foundation/FoundationPanel'

import {
  DemoIdentitySwitcher,
} from '../../src/components/foundation/DemoIdentitySwitcher'

import {
  VerificationRules,
} from '../../src/components/foundation/VerificationRules'

const service = vi.hoisted(() => ({
  getIdentities: vi.fn(),
  getCircle: vi.fn(),
  getTime: vi.fn(),
  advanceTime: vi.fn(),
  reportCompromised: vi.fn(),
}))

vi.mock(
  '../../src/services/foundationApi',
  () => ({
    createFoundationService: () => service,
  }),
)

const NOW = '2026-12-04T10:00:00Z'

const LATER = '2026-12-04T10:05:00Z'

const IDENTITY: AuthIdentity = {
  userId: 'alex',
  deviceId: 'device_alex',
  simulated: true,
}

function makeDevice(
  overrides: Partial<CircleDevice> = {},
): CircleDevice {
  return {
    deviceId: 'device_alex',
    ownerId: 'alex',
    ownerName: 'Alex',
    deviceName: 'Alex Phone',
    deviceType: 'mobile',
    status: 'ACTIVE',
    registeredAt: NOW,
    lastUsed: null,
    compromisedAt: null,
    trustedNow: true,
    ...overrides,
  }
}

function makeCircle(): CircleView {
  return {
    circleId: 'circle_test',
    circleName: 'Test Family',

    members: [
      {
        memberId: 'member_alex',
        circleId: 'circle_test',
        userId: 'alex',
        fullName: 'Alex',
        status: 'ACTIVE',
        roles: ['MEMBER', 'CIRCLE_ADMIN'],
        permissions: ['MANAGE_CIRCLE_POLICY'],
        joinedAt: NOW,
        updatedAt: NOW,
      },
      {
        memberId: 'member_mum',
        circleId: 'circle_test',
        userId: 'mum',
        fullName: 'Mum',
        status: 'ACTIVE',
        roles: ['MEMBER'],
        permissions: ['CORROBORATE_REQUEST'],
        joinedAt: NOW,
        updatedAt: NOW,
      },
    ],

    devices: [
      makeDevice(),
      makeDevice({
        deviceId: 'device_alex_second',
        deviceName: 'Alex Tablet',
        deviceType: 'tablet',
      }),
      makeDevice({
        deviceId: 'device_mum',
        deviceName: 'Mum Phone',
        ownerId: 'mum',
        ownerName: 'Mum',
      }),
    ],

    currentUserId: 'alex',
    currentDeviceId: 'device_alex',
    canAdvanceTime: true,
  }
}

function makeAuth(
  overrides: Partial<AuthContextValue> = {},
): AuthContextValue {
  return {
    identity: IDENTITY,
    status: 'authenticated',
    isAuthenticated: true,
    sessionVersion: 1,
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
      async () => IDENTITY,
    ),

    signOut: vi.fn(async () => {}),

    ...overrides,
  }
}

function renderAuthenticated(
  children: ReactNode,
  auth = makeAuth(),
) {
  return render(
    <AuthContext.Provider value={auth}>
      {children}
    </AuthContext.Provider>,
  )
}

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void

  const promise = new Promise<T>(
    (accept, refuse) => {
      resolve = accept
      reject = refuse
    },
  )

  return { promise, resolve, reject }
}

beforeEach(() => {
  // FOUNDATION_DIALOG_TEST_COMPATIBILITY
  // jsdom does not provide the complete native dialog API.
  // Supply missing methods only within this test environment.

  if (
    typeof HTMLDialogElement.prototype.showModal !== 'function'
  ) {
    Object.defineProperty(
      HTMLDialogElement.prototype,
      'showModal',
      {
        configurable: true,
        writable: true,
        value: function (this: HTMLDialogElement) {
          this.setAttribute('open', '')
        },
      },
    )
  }

  if (
    typeof HTMLDialogElement.prototype.close !== 'function'
  ) {
    Object.defineProperty(
      HTMLDialogElement.prototype,
      'close',
      {
        configurable: true,
        writable: true,
        value: function (this: HTMLDialogElement) {
          if (!this.open) {
            return
          }

          this.removeAttribute('open')
          this.dispatchEvent(new Event('close'))
        },
      },
    )
  }
  vi.resetAllMocks()

  service.getCircle.mockResolvedValue(
    makeCircle(),
  )

  service.getTime.mockResolvedValue({
    now: NOW,
    simulated: true,
  })

  service.advanceTime.mockResolvedValue({
    now: LATER,
    simulated: true,
  })

  service.getIdentities.mockResolvedValue({
    simulated: true,
    identities: [
      {
        userId: 'alex',
        fullName: 'Alex',
        deviceId: 'device_alex',
        deviceName: 'Alex Phone',
      },
      {
        userId: 'mum',
        fullName: 'Mum',
        deviceId: 'device_mum',
        deviceName: 'Mum Phone',
      },
    ],
  })
})

// Global demonstration clock

describe('GlobalDemoClock', () => {
  it('does not render for signed-out users', () => {
    renderAuthenticated(
      <GlobalDemoClock />,
      makeAuth({
        identity: null,
        isAuthenticated: false,
        status: 'signed-out',
      }),
    )

    expect(
      screen.queryByRole('region'),
    ).not.toBeInTheDocument()

    expect(service.getTime).not.toHaveBeenCalled()
  })

  it('does not render for an aborted session', () => {
    const controller = new AbortController()

    controller.abort()

    renderAuthenticated(
      <GlobalDemoClock />,
      makeAuth({
        sessionSignal: controller.signal,
      }),
    )

    expect(
      screen.queryByRole('region'),
    ).not.toBeInTheDocument()

    expect(service.getTime).not.toHaveBeenCalled()
  })

  it('loads and displays authoritative simulated time', async () => {
    renderAuthenticated(<GlobalDemoClock />)

    expect(
      screen.getByText('Loading demo clock...'),
    ).toBeInTheDocument()

    expect(
      await screen.findByText(
        '2026-12-04 10:00:00 UTC',
      ),
    ).toBeInTheDocument()
  })

  it('shows all permitted administrator increments', async () => {
    renderAuthenticated(<GlobalDemoClock />)

    for (const minutes of [1, 5, 10]) {
      expect(
        await screen.findByRole('button', {
          name: `Skip ${minutes} min`,
        }),
      ).toBeEnabled()
    }
  })

  it('does not expose advance controls without permission', async () => {
    service.getCircle.mockResolvedValue({
      ...makeCircle(),
      canAdvanceTime: false,
    })

    renderAuthenticated(<GlobalDemoClock />)

    expect(
      await screen.findByText(
        /Only the circle administrator can/,
      ),
    ).toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: /Skip/,
      }),
    ).not.toBeInTheDocument()
  })

  it('refreshes the authoritative clock', async () => {
    renderAuthenticated(<GlobalDemoClock />)

    await screen.findByText(
      '2026-12-04 10:00:00 UTC',
    )

    service.getTime.mockResolvedValue({
      now: LATER,
      simulated: true,
    })

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Refresh demo clock',
      }),
    )

    expect(
      await screen.findByText(
        '2026-12-04 10:05:00 UTC',
      ),
    ).toBeInTheDocument()

    expect(service.getTime).toHaveBeenCalledTimes(2)
  })

  it.each([1, 5, 10])(
    'advances time by %i minutes',
    async minutes => {
      const changed = vi.fn()

      renderAuthenticated(
        <GlobalDemoClock
          onClockChanged={changed}
        />,
      )

      const button = await screen.findByRole(
        'button',
        { name: `Skip ${minutes} min` },
      )

      fireEvent.click(button)

      await waitFor(() => {
        expect(changed).toHaveBeenCalledWith(LATER)
      })

      expect(
        service.advanceTime,
      ).toHaveBeenCalledWith(
        minutes,
        expect.anything(),
      )

      expect(service.advanceTime).toHaveBeenCalledTimes(1)
    },
  )

  it('disables controls during an unfinished mutation', async () => {
    const pending = deferred<ClockView>()

    service.advanceTime.mockReturnValue(
      pending.promise,
    )

    renderAuthenticated(<GlobalDemoClock />)

    const button = await screen.findByRole(
      'button',
      { name: 'Skip 5 min' },
    )

    fireEvent.click(button)

    expect(button).toBeDisabled()

    expect(
      screen.getByRole('button', {
        name: 'Refresh demo clock',
      }),
    ).toBeDisabled()

    fireEvent.click(button)

    expect(service.advanceTime).toHaveBeenCalledTimes(1)

    await act(async () => {
      pending.resolve({
        now: LATER,
        simulated: true,
      })
    })
  })

  it('shows a load failure without exposing controls', async () => {
    service.getTime.mockRejectedValue(
      new Error('Test failure'),
    )

    renderAuthenticated(<GlobalDemoClock />)

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      'Unable to complete the demo clock operation.',
    )

    expect(
      screen.queryByRole('button', {
        name: /Skip/,
      }),
    ).not.toBeInTheDocument()
  })

  it('reloads after an uncertain mutation without repeating it', async () => {
    const uncertain = vi.fn()

    const changed = vi.fn()

    service.advanceTime.mockRejectedValue(
      new Error('Test failure'),
    )

    renderAuthenticated(
      <GlobalDemoClock
        onClockChanged={changed}
        onClockUncertain={uncertain}
      />,
    )

    fireEvent.click(
      await screen.findByRole('button', {
        name: 'Skip 5 min',
      }),
    )

    await waitFor(() => {
      expect(uncertain).toHaveBeenCalledTimes(1)
    })

    await waitFor(() => {
      expect(service.getTime).toHaveBeenCalledTimes(2)
    })

    expect(service.advanceTime).toHaveBeenCalledTimes(1)

    expect(changed).not.toHaveBeenCalled()
  })

  it('aborts unfinished loading when unmounted', () => {
    const pending = deferred<ClockView>()

    service.getTime.mockReturnValue(
      pending.promise,
    )

    const view = renderAuthenticated(
      <GlobalDemoClock />,
    )

    const signal = service.getTime.mock.calls[0]?.[0]

    expect(signal.aborted).toBe(false)

    view.unmount()

    expect(signal.aborted).toBe(true)
  })

  it('ignores mutation completion after unmount', async () => {
    const pending = deferred<ClockView>()

    const changed = vi.fn()

    service.advanceTime.mockReturnValue(
      pending.promise,
    )

    const view = renderAuthenticated(
      <GlobalDemoClock
        onClockChanged={changed}
      />,
    )

    fireEvent.click(
      await screen.findByRole('button', {
        name: 'Skip 5 min',
      }),
    )

    const signal = service.advanceTime.mock.calls[0]?.[1]

    view.unmount()

    expect(signal.aborted).toBe(true)

    await act(async () => {
      pending.resolve({
        now: LATER,
        simulated: true,
      })
    })

    expect(changed).not.toHaveBeenCalled()
  })
})

// Expandable global demonstration controls

describe('GlobalDemoControls', () => {
  function controls() {
    return (
      <GlobalDemoControls
        identityRevision={0}
        onClockChanged={vi.fn()}
        onClockUncertain={vi.fn()}
      />
    )
  }

  it('starts collapsed without loading child records', () => {
    renderAuthenticated(controls())

    expect(
      screen.getByRole('button', {
        name: /Demo session controls/,
      }),
    ).toHaveAttribute('aria-expanded', 'false')

    expect(service.getIdentities).not.toHaveBeenCalled()
    expect(service.getTime).not.toHaveBeenCalled()
  })

  it('opens identity and clock controls', async () => {
    renderAuthenticated(controls())

    const toggle = screen.getByRole('button', {
      name: /Demo session controls/,
    })

    fireEvent.click(toggle)

    expect(toggle).toHaveAttribute(
      'aria-expanded',
      'true',
    )

    expect(
      await screen.findByRole('heading', {
        name: 'Current identity',
      }),
    ).toBeVisible()

    expect(
      await screen.findByRole('heading', {
        name: 'Prototype clock',
      }),
    ).toBeVisible()
  })

  it('hides its content when collapsed again', async () => {
    renderAuthenticated(controls())

    const toggle = screen.getByRole('button', {
      name: /Demo session controls/,
    })

    fireEvent.click(toggle)

    await screen.findByText(
      '2026-12-04 10:00:00 UTC',
    )

    fireEvent.click(toggle)

    expect(toggle).toHaveAttribute(
      'aria-expanded',
      'false',
    )

    expect(
      screen.queryByRole('heading', {
        name: 'Prototype clock',
      }),
    ).not.toBeInTheDocument()
  })

  it('does not expose controls when signed out', () => {
    renderAuthenticated(
      controls(),
      makeAuth({
        identity: null,
        isAuthenticated: false,
        status: 'signed-out',
      }),
    )

    expect(
      screen.queryByRole('button', {
        name: /Demo session controls/,
      }),
    ).not.toBeInTheDocument()
  })
})

// Circle management presentation and permissions

describe('CircleManagement', () => {
  function renderCircle(
    tab: 'members' | 'devices' | 'rules' = 'members',
    view = makeCircle(),
    locked = false,
  ) {
    const onReportDevice = vi.fn()
    const onTabChange = vi.fn()
    const onOpenRules = vi.fn()

    render(
      <CircleManagement
        tab={tab}
        view={view}
        locked={locked}
        onReportDevice={onReportDevice}
        onTabChange={onTabChange}
        onOpenRules={onOpenRules}
      />,
    )

    return {
      onReportDevice,
      onTabChange,
      onOpenRules,
    }
  }

  it('displays the circle name and registered members', () => {
    renderCircle()

    expect(
      screen.getByRole('heading', {
        name: 'Test Family',
      }),
    ).toBeInTheDocument()

    for (const name of ['Alex', 'Mum']) {
      expect(
        screen.getByRole('heading', { name }),
      ).toBeInTheDocument()
    }

    expect(screen.getByText('You')).toBeInTheDocument()

    expect(
      screen.getByText('Circle Administrator'),
    ).toBeInTheDocument()
  })

  it('requests navigation to the selected tab', () => {
    const { onTabChange } = renderCircle()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Devices',
      }),
    )

    expect(onTabChange).toHaveBeenCalledWith('devices')
  })

  it('exposes the active tab accessibly', () => {
    renderCircle('devices')

    expect(
      screen.getByRole('button', {
        name: 'Devices',
      }),
    ).toHaveAttribute('aria-pressed', 'true')
  })

  it('only permits reporting devices owned by the current user', () => {
    renderCircle('devices')

    expect(
      screen.getAllByRole('button', {
        name: 'Report compromised',
      }),
    ).toHaveLength(2)

    const mumCard = screen.getByRole(
      'heading',
      { name: 'Mum Phone' },
    ).closest('article')

    expect(mumCard).not.toBeNull()

    expect(
      within(mumCard!).queryByRole('button'),
    ).not.toBeInTheDocument()
  })

  it('reports the exact selected owned device', () => {
    const view = makeCircle()

    const { onReportDevice } = renderCircle(
      'devices',
      view,
    )

    const card = screen.getByRole('heading', {
      name: 'Alex Tablet',
    }).closest('article')

    fireEvent.click(
      within(card!).getByRole('button', {
        name: 'Report compromised',
      }),
    )

    expect(onReportDevice).toHaveBeenCalledWith(
      view.devices[1],
    )
  })

  it('marks the current device explicitly', () => {
    renderCircle('devices')

    expect(
      screen.getByText('Current device'),
    ).toBeInTheDocument()
  })

  it('distinguishes active but untrusted devices', () => {
    const view = makeCircle()

    view.devices[1] = makeDevice({
      deviceId: 'device_alex_second',
      trustedNow: false,
    })

    renderCircle('devices', view)

    expect(
      screen.getByText('Not currently trusted'),
    ).toBeInTheDocument()
  })

  it('prevents repeated reporting of compromised devices', () => {
    const view = makeCircle()

    view.devices[1] = makeDevice({
      deviceId: 'device_alex_second',
      deviceName: 'Alex Tablet',
      status: 'COMPROMISED',
      trustedNow: false,
      compromisedAt: NOW,
    })

    renderCircle('devices', view)

    const card = screen.getByRole('heading', {
      name: 'Alex Tablet',
    }).closest('article')

    expect(
      within(card!).queryByRole('button'),
    ).not.toBeInTheDocument()

    expect(
      within(card!).getByText(
        /Previously recorded evidence remains/,
      ),
    ).toBeInTheDocument()
  })

  it('locks navigation and reporting during mutations', () => {
    renderCircle(
      'devices',
      makeCircle(),
      true,
    )

    for (const button of screen.getAllByRole('button')) {
      expect(button).toBeDisabled()
    }
  })

  it('does not invent unavailable policy configuration', () => {
    const { onOpenRules } = renderCircle('rules')

    expect(
      screen.getByText(
        'Policy configuration unavailable',
      ),
    ).toBeInTheDocument()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Open verification policy',
      }),
    )

    expect(onOpenRules).toHaveBeenCalledTimes(1)
  })
})

// Identity selection

describe('DemoIdentitySwitcher', () => {
  it('loads available identity choices', async () => {
    renderAuthenticated(<DemoIdentitySwitcher />)

    const option = await screen.findByRole(
      'option',
      { name: 'Alex - Alex Phone' },
    )

    expect(option).toBeInTheDocument()

    expect(
      screen.getByRole('combobox'),
    ).toHaveValue('device_alex')
  })

  it('delegates switching to shared authentication', async () => {
    const auth = makeAuth()

    renderAuthenticated(
      <DemoIdentitySwitcher />,
      auth,
    )

    await screen.findByRole('option', {
      name: 'Mum - Mum Phone',
    })

    fireEvent.change(
      screen.getByRole('combobox'),
      { target: { value: 'device_mum' } },
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Switch identity',
      }),
    )

    await waitFor(() => {
      expect(auth.selectIdentity).toHaveBeenCalledWith({
        userId: 'mum',
        deviceId: 'device_mum',
      })
    })
  })

  it('delegates logout to shared authentication', async () => {
    const auth = makeAuth()

    renderAuthenticated(
      <DemoIdentitySwitcher />,
      auth,
    )

    await screen.findByRole('option', {
      name: 'Alex - Alex Phone',
    })

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Log out',
      }),
    )

    await waitFor(() => {
      expect(auth.signOut).toHaveBeenCalledTimes(1)
    })
  })

  it('prevents session selection when no identities exist', async () => {
    service.getIdentities.mockResolvedValue({
      simulated: true,
      identities: [],
    })

    renderAuthenticated(
      <DemoIdentitySwitcher />,
    )

    await screen.findByRole('option', {
      name: 'No available identities',
    })

    expect(
      screen.getByRole('button', {
        name: 'Switch identity',
      }),
    ).toBeDisabled()
  })

  it('shows the switching state without selection controls', () => {
    renderAuthenticated(
      <DemoIdentitySwitcher />,
      makeAuth({
        status: 'switching',
      }),
    )

    expect(
      screen.getByRole('status'),
    ).toHaveTextContent(
      'Switching demo identity...',
    )

    expect(
      screen.queryByRole('combobox'),
    ).not.toBeInTheDocument()
  })

  it('displays identity retrieval errors', async () => {
    service.getIdentities.mockRejectedValue(
      new Error('Test failure'),
    )

    renderAuthenticated(
      <DemoIdentitySwitcher />,
    )

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      'Unable to complete the demo identity operation.',
    )
  })

  it('refreshes available identities', async () => {
    renderAuthenticated(
      <DemoIdentitySwitcher />,
    )

    await screen.findByRole('option', {
      name: 'Alex - Alex Phone',
    })

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Refresh identities',
      }),
    )

    await waitFor(() => {
      expect(
        service.getIdentities,
      ).toHaveBeenCalledTimes(2)
    })
  })
})

// Authoritative foundation workflow

describe('FoundationPanel', () => {
  function renderPanel(
    auth = makeAuth(),
    onIdentitiesChanged = vi.fn(),
  ) {
    renderAuthenticated(
      <FoundationPanel
        routeTab="devices"
        showSessionControls={false}
        showClockControls={false}
        onIdentitiesChanged={onIdentitiesChanged}
      />,
      auth,
    )

    return { auth, onIdentitiesChanged }
  }

  async function chooseDevice(name: string) {
    const heading = await screen.findByRole(
      'heading',
      { name },
    )

    const card = heading.closest('article')

    fireEvent.click(
      within(card!).getByRole('button', {
        name: 'Report compromised',
      }),
    )
  }

  it('does not retrieve protected records when signed out', () => {
    renderPanel(
      makeAuth({
        identity: null,
        isAuthenticated: false,
        status: 'signed-out',
      }),
    )

    expect(
      screen.getByText(
        /Select a trusted demo identity/,
      ),
    ).toBeInTheDocument()

    expect(service.getCircle).not.toHaveBeenCalled()
  })

  it('displays authoritative circle records', async () => {
    renderPanel()

    expect(
      await screen.findByRole('heading', {
        name: 'Test Family',
      }),
    ).toBeInTheDocument()
  })

  it('requires confirmation before reporting compromise', async () => {
    renderPanel()

    await chooseDevice('Alex Tablet')

    expect(
      screen.getByText(
        'Report this device as compromised?',
      ),
    ).toBeInTheDocument()

    expect(
      service.reportCompromised,
    ).not.toHaveBeenCalled()
  })

  it('cancels the compromise operation without mutation', async () => {
    renderPanel()

    await chooseDevice('Alex Tablet')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Cancel',
      }),
    )

    expect(
      screen.queryByText(
        'Report this device as compromised?',
      ),
    ).not.toBeInTheDocument()

    expect(
      service.reportCompromised,
    ).not.toHaveBeenCalled()
  })

  it('reports another owned device and reloads records', async () => {
    const { auth, onIdentitiesChanged } = renderPanel()

    const result: CompromiseResponse = {
      device: makeDevice({
        deviceId: 'device_alex_second',
        status: 'COMPROMISED',
        compromisedAt: NOW,
        trustedNow: false,
      }),
      changed: true,
      sessionInvalidated: false,
    }

    service.reportCompromised.mockResolvedValue(result)

    await chooseDevice('Alex Tablet')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Confirm report',
      }),
    )

    expect(
      await screen.findByText(
        /Device reported as compromised/,
      ),
    ).toBeInTheDocument()

    expect(
      service.reportCompromised,
    ).toHaveBeenCalledWith(
      'device_alex_second',
      IDENTITY,
      expect.anything(),
    )

    expect(onIdentitiesChanged).toHaveBeenCalledTimes(1)

    expect(auth.signOut).not.toHaveBeenCalled()

    await waitFor(() => {
      expect(service.getCircle).toHaveBeenCalledTimes(2)
    })
  })

  it('warns about invalidating the current session', async () => {
    renderPanel()

    await chooseDevice('Alex Phone')

    expect(
      screen.getByText(
        /Reporting your current device will invalidate your session/,
      ),
    ).toBeInTheDocument()
  })

  it('clears the shared session after current-device compromise', async () => {
    const { auth } = renderPanel()

    service.reportCompromised.mockResolvedValue({
      device: makeDevice({
        status: 'COMPROMISED',
        compromisedAt: NOW,
        trustedNow: false,
      }),
      changed: true,
      sessionInvalidated: true,
    })

    await chooseDevice('Alex Phone')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Confirm report',
      }),
    )

    await waitFor(() => {
      expect(auth.signOut).toHaveBeenCalledTimes(1)
    })

    expect(
      screen.queryByRole('heading', {
        name: 'Alex Phone',
      }),
    ).not.toBeInTheDocument()
  })

  it('does not repeat a compromise after uncertain failure', async () => {
    const { auth } = renderPanel()

    service.reportCompromised.mockRejectedValue(
      new Error('Test failure'),
    )

    await chooseDevice('Alex Tablet')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Confirm report',
      }),
    )

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      'Unable to complete the foundation operation.',
    )

    await waitFor(() => {
      expect(auth.refreshIdentity).toHaveBeenCalledTimes(1)
    })

    expect(
      service.reportCompromised,
    ).toHaveBeenCalledTimes(1)
  })

  it('prevents duplicate compromise submissions', async () => {
    const pending = deferred<CompromiseResponse>()

    service.reportCompromised.mockReturnValue(
      pending.promise,
    )

    renderPanel()

    await chooseDevice('Alex Tablet')

    const button = screen.getByRole('button', {
      name: 'Confirm report',
    })

    fireEvent.click(button)

    expect(button).toBeDisabled()

    fireEvent.click(button)

    expect(
      service.reportCompromised,
    ).toHaveBeenCalledTimes(1)

    await act(async () => {
      pending.resolve({
        device: makeDevice({
          deviceId: 'device_alex_second',
          status: 'COMPROMISED',
          compromisedAt: NOW,
          trustedNow: false,
        }),
        changed: true,
        sessionInvalidated: false,
      })
    })
  })
})

// Verification explanations

describe('VerificationRules', () => {
  it('explains request authorisation rather than deepfake detection', () => {
    render(<VerificationRules />)

    expect(
      screen.getByText(
        /It does not detect deepfakes/,
      ),
    ).toBeInTheDocument()
  })

  it('presents the four verification outcomes', () => {
    render(<VerificationRules />)

    for (const name of [
      'Directly authorised',
      'Rejected',
      'Corroborated without direct authorisation',
      'Unverified',
    ]) {
      expect(
        screen.getByRole('heading', { name }),
      ).toBeInTheDocument()
    }
  })

  it('distinguishes corroboration from authorisation', () => {
    render(<VerificationRules />)

    expect(
      screen.getByText('Not directly authorised.'),
    ).toBeInTheDocument()
  })

  it('distinguishes cancellation from verification outcomes', () => {
    render(<VerificationRules />)

    expect(
      screen.getByText(
        /Cancellation is a separate request lifecycle/,
      ),
    ).toBeInTheDocument()
  })

  it('distinguishes historical trust from current trust', () => {
    render(<VerificationRules />)

    expect(
      screen.getByRole('heading', {
        name: 'Valid when signed',
      }),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('heading', {
        name: 'Trusted now',
      }),
    ).toBeInTheDocument()
  })

  it('does not treat Cardano registration as authorisation', () => {
    render(<VerificationRules />)

    expect(
      screen.getByText(
        /Registration alone does not prove/,
      ),
    ).toBeInTheDocument()
  })

  it('discloses the demonstration limitations', () => {
    render(<VerificationRules />)

    expect(
      screen.getByRole('heading', {
        name: 'Prototype limitations',
      }),
    ).toBeInTheDocument()

    expect(
      screen.getByText(
        /does not independently establish real-world identity/,
      ),
    ).toBeInTheDocument()
  })

  it('supports navigation back to the circle', () => {
    const onBack = vi.fn()

    render(
      <VerificationRules onBack={onBack} />,
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Back to Circle',
      }),
    )

    expect(onBack).toHaveBeenCalledTimes(1)
  })
})
