import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Routes, Route } from 'react-router'

import { AuthContext } from '../context/AuthContext'
import type { AuthContextValue } from '../context/AuthContext'
import { createApiClient } from '../services/apiClient'
import { AppLayout } from '../components/layout/AppLayout'

import { CorroborationPreview } from './consolidatedCorroborationPreview'
import { ReceiptPreview } from './consolidatedReceiptPreview'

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

const receiptMode =
  new URLSearchParams(window.location.search)
    .get('screen') === 'receipts'

const root = document.getElementById('root')

if (import.meta.env.DEV && root) {
  createRoot(root).render(
    <StrictMode>
      <AuthContext.Provider value={auth}>
        <MemoryRouter
          initialEntries={[
            receiptMode ? '/receipts' : '/inbox',
          ]}
        >
          <Routes>
            <Route element={<AppLayout />}>
              <Route
                path="/inbox/*"
                element={<CorroborationPreview />}
              />
              <Route
                path="/receipts/*"
                element={<ReceiptPreview />}
              />
            </Route>
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </StrictMode>,
  )
}