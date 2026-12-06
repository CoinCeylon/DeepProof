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

const auth: AuthContextValue = {
  identity: signedOut ? null : identity,

  status: signedOut
    ? 'signed-out'
    : 'authenticated',

  isAuthenticated: !signedOut,

  sessionVersion: 1,

  sessionSignal:
    new AbortController().signal,

  apiClient: createApiClient(() => null),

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
