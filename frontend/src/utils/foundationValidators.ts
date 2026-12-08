import { parseUtcTimestamp } from './time'

/**
 * Runtime validation helpers for Person 1
 * foundation API responses.
 *
 * Invalid responses are rejected rather than
 * silently converted into trusted application data.
 */

export function requireFoundationRecord(
  value: unknown,
): Record<string, unknown> {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    throw new Error('Invalid foundation response object.')
  }

  return value as Record<string, unknown>
}

export function requireFoundationString(
  value: unknown,
): string {
  if (
    typeof value !== 'string' ||
    value.trim().length === 0
  ) {
    throw new Error('Invalid foundation string.')
  }

  return value
}

export function requireFoundationBoolean(
  value: unknown,
): boolean {
  if (typeof value !== 'boolean') {
    throw new Error('Invalid foundation boolean.')
  }

  return value
}

export function requireFoundationArray<T>(
  value: unknown,
  decode: (item: unknown) => T,
): T[] {
  if (!Array.isArray(value)) {
    throw new Error('Invalid foundation array.')
  }

  return value.map(
    (item: unknown) => decode(item),
  )
}

export function requireFoundationTimestamp(
  value: unknown,
): string {
  const timestamp = requireFoundationString(value)

  parseUtcTimestamp(timestamp)

  return timestamp
}

export function requireNullableFoundationTimestamp(
  value: unknown,
): string | null {
  if (value === null) {
    return null
  }

  return requireFoundationTimestamp(value)
}

export function requireSimulatedMode(
  value: unknown,
): true {
  if (value !== true) {
    throw new Error('Invalid simulation mode.')
  }

  return true
}

import type {
  IdentityChoice,
  IdentityChoicesResponse,
  CircleMember,
  RegisteredDevice,
  CircleDevice,
  CircleView,
  DeviceStatus,
  ClockView,
  CompromiseResponse,
} from '../types/foundation'

function decodeDeviceStatus(
  value: unknown,
): DeviceStatus {
  switch (value) {
    case 'ACTIVE':
    case 'SUSPENDED':
    case 'COMPROMISED':
    case 'REVOKED':
      return value

    default:
      throw new Error('Invalid device status.')
  }
}

function requireUnique(
  values: string[],
): void {
  if (new Set(values).size !== values.length) {
    throw new Error('Duplicate foundation identifiers.')
  }
}

function decodeIdentityChoice(
  value: unknown,
): IdentityChoice {
  const data = requireFoundationRecord(value)

  return {
    userId: requireFoundationString(data.userId),
    fullName: requireFoundationString(data.fullName),
    deviceId: requireFoundationString(data.deviceId),
    deviceName: requireFoundationString(data.deviceName),
  }
}

export function decodeIdentityChoices(
  value: unknown,
): IdentityChoicesResponse {
  const data = requireFoundationRecord(value)

  const identities = requireFoundationArray(
    data.identities,
    decodeIdentityChoice,
  )

  requireUnique(
    identities.map(identity => identity.deviceId),
  )

  return {
    simulated: requireSimulatedMode(data.simulated),
    identities,
  }
}

function decodeCircleMember(
  value: unknown,
): CircleMember {
  const data = requireFoundationRecord(value)

  const roles = requireFoundationArray(
    data.roles,
    requireFoundationString,
  )

  const permissions = requireFoundationArray(
    data.permissions,
    requireFoundationString,
  )

  requireUnique(roles)
  requireUnique(permissions)

  return {
    memberId: requireFoundationString(data.memberId),
    circleId: requireFoundationString(data.circleId),
    userId: requireFoundationString(data.userId),
    fullName: requireFoundationString(data.fullName),
    status: requireFoundationString(data.status),
    roles,
    permissions,
    joinedAt: requireNullableFoundationTimestamp(
      data.joinedAt,
    ),
    updatedAt: requireFoundationTimestamp(
      data.updatedAt,
    ),
  }
}

