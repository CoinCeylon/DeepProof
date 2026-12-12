
import type {
  AccountFoundationIdentity,
} from './accountFoundation'

export interface SessionSelection {
  userId: string
  deviceId: string
}

export interface DemoAuthIdentity {
  readonly userId: string
  readonly deviceId: string
  readonly simulated: true
}

export interface AccountAuthIdentity
  extends AccountFoundationIdentity {
  readonly fullName: string
  readonly email: string
  readonly emailVerified: boolean
}

export type AuthIdentity =
  | DemoAuthIdentity
  | AccountAuthIdentity

export interface DemoSessionResponse
  extends DemoAuthIdentity {
  readonly accessToken: string
  readonly tokenType: 'Bearer'
  readonly expiresIn: number
}

export interface SignOutResponse {
  readonly signedOut: true
}

export type AuthStatus =
  | 'signed-out'
  | 'switching'
  | 'authenticated'
  | 'signing-out'
