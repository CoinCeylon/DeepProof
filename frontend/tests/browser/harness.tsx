import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import { MemoryRouter } from 'react-router'

import { AuthContext } from '../../src/context/AuthContext'

import type {
  AuthContextValue,
} from '../../src/context/AuthContext'

import type {
  AuthIdentity,
} from '../../src/types/auth'

import {
  createApiClient,
} from '../../src/services/apiClient'

import {
  AppRouter,
} from '../../src/routes/AppRouter'

import '../../src/index.css'

const params = new URLSearchParams(
  window.location.search,
)

const signedOut =
  params.get('signedOut') === 'true'

const initialPath =
  params.get('path') ?? '/dashboard'

const identity: AuthIdentity = {
  userId: 'browser_test_user',
  deviceId: 'browser_test_device',
  simulated: true,
}

// Isolated browser-test fixtures.
// Never imported by the production application.

const timestamp = '2026-12-04T10:00:00Z'
const fixtureToken = 'browser_test_fixture_token'

const fixtureMember = {
  memberId: 'browser_test_member',
  circleId: 'browser_test_circle',
  userId: identity.userId,
  fullName: 'Browser Test Member',
  status: 'ACTIVE',
  roles: ['MEMBER'],
  permissions: [],
  joinedAt: timestamp,
  updatedAt: timestamp,
}

const fixtureDevice = {
  deviceId: identity.deviceId,
  ownerId: identity.userId,
  ownerName: fixtureMember.fullName,
  deviceName: 'Browser Test Laptop',
  deviceType: 'laptop',
  status: 'ACTIVE',
  registeredAt: timestamp,
  lastUsed: null,
  compromisedAt: null,
  trustedNow: true,
}

const fixtureCircle = {
  circleId: fixtureMember.circleId,
  circleName: 'Browser Test Family',
  members: [fixtureMember],
  devices: [fixtureDevice],
  currentUserId: identity.userId,
  currentDeviceId: identity.deviceId,
  canAdvanceTime: false,
}

function jsonResponse(
  value: unknown,
  status = 200,
): Response {
  return new Response(
    JSON.stringify(value),
    {
      status,
      headers: {
        'Content-Type': 'application/json',
      },
    },
  )
}

const fixtureFetch: typeof fetch = async (input, init) => {
  init?.signal?.throwIfAborted()

  const url = new URL(
    input instanceof Request ? input.url : String(input),
    window.location.origin,
  )

  if (
    url.origin !== window.location.origin ||
    (init?.method ?? 'GET') !== 'GET'
  ) {
    return jsonResponse(
      { detail: 'Unsupported browser test operation.' },
      405,
    )
  }

  if (url.pathname === '/api/demo/identities') {
    return jsonResponse({
      simulated: true,
      identities: [{
        userId: identity.userId,
        fullName: fixtureMember.fullName,
        deviceId: identity.deviceId,
        deviceName: fixtureDevice.deviceName,
      }],
    })
  }

  const headers = new Headers(init?.headers)

  if (
    signedOut ||
    headers.get('Authorization') !== `Bearer ${fixtureToken}`
  ) {
    return jsonResponse(
      { detail: 'Authentication required.' },
      401,
    )
  }

  switch (url.pathname) {
    case '/api/demo/circle':
      return jsonResponse(fixtureCircle)

    case '/api/time':
      return jsonResponse({
        now: timestamp,
        simulated: true,
      })

    default:
      return jsonResponse(
        { detail: 'No browser fixture for this operation.' },
        404,
      )
  }
}

const auth: AuthContextValue = {
  identity: signedOut ? null : identity,

  status: signedOut
    ? 'signed-out'
    : 'authenticated',

  isAuthenticated: !signedOut,

  sessionVersion: 1,

  sessionSignal:
    new AbortController().signal,

  apiClient: createApiClient(
    () => signedOut ? null : fixtureToken,
    fixtureFetch,
  ),

  selectIdentity: async () => {
    throw new Error(
      'Authentication operations are disabled in layout tests.',
    )
  },

  refreshIdentity: async () => identity,

  signOut: async () => {
    throw new Error(
      'Sign-out is disabled in layout tests.',
    )
  },
}

createRoot(
  document.getElementById('root')!,
).render(
  <StrictMode>
    <AuthContext.Provider value={auth}>
      <MemoryRouter initialEntries={[initialPath]}>
        <AppRouter />
      </MemoryRouter>
    </AuthContext.Provider>
  </StrictMode>,
)
