import { createApiClient } from './apiClient'

import type {
  DemoAuthIdentity,
  DemoSessionResponse,
  SessionSelection,
  SignOutResponse,
} from '../types/auth'

function requireRecord(
  value: unknown,
): Record<string, unknown> {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    throw new Error('Invalid authentication response.')
  }

  return value as Record<string, unknown>
}

function requireString(value: unknown): string {
  if (
    typeof value !== 'string' ||
    value.trim().length === 0
  ) {
    throw new Error('Invalid authentication field.')
  }

  return value
}

function decodeIdentity(value: unknown): DemoAuthIdentity {
  const data = requireRecord(value)

  if (data.simulated !== true) {
    throw new Error('Invalid authentication mode.')
  }

  return {
    userId: requireString(data.userId),
    deviceId: requireString(data.deviceId),
    simulated: true,
  }
}

function decodeSession(value: unknown): DemoSessionResponse {
  const data = requireRecord(value)
  const identity = decodeIdentity(value)
  const accessToken = requireString(data.accessToken)

  if (
    accessToken.length > 256 ||
    /\s/.test(accessToken) ||
    data.tokenType !== 'Bearer' ||
    typeof data.expiresIn !== 'number' ||
    !Number.isSafeInteger(data.expiresIn) ||
    data.expiresIn <= 0
  ) {
    throw new Error('Invalid session response.')
  }

  return {
    ...identity,
    accessToken,
    tokenType: 'Bearer',
    expiresIn: data.expiresIn,
  }
}

function decodeSignOut(value: unknown): SignOutResponse {
  const data = requireRecord(value)

  if (data.signedOut !== true) {
    throw new Error('Invalid sign-out response.')
  }

  return { signedOut: true }
}

export async function selectDemoSession(
  selection: SessionSelection,
  previousToken: string | null,
  signal: AbortSignal,
): Promise<DemoSessionResponse> {
  const client = createApiClient(() => previousToken)

  return client.request(
    '/api/demo/session',
    value => {
      const session = decodeSession(value)

      if (
        session.userId !== selection.userId ||
        session.deviceId !== selection.deviceId
      ) {
        throw new Error('Session identity mismatch.')
      }

      return session
    },
    {
      method: 'POST',
      body: selection,
      authenticated: previousToken !== null,
      expectedStatus: 200,
      signal,
    },
  )
}

export async function getDemoIdentity(
  token: string,
  signal: AbortSignal,
): Promise<DemoAuthIdentity> {
  const client = createApiClient(() => token)

  return client.request(
    '/api/demo/session',
    decodeIdentity,
    {
      expectedStatus: 200,
      signal,
    },
  )
}

export async function revokeDemoSession(
  token: string,
  signal: AbortSignal,
): Promise<SignOutResponse> {
  const client = createApiClient(() => token)

  return client.request(
    '/api/demo/session',
    decodeSignOut,
    {
      method: 'DELETE',
      expectedStatus: 200,
      signal,
    },
  )
}
