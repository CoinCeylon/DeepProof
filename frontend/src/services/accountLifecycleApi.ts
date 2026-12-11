import type { ApiClient } from './apiClient'

import type {
  AccountFoundationIdentity,
  AccountRegisteredDevice,
  AccountDeviceType,
} from '../types/accountFoundation'

import {
  accountRecord,
  accountString,
  accountBoolean,
  accountEnum,
  accountTimestamp,
  decodeAccountIdentity,
  decodeRegisteredDevice,
} from '../utils/accountFoundationValidators'

import {
  decodeRegisteredAccount,
} from './accountRegistrationApi'

import type {
  RegisteredAccount,
} from './accountRegistrationApi'

export interface AccountLoginInput {
  email: string
  password: string
}

export interface DeviceRegistrationInput {
  deviceName: string
  deviceType: AccountDeviceType
}

export interface AccountLoginResponse
  extends RegisteredAccount {
  accessToken: string
  tokenType: 'Bearer'
  expiresIn: number
}

export interface AccountSessionResponse
  extends AccountFoundationIdentity {
  fullName: string
  email: string
  emailVerified: boolean
}

interface RotatedSession {
  accessToken: string
  tokenType: 'Bearer'
  expiresAt: string
  verificationAccessGranted: false
}

export interface DeviceRegistrationResponse
  extends AccountRegisteredDevice,
    RotatedSession {
  publicKey: string
  registrationStatus: 'REGISTERED'
  deviceRecognitionCredential: string
  circleTrustStatus: 'NOT_APPROVED'
}

export interface DeviceBindingResponse
  extends RotatedSession {
  device: AccountRegisteredDevice
}

const DEVICE_TYPES = [
  'mobile',
  'tablet',
  'desktop',
  'laptop',
  'other',
] as const

function identifier(value: unknown): string {
  const id = accountString(value)

  if (!/^[A-Za-z0-9_-]{1,128}$/.test(id)) {
    throw new Error('Invalid account identifier.')
  }

  return id
}

function token(value: unknown): string {
  const result = accountString(value)

  if (
    result.length > 256 ||
    (
      /\s/.test(result) ||
      Array.from(result).some(character => {
        const code = character.charCodeAt(0)
        return code <= 31 || code === 127
      })
    )
  ) {
    throw new Error('Invalid account session token.')
  }

  return result
}

function recognitionCredential(
  value: unknown,
): string {
  const result = accountString(value)

  if (!/^[A-Za-z0-9_-]{43}$/.test(result)) {
    throw new Error(
      'Invalid device recognition credential.',
    )
  }

  return result
}

function decodeBearer(
  value: unknown,
): 'Bearer' {
  if (value !== 'Bearer') {
    throw new Error('Invalid account token type.')
  }

  return 'Bearer'
}

function requireFalse(
  value: unknown,
): false {
  if (value !== false) {
    throw new Error(
      'Unexpected verification access.',
    )
  }

  return false
}

function decodeRotatedSession(
  data: Record<string, unknown>,
): RotatedSession {
  return {
    accessToken: token(data.accessToken),
    tokenType: decodeBearer(data.tokenType),
    expiresAt: accountTimestamp(data.expiresAt),
    verificationAccessGranted: requireFalse(
      data.verificationAccessGranted,
    ),
  }
}

export function decodeAccountLogin(
  value: unknown,
): AccountLoginResponse {
  const data = accountRecord(value)

  const account = decodeRegisteredAccount(data)

  if (
    typeof data.expiresIn !== 'number' ||
    !Number.isSafeInteger(data.expiresIn) ||
    data.expiresIn <= 0 ||
    data.expiresIn > 3600
  ) {
    throw new Error(
      'Invalid account session lifetime.',
    )
  }

  identifier(account.userId)

  return {
    ...account,
    accessToken: token(data.accessToken),
    tokenType: decodeBearer(data.tokenType),
    expiresIn: data.expiresIn,
  }
}

export function decodeAccountSession(
  value: unknown,
): AccountSessionResponse {
  const data = accountRecord(value)

  const identity = decodeAccountIdentity(data)

  identifier(identity.userId)

  return {
    ...identity,
    fullName: accountString(data.fullName),
    email: accountString(data.email),
    emailVerified: accountBoolean(
      data.emailVerified,
    ),
  }
}

