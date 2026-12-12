import {
  act,
  cleanup,
  renderHook,
  waitFor,
} from '@testing-library/react'

import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import { useRequestDirectory } from '../../src/hooks/useRequestDirectory'

const mocks = vi.hoisted(() => ({
  useAuth: vi.fn(),
  getCircle: vi.fn(),
  createService: vi.fn(),
}))

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: mocks.useAuth,
}))

vi.mock('../../src/services/accountFoundationApi', () => ({
  createAccountFoundationService: mocks.createService,
}))

function makeIdentity() {
  return {
    simulated: false,
    userId: 'user-a',
    deviceId: 'device-a',
    circleId: 'circle-a',
    memberId: 'member-a',
    membershipStatus: 'ACTIVE',
    deviceStatus: 'ACTIVE',
    circleTrustStatus: 'TRUSTED',
    verificationAccessGranted: true,
  }
}

function makeDirectory() {
  return {
    circle: {
      circleId: 'circle-a',
      circleName: 'Family circle',
    },

    currentMembership: {
      userId: 'user-a',
      memberId: 'member-a',
      circleId: 'circle-a',
      status: 'ACTIVE',
    },

    members: [
      {
        userId: 'user-a',
        memberId: 'member-a',
        circleId: 'circle-a',
        fullName: 'Alice',
      },
      {
        userId: 'user-b',
        memberId: 'member-b',
        circleId: 'circle-a',
        fullName: 'Bob',
      },
    ],

    devices: [
      {
        deviceId: 'device-a',
        userId: 'user-a',
        memberId: 'member-a',
        deviceName: 'Alice laptop',
        isOwnDevice: true,
        isCurrentDevice: true,
      },
    ],
  }
}

type DirectoryFixture = ReturnType<typeof makeDirectory>

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void

  const promise = new Promise<T>((yes, no) => {
    resolve = yes
    reject = no
  })

  return { promise, resolve, reject }
}

function makeAuth() {
  return {
    identity: makeIdentity(),
    status: 'authenticated',
    isAuthenticated: true,
    sessionVersion: 1,
    sessionSignal: new AbortController().signal,
    apiClient: {},
  }
}

let auth: ReturnType<typeof makeAuth>

beforeEach(() => {
  vi.resetAllMocks()

  auth = makeAuth()

  mocks.useAuth.mockImplementation(() => auth)

  mocks.createService.mockReturnValue({
    getCircle: mocks.getCircle,
  })

  mocks.getCircle.mockResolvedValue(makeDirectory())
})

afterEach(() => {
  cleanup()
})

