import type {
  AccountCircleDevice,
} from '../../types/accountFoundation'

type TrustInputs = Pick<
  AccountCircleDevice,
  'deviceStatus' |
  'circleTrustStatus' |
  'membershipStatus' |
  'compromisedAt'
>

export function effectiveDeviceTrust(
  device: TrustInputs,
): string {
  // A historical circle approval does not override
  // current device compromise or membership restrictions.
  if (
    device.deviceStatus === 'COMPROMISED' ||
    device.compromisedAt != null
  ) {
    return 'COMPROMISED'
  }

  if (device.deviceStatus === 'REVOKED') {
    return 'REVOKED'
  }

  if (device.circleTrustStatus !== 'TRUSTED') {
    return device.circleTrustStatus
  }

  if (device.deviceStatus === 'SUSPENDED') {
    return 'SUSPENDED'
  }

  if (
    device.deviceStatus !== 'ACTIVE' ||
    device.membershipStatus !== 'ACTIVE'
  ) {
    return 'NOT_TRUSTED'
  }

  return 'TRUSTED'
}