export function decodeAccountLogout(
  value: unknown,
): { signedOut: true } {
  const data = accountRecord(value)

  if (data.signedOut !== true) {
    throw new Error(
      'Account logout was not confirmed.',
    )
  }

  return { signedOut: true }
}

export function decodeDeviceRegistration(
  value: unknown,
): DeviceRegistrationResponse {
  const data = accountRecord(value)

  const device = decodeRegisteredDevice(data)

  if (
    data.registrationStatus !== 'REGISTERED' ||
    data.circleTrustStatus !== 'NOT_APPROVED' ||
    device.status !== 'SUSPENDED' ||
    device.compromisedAt !== null
  ) {
    throw new Error(
      'Invalid new device registration state.',
    )
  }

  return {
    ...device,
    ...decodeRotatedSession(data),

    publicKey: accountString(data.publicKey),

    registrationStatus: 'REGISTERED',

    deviceRecognitionCredential:
      recognitionCredential(
        data.deviceRecognitionCredential,
      ),

    circleTrustStatus: 'NOT_APPROVED',
  }
}

export function decodeDeviceBinding(
  value: unknown,
): DeviceBindingResponse {
  const data = accountRecord(value)

  const device = decodeRegisteredDevice(
    data.device,
  )

  if (
    device.status === 'COMPROMISED' ||
    device.status === 'REVOKED' ||
    device.compromisedAt !== null
  ) {
    throw new Error(
      'Unavailable device binding response.',
    )
  }

  return {
    ...decodeRotatedSession(data),
    device,
  }
}

