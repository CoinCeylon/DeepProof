import { createContext } from 'react'

import type { ApiClient } from '../services/apiClient'

import type {
  AuthIdentity,
  AuthStatus,
  SessionSelection,
} from '../types/auth'

export interface AuthContextValue {
  readonly identity: AuthIdentity | null
  readonly status: AuthStatus
  readonly isAuthenticated: boolean
  readonly sessionVersion: number
  readonly sessionSignal: AbortSignal
  readonly apiClient: ApiClient

  selectIdentity(
    selection: SessionSelection,
  ): Promise<void>

  refreshIdentity(): Promise<AuthIdentity>

  signOut(): Promise<void>
}

export const AuthContext =
  createContext<AuthContextValue | null>(null)
