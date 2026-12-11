import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import {
  MemoryRouter,
  Routes,
  Route,
  Navigate,
} from 'react-router'

import { AuthContext } from './context/AuthContext'
import type { AuthContextValue } from './context/AuthContext'
import { createApiClient } from './services/apiClient'
import { AppLayout } from './components/layout/AppLayout'
import { AccountCirclePreview } from './components/foundation/AccountCirclePreview'

import './index.css'
import './styles/dashboard.css'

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

const root = document.getElementById('root')

if (import.meta.env.DEV && root) {
  createRoot(root).render(
    <StrictMode>
      <AuthContext.Provider value={auth}>
        <MemoryRouter initialEntries={['/circle/members']}>
          <Routes>
            <Route element={<AppLayout />}>
              <Route
                path="/circle"
                element={<Navigate to="/circle/members" replace />}
              />
              <Route
                path="/circle/*"
                element={<AccountCirclePreview />}
              />
              <Route
                path="*"
                element={
                  <div style={{ padding: '24px' }}>
                    <h2>Circle Management Preview</h2>
                    <p>
                      Other application screens are not mounted
                      in this development preview.
                    </p>
                    <a href="/account-circle-preview.html">
                      Return to Circle preview
                    </a>
                  </div>
                }
              />
            </Route>
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </StrictMode>,
  )
}