export function createAccountLifecycleService(
  client: ApiClient,
) {
  return {
    async login(
      input: AccountLoginInput,
      signal?: AbortSignal,
    ): Promise<AccountLoginResponse> {
      const email =
        input.email.trim().toLowerCase()

      if (
        email.length > 254 ||
        !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)
      ) {
        throw new Error(
          'Enter a valid email address.',
        )
      }

      if (
        !input.password ||
        Array.from(input.password).length > 256
      ) {
        throw new Error(
          'Enter a valid password.',
        )
      }

      return client.request(
        '/api/auth/login',
        decodeAccountLogin,
        {
          method: 'POST',
          authenticated: false,
          expectedStatus: 200,
          body: {
            email,
            password: input.password,
          },
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },

    async getSession(
      userId: string,
      signal?: AbortSignal,
    ): Promise<AccountSessionResponse> {
      const expectedUser = identifier(userId)

      return client.request(
        '/api/auth/session',
        value => {
          const result =
            decodeAccountSession(value)

          if (result.userId !== expectedUser) {
            throw new Error(
              'Account session identity mismatch.',
            )
          }

          return result
        },
        {
          expectedStatus: 200,
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },

    async logout(
      signal?: AbortSignal,
    ) {
      return client.request(
        '/api/auth/session',
        decodeAccountLogout,
        {
          method: 'DELETE',
          expectedStatus: 200,
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },

    async registerDevice(
      userId: string,
      input: DeviceRegistrationInput,
      signal?: AbortSignal,
    ): Promise<DeviceRegistrationResponse> {
      const owner = identifier(userId)

      const deviceName = input.deviceName.trim()

      if (
        !deviceName ||
        Array.from(deviceName).length > 100
      ) {
        throw new Error(
          'Enter a device name of 1 to 100 characters.',
        )
      }

      const deviceType = accountEnum(
        input.deviceType,
        DEVICE_TYPES,
      )

      return client.request(
        '/api/account/devices/register',
        value => {
          const result =
            decodeDeviceRegistration(value)

          if (
            result.ownerId !== owner ||
            result.deviceName !== deviceName ||
            result.deviceType !== deviceType
          ) {
            throw new Error(
              'Device registration identity mismatch.',
            )
          }

          return result
        },
        {
          method: 'POST',
          expectedStatus: 201,
          body: {
            deviceName,
            deviceType,
          },
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },

    async bindDevice(
      userId: string,
      deviceId: string,
      deviceRecognitionCredential: string,
      signal?: AbortSignal,
    ): Promise<DeviceBindingResponse> {
      const owner = identifier(userId)

      const id = identifier(deviceId)

      const credential =
        recognitionCredential(
          deviceRecognitionCredential,
        )

      return client.request(
        '/api/account/devices/bind',
        value => {
          const result =
            decodeDeviceBinding(value)

          if (
            result.device.ownerId !== owner ||
            result.device.deviceId !== id
          ) {
            throw new Error(
              'Device binding identity mismatch.',
            )
          }

          return result
        },
        {
          method: 'POST',
          expectedStatus: 200,
          body: {
            deviceId: id,
            deviceRecognitionCredential:
              credential,
          },
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },
  }
}

export type AccountLifecycleService =
  ReturnType<typeof createAccountLifecycleService>


// Browser account lifecycle.
// Credentials are held exclusively in HttpOnly cookies.
// Session context is not a bearer credential.

export interface BrowserSessionMetadata {
  sessionContext: string
  sessionExpiresAt: string
  expiresIn: number
}

export interface BrowserAccountSessionResponse
  extends AccountSessionResponse,
    BrowserSessionMetadata {
  deviceRecognitionAvailable: boolean
}

interface BrowserRotatedSession
  extends BrowserSessionMetadata {
  expiresAt: string
  verificationAccessGranted: false
}

export interface BrowserDeviceRegistrationResponse
  extends AccountRegisteredDevice,
    BrowserRotatedSession {
  publicKey: string
  registrationStatus: 'REGISTERED'
  circleTrustStatus: 'NOT_APPROVED'
}

export interface BrowserDeviceBindingResponse
  extends BrowserRotatedSession {
  device: AccountRegisteredDevice
}

function rejectExposedBrowserCredentials(
  data: Record<string, unknown>,
): void {
  for (const field of [
    'accessToken',
    'tokenType',
    'deviceRecognitionCredential',
  ]) {
    if (Object.prototype.hasOwnProperty.call(data, field)) {
      throw new Error(
        'Unexpected browser authentication credential.',
      )
    }
  }
}

export function decodeBrowserSessionMetadata(
  value: unknown,
): BrowserSessionMetadata {
  const data = accountRecord(value)

  rejectExposedBrowserCredentials(data)

  const sessionContext = accountString(
    data.sessionContext,
  )

  if (!/^[0-9a-f]{64}$/.test(sessionContext)) {
    throw new Error('Invalid browser session context.')
  }

  const sessionExpiresAt = accountTimestamp(
    data.sessionExpiresAt,
  )

  const expiresIn = data.expiresIn

  if (
    typeof expiresIn !== 'number' ||
    !Number.isSafeInteger(expiresIn) ||
    expiresIn <= 0 ||
    expiresIn > 3600
  ) {
    throw new Error('Invalid browser session lifetime.')
  }

  return {
    sessionContext,
    sessionExpiresAt,
    expiresIn,
  }
}

export function decodeBrowserAccountSession(
  value: unknown,
): BrowserAccountSessionResponse {
  const data = accountRecord(value)

  return {
    ...decodeAccountSession(data),
    ...decodeBrowserSessionMetadata(data),
    deviceRecognitionAvailable: accountBoolean(
      data.deviceRecognitionAvailable,
    ),
  }
}

export function decodeBrowserAccountLogin(
  value: unknown,
): BrowserAccountSessionResponse {
  const result = decodeBrowserAccountSession(value)

  if (
    result.deviceId !== null ||
    result.verificationAccessGranted
  ) {
    throw new Error(
      'Unexpected initial browser login identity.',
    )
  }

  return result
}

function decodeBrowserRotation(
  data: Record<string, unknown>,
): BrowserRotatedSession {
  const metadata = decodeBrowserSessionMetadata(data)

  const expiresAt = accountTimestamp(
    data.expiresAt,
  )

  if (expiresAt !== metadata.sessionExpiresAt) {
    throw new Error('Inconsistent session expiry.')
  }

  return {
    ...metadata,
    expiresAt,
    verificationAccessGranted: requireFalse(
      data.verificationAccessGranted,
    ),
  }
}

export function decodeBrowserDeviceRegistration(
  value: unknown,
): BrowserDeviceRegistrationResponse {
  const data = accountRecord(value)
  const device = decodeRegisteredDevice(data)

  if (
    data.registrationStatus !== 'REGISTERED' ||
    data.circleTrustStatus !== 'NOT_APPROVED' ||
    device.status !== 'SUSPENDED' ||
    device.compromisedAt !== null
  ) {
    throw new Error(
      'Invalid browser device registration state.',
    )
  }

  return {
    ...device,
    ...decodeBrowserRotation(data),
    publicKey: accountString(data.publicKey),
    registrationStatus: 'REGISTERED',
    circleTrustStatus: 'NOT_APPROVED',
  }
}

export function decodeBrowserDeviceBinding(
  value: unknown,
): BrowserDeviceBindingResponse {
  const data = accountRecord(value)
  const device = decodeRegisteredDevice(data.device)

  rejectExposedBrowserCredentials(
    accountRecord(data.device),
  )

  if (
    !['ACTIVE', 'SUSPENDED'].includes(device.status) ||
    device.compromisedAt !== null
  ) {
    throw new Error('Unavailable recognised device.')
  }

  return {
    ...decodeBrowserRotation(data),
    device,
  }
}

export function createBrowserAccountLifecycleService(
  client: ApiClient,
) {
  return {
    async login(
      input: AccountLoginInput,
      signal?: AbortSignal,
    ): Promise<BrowserAccountSessionResponse> {
      const email = input.email.trim().toLowerCase()

      if (
        email.length > 254 ||
        !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)
      ) {
        throw new Error('Enter a valid email address.')
      }

      if (
        !input.password ||
        Array.from(input.password).length > 256
      ) {
        throw new Error('Enter a valid password.')
      }

      return client.request(
        '/api/auth/login',
        decodeBrowserAccountLogin,
        {
          method: 'POST',
          authenticated: false,
          expectedStatus: 200,
          body: {
            email,
            password: input.password,
          },
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },

    // Only for initial application bootstrap.
    // Active sessions must use context-bound getSession.
    async restoreSession(
      signal?: AbortSignal,
    ): Promise<BrowserAccountSessionResponse> {
      return client.request(
        '/api/auth/session',
        decodeBrowserAccountSession,
        {
          method: 'GET',
          authenticated: false,
          expectedStatus: 200,
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },

    async getSession(
      userId: string,
      signal?: AbortSignal,
    ): Promise<BrowserAccountSessionResponse> {
      const expectedUser = identifier(userId)

      return client.request(
        '/api/auth/session',
        value => {
          const result = decodeBrowserAccountSession(value)

          if (result.userId !== expectedUser) {
            throw new Error('Account session identity mismatch.')
          }

          return result
        },
        {
          expectedStatus: 200,
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },

    async logout(signal?: AbortSignal) {
      return client.request(
        '/api/auth/session',
        decodeAccountLogout,
        {
          method: 'DELETE',
          expectedStatus: 200,
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },

    async registerDevice(
      userId: string,
      input: DeviceRegistrationInput,
      signal?: AbortSignal,
    ): Promise<BrowserDeviceRegistrationResponse> {
      const owner = identifier(userId)
      const deviceName = input.deviceName.trim()

      if (
        !deviceName ||
        Array.from(deviceName).length > 100
      ) {
        throw new Error(
          'Enter a device name of 1 to 100 characters.',
        )
      }

      const deviceType = accountEnum(
        input.deviceType,
        DEVICE_TYPES,
      )

      return client.request(
        '/api/account/devices/register',
        value => {
          const result =
            decodeBrowserDeviceRegistration(value)

          if (
            result.ownerId !== owner ||
            result.deviceName !== deviceName ||
            result.deviceType !== deviceType
          ) {
            throw new Error(
              'Device registration identity mismatch.',
            )
          }

          return result
        },
        {
          method: 'POST',
          expectedStatus: 201,
          body: {
            deviceName,
            deviceType,
          },
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },

    async bindDevice(
      userId: string,
      signal?: AbortSignal,
    ): Promise<BrowserDeviceBindingResponse> {
      const owner = identifier(userId)

      return client.request(
        '/api/account/devices/bind',
        value => {
          const result = decodeBrowserDeviceBinding(value)

          if (result.device.ownerId !== owner) {
            throw new Error('Device binding identity mismatch.')
          }

          return result
        },
        {
          method: 'POST',
          expectedStatus: 200,
          body: {},
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },
  }
}

export type BrowserAccountLifecycleService =
  ReturnType<typeof createBrowserAccountLifecycleService>
