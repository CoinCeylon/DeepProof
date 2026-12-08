
import { createContext } from 'react'

import type { ApiClient } from '../services/apiClient'

import type {
  AuthIdentity,
  AuthStatus,
  SessionSelection,
} from '../types/auth'

import type {
  AccountLoginInput,
  DeviceRegistrationInput,
} from '../services/accountLifecycleApi'

import type {
  AccountRegisteredDevice,
} from '../types/accountFoundation'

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

  loginAccount(
    input: AccountLoginInput,
    signal?: AbortSignal,
  ): Promise<void>

   registerAccountDevice(
    input: DeviceRegistrationInput,
    signal?: AbortSignal,
  ): Promise<AccountRegisteredDevice>

  bindAccountDevice(
    deviceId: string,
    signal?: AbortSignal,
  ): Promise<AccountRegisteredDevice>

  refreshIdentity(): Promise<AuthIdentity>

  invalidateSession(): void

  signOut(): Promise<void>
}

export const AuthContext =
  createContext<AuthContextValue | null>(null)
