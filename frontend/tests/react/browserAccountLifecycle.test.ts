
import { describe, expect, it, vi } from 'vitest'

import { createApiClient } from '../../src/services/apiClient'

import {
  createBrowserAccountLifecycleService,
  decodeBrowserAccountLogin,
  decodeBrowserAccountSession,
  decodeBrowserSessionMetadata,
  decodeBrowserDeviceRegistration,
  decodeBrowserDeviceBinding,
} from '../../src/services/accountLifecycleApi'

const CONTEXT = 'a'.repeat(64)
const REPLACEMENT = 'b'.repeat(64)
const EXPIRY = '2030-01-01T12:00:00.000000Z'

const metadata = {
  sessionContext: CONTEXT,
  sessionExpiresAt: EXPIRY,
  expiresIn: 3599,
}

const identity = {
  userId: 'user-alex',
  fullName: 'Alex Morgan',
  email: 'alex@example.com',
  emailVerified: false,
  deviceId: null,
  circleId: null,
  memberId: null,
  membershipStatus: null,
  deviceStatus: null,
  circleTrustStatus: null,
  verificationAccessGranted: false,
  simulated: false,
  deviceRecognitionAvailable: true,
  ...metadata,
}

const device = {
  deviceId: 'dev_12345678-1234-1234-1234-123456789abc',
  ownerId: identity.userId,
  deviceName: 'Alex Laptop',
  deviceType: 'laptop',
  status: 'SUSPENDED',
  registeredAt: '2030-01-01T11:00:00.000000Z',
  lastUsed: null,
  compromisedAt: null,
}

const rotation = {
  ...metadata,
  sessionContext: REPLACEMENT,
  expiresAt: EXPIRY,
  verificationAccessGranted: false,
}

const registration = {
  ...device,
  ...rotation,
  publicKey: 'test-public-key',
  registrationStatus: 'REGISTERED',
  circleTrustStatus: 'NOT_APPROVED',
}

const binding = {
  ...rotation,
  device,
}

function setup(value: unknown, status = 200) {
  const fetcher = vi.fn(
    async (
      _input: RequestInfo | URL,
      _init?: RequestInit,
    ) => new Response(
      JSON.stringify(value),
      {
        status,
        headers: {
          'Content-Type': 'application/json',
        },
      },
    ),
  )

  const tokenProvider = vi.fn(() => 'unused-token')

  const client = createApiClient(
    tokenProvider,
    fetcher,
    {
      mode: 'browser',
      getSessionContext: () => CONTEXT,
    },
  )

  const service =
    createBrowserAccountLifecycleService(client)

  function request() {
    const call = fetcher.mock.calls[0]

    if (!call || !call[1]) {
      throw new Error('Request not sent.')
    }

    return {
      path: call[0],
      init: call[1],
      headers: new Headers(call[1].headers),
    }
  }

  return {
    service,
    fetcher,
    tokenProvider,
    request,
  }
}