describe('Request directory identity security', () => {
  it('resolves names from the authenticated circle', async () => {
    const { result } = renderHook(useRequestDirectory)

    await waitFor(() => expect(result.current.ready).toBe(true))

    expect(
      result.current.resolveMemberName('circle-a', 'user-b'),
    ).toBe('Bob')

    expect(
      result.current.resolveCircleName('circle-a'),
    ).toBe('Family circle')

    expect(
      result.current.resolveCurrentDeviceName('device-a'),
    ).toBe('Alice laptop')
  })

  it('does not resolve another circle', async () => {
    const { result } = renderHook(useRequestDirectory)

    await waitFor(() => expect(result.current.ready).toBe(true))

    expect(
      result.current.resolveMemberName('circle-b', 'user-b'),
    ).toBe('Name unavailable')

    expect(
      result.current.resolveCircleName('circle-b'),
    ).toBe('Circle name unavailable')
  })

  it('does not resolve an unknown member or device', async () => {
    const { result } = renderHook(useRequestDirectory)

    await waitFor(() => expect(result.current.ready).toBe(true))

    expect(
      result.current.resolveMemberName('circle-a', 'unknown-user'),
    ).toBe('Name unavailable')

    expect(
      result.current.resolveCurrentDeviceName('device-b'),
    ).toBe('Device name unavailable')
  })

  const invalidDirectories: Array<{
    name: string
    change: (directory: DirectoryFixture) => void
  }> = [
    {
      name: 'incorrect circle',
      change: d => {
        d.circle.circleId = 'circle-b'
      },
    },
    {
      name: 'incorrect membership user',
      change: d => {
        d.currentMembership.userId = 'user-b'
      },
    },
    {
      name: 'incorrect membership identifier',
      change: d => {
        d.currentMembership.memberId = 'member-b'
      },
    },
    {
      name: 'incorrect membership circle',
      change: d => {
        d.currentMembership.circleId = 'circle-b'
      },
    },
    {
      name: 'inactive membership',
      change: d => {
        d.currentMembership.status = 'SUSPENDED'
      },
    },
    {
      name: 'cross-circle member',
      change: d => {
        d.members[1]!.circleId = 'circle-b'
      },
    },
    {
      name: 'duplicate member',
      change: d => {
        d.members.push({ ...d.members[0]! })
      },
    },
    {
      name: 'blank member name',
      change: d => {
        d.members[0]!.fullName = ' '
      },
    },
    {
      name: 'duplicate device',
      change: d => {
        d.devices.push({ ...d.devices[0]! })
      },
    },
    {
      name: 'blank device name',
      change: d => {
        d.devices[0]!.deviceName = ' '
      },
    },
  ]

  for (const test of invalidDirectories) {
    it(`rejects directory with ${test.name}`, async () => {
      const pending = deferred<DirectoryFixture>()

      mocks.getCircle.mockReturnValue(pending.promise)

      const { result } = renderHook(useRequestDirectory)

      const directory = makeDirectory()

      test.change(directory)

      await act(async () => {
        pending.resolve(directory)
        await pending.promise
      })

      expect(mocks.getCircle).toHaveBeenCalledTimes(1)

      expect(result.current.ready).toBe(false)

      expect(
        result.current.resolveMemberName('circle-a', 'user-a'),
      ).toBe('Name unavailable')

      expect(
        result.current.resolveCurrentDeviceName('device-a'),
      ).toBe('Device name unavailable')
    })
  }

  const invalidDevices: Array<{
    name: string
    change: (device: DirectoryFixture['devices'][number]) => void
  }> = [
    {
      name: 'incorrect owner',
      change: d => {
        d.userId = 'user-b'
      },
    },
    {
      name: 'incorrect member',
      change: d => {
        d.memberId = 'member-b'
      },
    },
    {
      name: 'not own device',
      change: d => {
        d.isOwnDevice = false
      },
    },
    {
      name: 'not current device',
      change: d => {
        d.isCurrentDevice = false
      },
    },
    {
      name: 'different device identifier',
      change: d => {
        d.deviceId = 'device-b'
      },
    },
  ]

  for (const test of invalidDevices) {
    it(`withholds device name for ${test.name}`, async () => {
      const directory = makeDirectory()

      test.change(directory.devices[0]!)

      mocks.getCircle.mockResolvedValue(directory)

      const { result } = renderHook(useRequestDirectory)

      await waitFor(() => expect(result.current.ready).toBe(true))

      expect(
        result.current.resolveCurrentDeviceName('device-a'),
      ).toBe('Device name unavailable')
    })
  }

  const disabledIdentities: Array<{
    name: string
    change: (identity: ReturnType<typeof makeIdentity>) => void
  }> = [
    {
      name: 'simulated identity',
      change: i => {
        i.simulated = true
      },
    },
    {
      name: 'suspended membership',
      change: i => {
        i.membershipStatus = 'SUSPENDED'
      },
    },
    {
      name: 'inactive device',
      change: i => {
        i.deviceStatus = 'REVOKED'
      },
    },
    {
      name: 'revoked circle trust',
      change: i => {
        i.circleTrustStatus = 'REVOKED'
      },
    },
    {
      name: 'verification access denied',
      change: i => {
        i.verificationAccessGranted = false
      },
    },
    {
      name: 'missing device',
      change: i => {
        i.deviceId = ''
      },
    },
  ]

  for (const test of disabledIdentities) {
    it(`does not query for ${test.name}`, async () => {
      test.change(auth.identity)

      const { result } = renderHook(useRequestDirectory)

      await act(async () => {
        await Promise.resolve()
      })

      expect(mocks.getCircle).not.toHaveBeenCalled()
      expect(result.current.ready).toBe(false)
    })
  }

  it('clears previous names immediately when refreshed', async () => {
    const { result } = renderHook(useRequestDirectory)

    await waitFor(() => expect(result.current.ready).toBe(true))

    const pending = deferred<DirectoryFixture>()

    mocks.getCircle.mockReturnValue(pending.promise)

    act(() => {
      result.current.refresh()
    })

    expect(result.current.ready).toBe(false)

    expect(
      result.current.resolveCurrentDeviceName('device-a'),
    ).toBe('Device name unavailable')

    const updated = makeDirectory()

    updated.devices[0]!.deviceName = 'Updated laptop'

    await act(async () => {
      pending.resolve(updated)
      await pending.promise
    })

    expect(
      result.current.resolveCurrentDeviceName('device-a'),
    ).toBe('Updated laptop')
  })

  it('does not restore old names after refresh failure', async () => {
    const { result } = renderHook(useRequestDirectory)

    await waitFor(() => expect(result.current.ready).toBe(true))

    const pending = deferred<DirectoryFixture>()

    mocks.getCircle.mockReturnValue(pending.promise)

    act(() => {
      result.current.refresh()
    })

    await act(async () => {
      pending.reject(new Error('Network failure'))
      await pending.promise.catch(() => undefined)
    })

    expect(result.current.ready).toBe(false)

    expect(
      result.current.resolveMemberName('circle-a', 'user-a'),
    ).toBe('Name unavailable')
  })

  it('ignores a late response from an earlier refresh', async () => {
    const old = deferred<DirectoryFixture>()
    const current = deferred<DirectoryFixture>()

    mocks.getCircle
      .mockReturnValueOnce(old.promise)
      .mockReturnValueOnce(current.promise)

    const { result } = renderHook(useRequestDirectory)

    act(() => {
      result.current.refresh()
    })

    const updated = makeDirectory()

    updated.members[0]!.fullName = 'Updated Alice'

    await act(async () => {
      current.resolve(updated)
      await current.promise
    })

    expect(
      result.current.resolveMemberName('circle-a', 'user-a'),
    ).toBe('Updated Alice')

    await act(async () => {
      old.resolve(makeDirectory())
      await old.promise
    })

    expect(
      result.current.resolveMemberName('circle-a', 'user-a'),
    ).toBe('Updated Alice')
  })

  it('clears names on logout', async () => {
    const { result, rerender } = renderHook(useRequestDirectory)

    await waitFor(() => expect(result.current.ready).toBe(true))

    auth = {
      ...auth,
      status: 'unauthenticated',
      isAuthenticated: false,
      sessionVersion: 2,
    }

    rerender()

    expect(result.current.ready).toBe(false)

    expect(
      result.current.resolveMemberName('circle-a', 'user-a'),
    ).toBe('Name unavailable')
  })

  it('ignores a late response after logout', async () => {
    const pending = deferred<DirectoryFixture>()

    mocks.getCircle.mockReturnValue(pending.promise)

    const { result, rerender } = renderHook(useRequestDirectory)

    auth = {
      ...auth,
      status: 'unauthenticated',
      isAuthenticated: false,
      sessionVersion: 2,
    }

    rerender()

    await act(async () => {
      pending.resolve(makeDirectory())
      await pending.promise
    })

    expect(result.current.ready).toBe(false)
  })

  it('clears names when the authenticated account changes', async () => {
    const { result, rerender } = renderHook(useRequestDirectory)

    await waitFor(() => expect(result.current.ready).toBe(true))

    const pending = deferred<DirectoryFixture>()

    mocks.getCircle.mockReturnValue(pending.promise)

    auth = {
      ...auth,
      identity: {
        ...makeIdentity(),
        userId: 'user-b',
        memberId: 'member-b',
        deviceId: 'device-b',
      },
      sessionVersion: 2,
      sessionSignal: new AbortController().signal,
    }

    rerender()

    expect(result.current.ready).toBe(false)

    expect(
      result.current.resolveCurrentDeviceName('device-a'),
    ).toBe('Device name unavailable')

    await act(async () => {
      pending.resolve(makeDirectory())
      await pending.promise
    })

    expect(result.current.ready).toBe(false)
  })

  it('clears names when the session signal changes', async () => {
    const { result, rerender } = renderHook(useRequestDirectory)

    await waitFor(() => expect(result.current.ready).toBe(true))

    mocks.getCircle.mockReturnValue(
      deferred<DirectoryFixture>().promise,
    )

    auth = {
      ...auth,
      sessionSignal: new AbortController().signal,
    }

    rerender()

    expect(result.current.ready).toBe(false)
  })

  it('clears names when circle trust is lost', async () => {
    const { result, rerender } = renderHook(useRequestDirectory)

    await waitFor(() => expect(result.current.ready).toBe(true))

    auth = {
      ...auth,
      identity: {
        ...auth.identity,
        circleTrustStatus: 'REVOKED',
      },
    }

    rerender()

    expect(result.current.ready).toBe(false)

    expect(
      result.current.resolveCurrentDeviceName('device-a'),
    ).toBe('Device name unavailable')
  })

  it('does not query with an already aborted session', async () => {
    const controller = new AbortController()

    controller.abort()

    auth = {
      ...auth,
      sessionSignal: controller.signal,
    }

    const { result } = renderHook(useRequestDirectory)

    await act(async () => {
      await Promise.resolve()
    })

    expect(mocks.getCircle).not.toHaveBeenCalled()
    expect(result.current.ready).toBe(false)
  })
})
