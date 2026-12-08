import { describe, expect, it } from 'vitest'

import {
  decodeAccountLogin,
  decodeAccountSession,
  decodeAccountLogout,
  decodeDeviceRegistration,
  decodeDeviceBinding,
} from '../../src/services/accountLifecycleApi'

const NOW = '2026-12-04T10:00:00.123456Z'
const EXPIRY = '2026-12-04T11:00:00.123456Z'

const account = {
  userId: 'user_preview',
  fullName: 'Preview User',
  email: 'preview@example.com',
  emailVerified: false,
  deviceId: null,
  circleId: null,
  simulated: false,
}

const login = {
  ...account,
  accessToken: 'fictional_access_token',
  tokenType: 'Bearer',
  expiresIn: 3600,
}

const session = {
  ...account,
  memberId: null,
  membershipStatus: null,
  deviceStatus: null,
  circleTrustStatus: null,
  verificationAccessGranted: false,
}

const device = {
  deviceId: 'dev_preview',
  ownerId: account.userId,
  deviceName: 'Preview laptop',
  deviceType: 'laptop',
  status: 'SUSPENDED',
  registeredAt: NOW,
  lastUsed: null,
  compromisedAt: null,
}

const rotatedSession = {
  accessToken: 'fictional_rotated_token',
  tokenType: 'Bearer',
  expiresAt: EXPIRY,
  verificationAccessGranted: false,
}

const registration = {
  ...device,
  ...rotatedSession,
  publicKey: 'a'.repeat(64),
  registrationStatus: 'REGISTERED',
  deviceRecognitionCredential: 'A'.repeat(43),
  circleTrustStatus: 'NOT_APPROVED',
}

const binding = {
  ...rotatedSession,
  device,
}

describe('Account lifecycle response contracts', () => {
  it('decodes a real-account login response', () => {
    const result = decodeAccountLogin(login)

    expect(result.userId).toBe(account.userId)
    expect(result.simulated).toBe(false)
    expect(result.accessToken).toBe(login.accessToken)
    expect(result.deviceId).toBeNull()
  })

  it.each([
    '',
    ' ',
    'invalid token',
    'token\n',
    'token\u0000',
    'token\u007f',
    'a'.repeat(257),
  ])('rejects malformed session tokens: %j', accessToken => {
    expect(() =>
      decodeAccountLogin({
        ...login,
        accessToken,
      }),
    ).toThrow()
  })

  it.each([
    0,
    -1,
    1.5,
    3601,
    '3600',
    null,
  ])('rejects invalid session lifetimes: %j', expiresIn => {
    expect(() =>
      decodeAccountLogin({
        ...login,
        expiresIn,
      }),
    ).toThrow()
  })

  it('rejects a non-Bearer token type', () => {
    expect(() =>
      decodeAccountLogin({
        ...login,
        tokenType: 'Basic',
      }),
    ).toThrow()
  })

  it('rejects simulated account login', () => {
    expect(() =>
      decodeAccountLogin({
        ...login,
        simulated: true,
      }),
    ).toThrow()
  })

  it('decodes an account without a registered device', () => {
    const result = decodeAccountSession(session)

    expect(result.deviceId).toBeNull()
    expect(result.circleId).toBeNull()
    expect(result.verificationAccessGranted).toBe(false)
  })

  it('rejects unsupported verification access', () => {
    expect(() =>
      decodeAccountSession({
        ...session,
        verificationAccessGranted: true,
      }),
    ).toThrow()
  })

  it('decodes confirmed logout', () => {
    expect(
      decodeAccountLogout({ signedOut: true }),
    ).toEqual({ signedOut: true })
  })

  it.each([false, 'true', null])(
    'rejects unconfirmed logout: %j',
    signedOut => {
      expect(() =>
        decodeAccountLogout({ signedOut }),
      ).toThrow()
    },
  )

  it('preserves the registration recognition credential', () => {
    const result = decodeDeviceRegistration(registration)

    expect(result.deviceRecognitionCredential)
      .toBe(registration.deviceRecognitionCredential)

    expect(result.accessToken)
      .toBe(rotatedSession.accessToken)

    expect(result.expiresAt).toBe(EXPIRY)
    expect(result.status).toBe('SUSPENDED')
    expect(result.circleTrustStatus).toBe('NOT_APPROVED')
    expect(result.verificationAccessGranted).toBe(false)
  })

  it.each([
    '',
    'invalid',
    'A'.repeat(42),
    'A'.repeat(44),
    '+'.repeat(43),
  ])('rejects malformed recognition credentials: %j', credential => {
    expect(() =>
      decodeDeviceRegistration({
        ...registration,
        deviceRecognitionCredential: credential,
      }),
    ).toThrow()
  })

  it('rejects automatic trust during device registration', () => {
    expect(() =>
      decodeDeviceRegistration({
        ...registration,
        circleTrustStatus: 'TRUSTED',
      }),
    ).toThrow()
  })

  it('rejects automatic verification access after registration', () => {
    expect(() =>
      decodeDeviceRegistration({
        ...registration,
        verificationAccessGranted: true,
      }),
    ).toThrow()
  })

  it('rejects an unexpectedly active newly registered device', () => {
    expect(() =>
      decodeDeviceRegistration({
        ...registration,
        status: 'ACTIVE',
      }),
    ).toThrow()
  })

  it('decodes a returning-device binding without a new recognition credential', () => {
    const result = decodeDeviceBinding(binding)

    expect(result.device.deviceId).toBe(device.deviceId)
    expect(result.device.ownerId).toBe(device.ownerId)
    expect(result.accessToken).toBe(rotatedSession.accessToken)
    expect(result.expiresAt).toBe(EXPIRY)
    expect(result.verificationAccessGranted).toBe(false)

    expect(result).not.toHaveProperty(
      'deviceRecognitionCredential',
    )
  })

  it.each(['COMPROMISED', 'REVOKED'])(
    'rejects unavailable returning devices: %s',
    status => {
      expect(() =>
        decodeDeviceBinding({
          ...binding,
          device: {
            ...device,
            status,
          },
        }),
      ).toThrow()
    },
  )

  it('rejects verification access inferred from device binding', () => {
    expect(() =>
      decodeDeviceBinding({
        ...binding,
        verificationAccessGranted: true,
      }),
    ).toThrow()
  })

  it('rejects invalid rotated session expiry', () => {
    expect(() =>
      decodeDeviceBinding({
        ...binding,
        expiresAt: 'invalid',
      }),
    ).toThrow()
  })
})