describe('Browser account lifecycle', () => {
  it('decodes authoritative browser login', () => {
    expect(
      decodeBrowserAccountLogin(identity),
    ).toEqual(identity)
  })

  it('preserves device recognition availability', () => {
    expect(
      decodeBrowserAccountSession({
        ...identity,
        deviceRecognitionAvailable: false,
      }).deviceRecognitionAvailable,
    ).toBe(false)
  })

  it('rejects missing recognition availability', () => {
    expect(() =>
      decodeBrowserAccountSession({
        ...identity,
        deviceRecognitionAvailable: undefined,
      }),
    ).toThrow()
  })

  it('rejects simulated identities', () => {
    expect(() =>
      decodeBrowserAccountSession({
        ...identity,
        simulated: true,
      }),
    ).toThrow()
  })

  it('rejects an already-bound initial login', () => {
    expect(() =>
      decodeBrowserAccountLogin({
        ...identity,
        deviceId: device.deviceId,
        deviceStatus: 'SUSPENDED',
      }),
    ).toThrow()
  })

  it.each([
    'accessToken',
    'tokenType',
    'deviceRecognitionCredential',
  ])('rejects exposed credential field %s', field => {
    expect(() =>
      decodeBrowserAccountSession({
        ...identity,
        [field]: 'unexpected',
      }),
    ).toThrow()
  })

  it.each([
    '',
    'a'.repeat(63),
    'A'.repeat(64),
    'z'.repeat(64),
    null,
  ])('rejects malformed session context', context => {
    expect(() =>
      decodeBrowserSessionMetadata({
        ...metadata,
        sessionContext: context,
      }),
    ).toThrow()
  })

  it.each([
    0,
    -1,
    3601,
    1.5,
    '3600',
  ])('rejects invalid session lifetime', expiresIn => {
    expect(() =>
      decodeBrowserSessionMetadata({
        ...metadata,
        expiresIn,
      }),
    ).toThrow()
  })

  it('rejects invalid expiry timestamp', () => {
    expect(() =>
      decodeBrowserSessionMetadata({
        ...metadata,
        sessionExpiresAt: 'not-a-timestamp',
      }),
    ).toThrow()
  })

  it('decodes browser device registration', () => {
    expect(
      decodeBrowserDeviceRegistration(registration),
    ).toEqual(registration)
  })

  it('rejects automatic trust during registration', () => {
    expect(() =>
      decodeBrowserDeviceRegistration({
        ...registration,
        status: 'ACTIVE',
      }),
    ).toThrow()
  })

  it('rejects exposed registration credentials', () => {
    expect(() =>
      decodeBrowserDeviceRegistration({
        ...registration,
        deviceRecognitionCredential: 'secret',
      }),
    ).toThrow()
  })

  it('rejects inconsistent rotation expiry', () => {
    expect(() =>
      decodeBrowserDeviceRegistration({
        ...registration,
        expiresAt: '2030-01-01T13:00:00.000000Z',
      }),
    ).toThrow()
  })

  it('rejects automatic verification access', () => {
    expect(() =>
      decodeBrowserDeviceBinding({
        ...binding,
        verificationAccessGranted: true,
      }),
    ).toThrow()
  })

  it('decodes recognised suspended device', () => {
    expect(
      decodeBrowserDeviceBinding(binding),
    ).toEqual(binding)
  })

  it('accepts an active recognised device', () => {
    expect(
      decodeBrowserDeviceBinding({
        ...binding,
        device: {
          ...device,
          status: 'ACTIVE',
        },
      }).device.status,
    ).toBe('ACTIVE')
  })

  it.each([
    'COMPROMISED',
    'REVOKED',
  ])('rejects unavailable device %s', status => {
    expect(() =>
      decodeBrowserDeviceBinding({
        ...binding,
        device: { ...device, status },
      }),
    ).toThrow()
  })

  it('rejects nested recognition credentials', () => {
    expect(() =>
      decodeBrowserDeviceBinding({
        ...binding,
        device: {
          ...device,
          deviceRecognitionCredential: 'secret',
        },
      }),
    ).toThrow()
  })

  it('logs in without a bearer credential', async () => {
    const test = setup(identity)

    await test.service.login({
      email: ' ALEX@example.com ',
      password: 'test-password',
    })

    const request = test.request()

    expect(request.path).toBe('/api/auth/login')
    expect(request.init.method).toBe('POST')
    expect(request.init.credentials).toBe('same-origin')

    expect(
      request.headers.has('Authorization'),
    ).toBe(false)

    expect(
      request.headers.has('X-DeepProof-Session-Context'),
    ).toBe(false)

    expect(
      JSON.parse(String(request.init.body)),
    ).toEqual({
      email: 'alex@example.com',
      password: 'test-password',
    })

    expect(test.tokenProvider).not.toHaveBeenCalled()
  })

  it('restores an initial browser session', async () => {
    const test = setup(identity)

    expect(
      await test.service.restoreSession(),
    ).toEqual(identity)

    expect(test.request().path).toBe('/api/auth/session')

    expect(
      test.request().headers.has(
        'X-DeepProof-Session-Context',
      ),
    ).toBe(false)
  })

  it('refreshes an active context-bound session', async () => {
    const test = setup(identity)

    await test.service.getSession(identity.userId)

    expect(
      test.request().headers.get(
        'X-DeepProof-Session-Context',
      ),
    ).toBe(CONTEXT)
  })

  it('rejects a different account during refresh', async () => {
    const test = setup(identity)

    await expect(
      test.service.getSession('different-user'),
    ).rejects.toMatchObject({
      info: { code: 'INVALID_RESPONSE' },
    })
  })

  it('logs out using the current context', async () => {
    const test = setup({ signedOut: true })

    await test.service.logout()

    expect(test.request().init.method).toBe('DELETE')

    expect(
      test.request().headers.get(
        'X-DeepProof-Session-Context',
      ),
    ).toBe(CONTEXT)
  })

  it('registers without returning a credential', async () => {
    const test = setup(registration, 201)

    const result = await test.service.registerDevice(
      identity.userId,
      {
        deviceName: ' Alex Laptop ',
        deviceType: 'laptop',
      },
    )

    expect(result.sessionContext).toBe(REPLACEMENT)

    expect(result).not.toHaveProperty('accessToken')

    expect(result).not.toHaveProperty(
      'deviceRecognitionCredential',
    )

    expect(
      JSON.parse(String(test.request().init.body)),
    ).toEqual({
      deviceName: 'Alex Laptop',
      deviceType: 'laptop',
    })
  })

  it('rejects cross-account registration response', async () => {
    const test = setup(registration, 201)

    await expect(
      test.service.registerDevice(
        'different-user',
        {
          deviceName: 'Alex Laptop',
          deviceType: 'laptop',
        },
      ),
    ).rejects.toMatchObject({
      info: { code: 'INVALID_RESPONSE' },
    })
  })

  it('binds using an empty body and HttpOnly cookies', async () => {
    const test = setup(binding)

    const result = await test.service.bindDevice(
      identity.userId,
    )

    expect(test.request().path).toBe(
      '/api/account/devices/bind',
    )

    expect(test.request().init.body).toBe('{}')
    expect(result.sessionContext).toBe(REPLACEMENT)
    expect(result.device.deviceId).toBe(device.deviceId)
    expect(test.tokenProvider).not.toHaveBeenCalled()
  })

  it('rejects cross-account device binding', async () => {
    const test = setup(binding)

    await expect(
      test.service.bindDevice('different-user'),
    ).rejects.toMatchObject({
      info: { code: 'INVALID_RESPONSE' },
    })
  })

  it('preserves backend recognition rejection', async () => {
    const test = setup({
      detail: {
        code: 'INVALID_DEVICE_CREDENTIAL',
        message: 'Device recognition failed.',
      },
    }, 403)

    await expect(
      test.service.bindDevice(identity.userId),
    ).rejects.toMatchObject({
      info: {
        status: 403,
        code: 'INVALID_DEVICE_CREDENTIAL',
      },
    })
  })

  it('preserves stale session context rejection', async () => {
    const test = setup({
      detail: {
        code: 'SESSION_CONTEXT_CHANGED',
        message: 'Browser session has changed.',
      },
    }, 409)

    await expect(
      test.service.getSession(identity.userId),
    ).rejects.toMatchObject({
      info: {
        status: 409,
        code: 'SESSION_CONTEXT_CHANGED',
      },
    })
  })

  it('does not send invalid login input', async () => {
    const test = setup(identity)

    await expect(
      test.service.login({
        email: 'invalid-email',
        password: 'test-password',
      }),
    ).rejects.toThrow()

    expect(test.fetcher).not.toHaveBeenCalled()
  })

  it('does not send an aborted binding request', async () => {
    const test = setup(binding)
    const controller = new AbortController()

    controller.abort()

    await expect(
      test.service.bindDevice(
        identity.userId,
        controller.signal,
      ),
    ).rejects.toThrow()

    expect(test.fetcher).not.toHaveBeenCalled()
  })
})


