import type { ReactNode } from 'react'
import { AuthContext } from '../context/AuthContext'
import type { AuthContextValue } from '../context/AuthContext'
import { createApiClient } from '../services/apiClient'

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

export function PreviewAuthProvider({
  children,
}: {
  children: ReactNode
}) {
  if (!import.meta.env.DEV) {
    throw new Error('Development preview only.')
  }

  return (
    <AuthContext.Provider value={auth}>
      {children}
    </AuthContext.Provider>
  )
}