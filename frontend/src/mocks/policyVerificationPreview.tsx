import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Routes, Route } from 'react-router'

import { AuthContext } from '../context/AuthContext'
import type { AuthContextValue } from '../context/AuthContext'
import { createApiClient } from '../services/apiClient'
import { AppLayout } from '../components/layout/AppLayout'
import { ProfilePage } from '../pages/ProfilePage'
import { CircleRulesPage } from '../pages/CircleRulesPage'

import '../index.css'

const unavailable = async (): Promise<never> => {
  throw new Error('Unavailable in development preview.')
}

const auth: AuthContextValue = {
  identity: null,
  status: 'signed-out',
  isAuthenticated: false,
  sessionVersion: 0,
  sessionSignal: new AbortController().signal,
  apiClient: createApiClient(() => null),
  loginAccount: async () => {},
  registerAccountDevice: unavailable,
  bindAccountDevice: unavailable,
  refreshIdentity: unavailable,
  invalidateSession: () => {},
  selectIdentity: async () => {},
  signOut: async () => {},
}

const rulesMode =
  new URLSearchParams(window.location.search)
    .get('screen') === 'rules'

const root = document.getElementById('root')

if (import.meta.env.DEV && root) {
  createRoot(root).render(
    <StrictMode>
      <AuthContext.Provider value={auth}>
        <MemoryRouter
          initialEntries={[
            rulesMode ? '/circle/rules' : '/profile',
          ]}
        >
          <Routes>
            <Route element={<AppLayout />}>
              <Route
                path="/profile"
                element={
                  <ProfilePage
                    preview
                    presentation={{
                      fullName: 'Alex Morgan',
                      email: 'alex@example.com',
                      credentialStatus: 'READY',
                      canEditProfile: true,
                      canChangePassword: true,
                    }}
                  />
                }
              />
              <Route
                path="/circle/rules"
                element={<CircleRulesPage />}
              />
            </Route>
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </StrictMode>,
  )
}