describe('Returning circle member browser login regression', () => {
  const returningMember = {
    ...identity,
    circleId: 'circle-existing',
    memberId: 'member-existing',
    membershipStatus: 'ACTIVE',
    deviceId: null,
    deviceStatus: null,
    circleTrustStatus: null,
    verificationAccessGranted: false,
    deviceRecognitionAvailable: true,
  }

  it('accepts an existing circle member before device binding', () => {
    const result = decodeBrowserAccountLogin(returningMember)

    expect(result.circleId).toBe('circle-existing')
    expect(result.memberId).toBe('member-existing')
    expect(result.membershipStatus).toBe('ACTIVE')
    expect(result.deviceId).toBeNull()
    expect(result.deviceRecognitionAvailable).toBe(true)
    expect(result.verificationAccessGranted).toBe(false)
  })

  it('accepts an existing member without a recognised device', () => {
    const result = decodeBrowserAccountLogin({
      ...returningMember,
      deviceRecognitionAvailable: false,
    })

    expect(result.circleId).toBe('circle-existing')
    expect(result.deviceId).toBeNull()
    expect(result.deviceRecognitionAvailable).toBe(false)
    expect(result.verificationAccessGranted).toBe(false)
  })

  it('rejects premature device binding in the login response', () => {
    expect(() =>
      decodeBrowserAccountLogin({
        ...returningMember,
        deviceId: device.deviceId,
        deviceStatus: 'ACTIVE',
      }),
    ).toThrow()
  })

  it('rejects verification access before device binding', () => {
    expect(() =>
      decodeBrowserAccountLogin({
        ...returningMember,
        verificationAccessGranted: true,
      }),
    ).toThrow()
  })

  it('rejects inconsistent circle membership metadata', () => {
    expect(() =>
      decodeBrowserAccountLogin({
        ...returningMember,
        memberId: null,
      }),
    ).toThrow()
  })

  it('accepts returning member login through the browser service', async () => {
    const { service, fetcher } = setup(returningMember)

    const result = await service.login({
      email: 'alex@example.com',
      password: 'test-password',
    })

    expect(result.circleId).toBe('circle-existing')
    expect(result.deviceId).toBeNull()
    expect(result.verificationAccessGranted).toBe(false)
    expect(fetcher).toHaveBeenCalledTimes(1)
  })
})
