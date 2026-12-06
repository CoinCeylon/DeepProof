export interface SessionSelection {
  userId: string
  deviceId: string
}

export interface AuthIdentity {
  readonly userId: string
  readonly deviceId: string
  readonly simulated: true
}

export interface DemoSessionResponse extends AuthIdentity {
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
