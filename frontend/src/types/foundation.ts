/**
 * DeepProof - Person 1 foundation response contracts.
 *
 * Authentication is owned by the shared AuthProvider.
 * These contracts do not contain access tokens.
 */

export interface IdentityChoice {
  userId: string
  fullName: string
  deviceId: string
  deviceName: string
}

export interface IdentityChoicesResponse {
  simulated: true
  identities: IdentityChoice[]
}

export interface CircleMember {
  memberId: string
  circleId: string
  userId: string
  fullName: string
  status: string
  roles: string[]
  permissions: string[]
  joinedAt: string | null
  updatedAt: string
}

export type DeviceStatus =
  | 'ACTIVE'
  | 'SUSPENDED'
  | 'COMPROMISED'
  | 'REVOKED'

export interface RegisteredDevice {
  deviceId: string
  ownerId: string
  deviceName: string
  deviceType: string
  status: DeviceStatus
  registeredAt: string
  lastUsed: string | null
  compromisedAt: string | null
}

export interface CircleDevice extends RegisteredDevice {
  ownerName: string
  trustedNow: boolean
}

export interface CircleView {
  circleId: string
  circleName: string
  members: CircleMember[]
  devices: CircleDevice[]
  currentUserId: string
  currentDeviceId: string
  canAdvanceTime: boolean
}

export interface ClockView {
  now: string
  simulated: true
}

export type AdvanceMinutes = 1 | 5 | 10

export interface CompromiseResponse {
  device: RegisteredDevice
  changed: boolean
  sessionInvalidated: boolean
}