function decodeRegisteredDevice(
  value: unknown,
): RegisteredDevice {
  const data = requireFoundationRecord(value)

  const device: RegisteredDevice = {
    deviceId: requireFoundationString(data.deviceId),
    ownerId: requireFoundationString(data.ownerId),
    deviceName: requireFoundationString(data.deviceName),
    deviceType: requireFoundationString(data.deviceType),
    status: decodeDeviceStatus(data.status),
    registeredAt: requireFoundationTimestamp(
      data.registeredAt,
    ),
    lastUsed: requireNullableFoundationTimestamp(
      data.lastUsed,
    ),
    compromisedAt: requireNullableFoundationTimestamp(
      data.compromisedAt,
    ),
  }

  if (
    device.status === 'COMPROMISED' &&
    device.compromisedAt === null
  ) {
    throw new Error('Missing compromise timestamp.')
  }

  return device
}

function decodeCircleDevice(
  value: unknown,
): CircleDevice {
  const data = requireFoundationRecord(value)

  const device = decodeRegisteredDevice(value)

  const trustedNow = requireFoundationBoolean(
    data.trustedNow,
  )

  if (
    trustedNow &&
    (
      device.status !== 'ACTIVE' ||
      device.compromisedAt !== null
    )
  ) {
    throw new Error('Inconsistent device trust status.')
  }

  return {
    ...device,
    ownerName: requireFoundationString(data.ownerName),
    trustedNow,
  }
}

export function decodeCircleView(
  value: unknown,
): CircleView {
  const data = requireFoundationRecord(value)

  const circle: CircleView = {
    circleId: requireFoundationString(data.circleId),
    circleName: requireFoundationString(data.circleName),
    members: requireFoundationArray(
      data.members,
      decodeCircleMember,
    ),
    devices: requireFoundationArray(
      data.devices,
      decodeCircleDevice,
    ),
    currentUserId: requireFoundationString(
      data.currentUserId,
    ),
    currentDeviceId: requireFoundationString(
      data.currentDeviceId,
    ),
    canAdvanceTime: requireFoundationBoolean(
      data.canAdvanceTime,
    ),
  }

  requireUnique(
    circle.members.map(member => member.memberId),
  )

  requireUnique(
    circle.members.map(member => member.userId),
  )

  requireUnique(
    circle.devices.map(device => device.deviceId),
  )

  if (
    circle.members.some(
      member => member.circleId !== circle.circleId,
    )
  ) {
    throw new Error('Circle membership mismatch.')
  }

  const currentMember = circle.members.find(
    member =>
      member.userId === circle.currentUserId,
  )

  const currentDevice = circle.devices.find(
    device =>
      device.deviceId === circle.currentDeviceId,
  )

  if (
    !currentMember ||
    currentMember.status !== 'ACTIVE' ||
    !currentDevice ||
    currentDevice.ownerId !== circle.currentUserId ||
    !currentDevice.trustedNow
  ) {
    throw new Error('Invalid authenticated circle identity.')
  }

  for (const device of circle.devices) {
    const owner = circle.members.find(
      member => member.userId === device.ownerId,
    )

    if (
      !owner ||
      owner.status !== 'ACTIVE' ||
      owner.fullName !== device.ownerName
    ) {
      throw new Error('Invalid circle device owner.')
    }
  }

  if (
    circle.canAdvanceTime !==
    currentMember.roles.includes('CIRCLE_ADMIN')
  ) {
    throw new Error('Inconsistent demo clock permission.')
  }

  return circle
}

export function decodeClockView(
  value: unknown,
): ClockView {
  const data = requireFoundationRecord(value)

  return {
    now: requireFoundationTimestamp(data.now),
    simulated: requireSimulatedMode(data.simulated),
  }
}

export function decodeCompromiseResponse(
  value: unknown,
): CompromiseResponse {
  const data = requireFoundationRecord(value)

  const device = decodeRegisteredDevice(data.device)

  if (device.status !== 'COMPROMISED') {
    throw new Error('Invalid compromise result.')
  }

  return {
    device,
    changed: requireFoundationBoolean(data.changed),
    sessionInvalidated: requireFoundationBoolean(
      data.sessionInvalidated,
    ),
  }
}
