import type {
  AccountFoundationIdentity,
  AccountDeviceType,
  AccountDeviceStatus,
  AccountMembershipStatus,
  CircleTrustStatus,
  AccountCircle,
  AccountMembership,
  AccountCircleMember,
  AccountCircleDevice,
  AccountCircleView,
  AccountOnboardingStatus,
  MembershipApplication,
  PendingMembershipApplication,
  MembershipApplicationsResponse,
  MembershipApplicationStatus,
  OnboardingState,
  CreatedInvitation,
  InvitationHistoryRecord,
  InvitationHistoryResponse,
  InvitationStatus,
  CreateCircleResponse,
  AcceptInvitationResponse,
  MembershipDecisionResponse,
} from '../types/accountFoundation'

export function accountRecord(
  value: unknown,
): Record<string, unknown> {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    throw new Error('Invalid account foundation record.')
  }

  return value as Record<string, unknown>
}

export function accountString(value: unknown): string {
  if (
    typeof value !== 'string' ||
    value.trim().length === 0
  ) {
    throw new Error('Invalid account foundation field.')
  }

  return value
}

export function accountBoolean(value: unknown): boolean {
  if (typeof value !== 'boolean') {
    throw new Error('Invalid account foundation flag.')
  }

  return value
}

export function accountNullable<T>(
  value: unknown,
  decode: (value: unknown) => T,
): T | null {
  return value === null
    ? null
    : decode(value)
}

export function accountArray<T>(
  value: unknown,
  decode: (value: unknown) => T,
): T[] {
  if (!Array.isArray(value)) {
    throw new Error('Invalid account foundation list.')
  }

  return value.map(decode)
}

export function accountEnum<T extends string>(
  value: unknown,
  allowed: readonly T[],
): T {
  if (
    typeof value !== 'string' ||
    !allowed.includes(value as T)
  ) {
    throw new Error('Invalid account foundation state.')
  }

  return value as T
}

export function accountTimestamp(value: unknown): string {
  const timestamp = accountString(value)

  const pattern =
    /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{6})?Z$/

  if (
    !pattern.test(timestamp) ||
    timestamp.startsWith('0000-')
  ) {
    throw new Error('Invalid account timestamp.')
  }

  const seconds = timestamp.slice(0, 19) + 'Z'

  const parsed = new Date(seconds)

  if (
    !Number.isFinite(parsed.getTime()) ||
    parsed.toISOString().slice(0, 19) !==
      timestamp.slice(0, 19)
  ) {
    throw new Error('Invalid account timestamp.')
  }

  // Preserve all original fractional digits.
  // Decision versions must never be rounded.

  return timestamp
}

function uniqueStrings(value: unknown): string[] {
  const items = accountArray(value, accountString)

  if (new Set(items).size !== items.length) {
    throw new Error('Duplicate account foundation values.')
  }

  return items
}

function requireUnique<T>(
  items: T[],
  key: (item: T) => string,
): void {
  const identifiers = items.map(key)

  if (
    new Set(identifiers).size !== identifiers.length
  ) {
    throw new Error('Duplicate account foundation records.')
  }
}

const DEVICE_TYPES: AccountDeviceType[] = [
  'mobile',
  'tablet',
  'desktop',
  'laptop',
  'other',
]

const DEVICE_STATUSES: AccountDeviceStatus[] = [
  'ACTIVE',
  'SUSPENDED',
  'COMPROMISED',
  'REVOKED',
]

const MEMBERSHIP_STATUSES: AccountMembershipStatus[] = [
  'ACTIVE',
  'SUSPENDED',
  'REMOVED',
]

const CIRCLE_TRUST_STATUSES: CircleTrustStatus[] = [
  'NOT_APPROVED',
  'PENDING_APPROVAL',
  'TRUSTED',
  'REJECTED',
  'REVOKED',
]

const APPLICATION_STATUSES:
  MembershipApplicationStatus[] = [
    'PENDING_APPROVAL',
    'APPROVED',
    'REJECTED',
  ]

const INVITATION_STATUSES: InvitationStatus[] = [
  'ISSUED',
  'USED',
  'EXPIRED',
  'REVOKED',
]

const ONBOARDING_STATES: OnboardingState[] = [
  'DEVICE_REGISTRATION_REQUIRED',
  'CIRCLE_REQUIRED',
  'MEMBERSHIP_PENDING',
  'MEMBERSHIP_REJECTED',
  'DEVICE_APPROVAL_REQUIRED',
  'DEVICE_APPROVAL_PENDING',
  'DEVICE_APPROVAL_REJECTED',
  'DEVICE_UNAVAILABLE',
  'VERIFICATION_READY',
]

export function decodeAccountIdentity(
  value: unknown,
): AccountFoundationIdentity {
  const data = accountRecord(value)

  if (data.simulated !== false) {
    throw new Error('Invalid account authentication mode.')
  }

  const result: AccountFoundationIdentity = {
    userId: accountString(data.userId),
    deviceId: accountNullable(
      data.deviceId,
      accountString,
    ),
    circleId: accountNullable(
      data.circleId,
      accountString,
    ),
    memberId: accountNullable(
      data.memberId,
      accountString,
    ),
    membershipStatus: accountNullable(
      data.membershipStatus,
      value => accountEnum(
        value,
        MEMBERSHIP_STATUSES,
      ),
    ),
    deviceStatus: accountNullable(
      data.deviceStatus,
      value => accountEnum(
        value,
        DEVICE_STATUSES,
      ),
    ),
    circleTrustStatus: accountNullable(
      data.circleTrustStatus,
      value => accountEnum(
        value,
        CIRCLE_TRUST_STATUSES,
      ),
    ),
    verificationAccessGranted: accountBoolean(
      data.verificationAccessGranted,
    ),
    simulated: false,
  }

  if (
    (result.deviceId === null) !==
      (result.deviceStatus === null) ||
    (result.circleId === null) !==
      (result.memberId === null) ||
    (result.memberId === null) !==
      (result.membershipStatus === null)
  ) {
    throw new Error('Inconsistent account identity.')
  }

  if (
    result.verificationAccessGranted &&
    (
      result.deviceId === null ||
      result.circleId === null ||
      result.memberId === null ||
      result.membershipStatus !== 'ACTIVE' ||
      result.deviceStatus !== 'ACTIVE' ||
      result.circleTrustStatus !== 'TRUSTED'
    )
  ) {
    throw new Error(
      'Invalid account verification access.',
    )
  }

  return result
}

export function decodeAccountCircle(
  value: unknown,
): AccountCircle {
  const data = accountRecord(value)

  return {
    circleId: accountString(data.circleId),
    circleName: accountString(data.circleName),
    description: accountNullable(
      data.description,
      accountString,
    ),
    createdByUserId: accountString(
      data.createdByUserId,
    ),
    createdAt: accountTimestamp(data.createdAt),
  }
}

export function decodeAccountMembership(
  value: unknown,
): AccountMembership {
  const data = accountRecord(value)

  return {
    memberId: accountString(data.memberId),
    circleId: accountString(data.circleId),
    userId: accountString(data.userId),
    status: accountEnum(
      data.status,
      MEMBERSHIP_STATUSES,
    ),
    roles: uniqueStrings(data.roles),
    permissions: uniqueStrings(data.permissions),
    joinedAt: accountTimestamp(data.joinedAt),
    updatedAt: accountTimestamp(data.updatedAt),
  }
}

export function decodeAccountCircleMember(
  value: unknown,
): AccountCircleMember {
  const data = accountRecord(value)

  return {
    ...decodeAccountMembership(value),
    fullName: accountString(data.fullName),
    isCurrentUser: accountBoolean(
      data.isCurrentUser,
    ),
  }
}

export function decodeAccountCircleDevice(
  value: unknown,
): AccountCircleDevice {
  const data = accountRecord(value)

  return {
    deviceId: accountString(data.deviceId),
    memberId: accountString(data.memberId),
    userId: accountString(data.userId),
    fullName: accountString(data.fullName),
    deviceName: accountString(data.deviceName),
    deviceType: accountEnum(
      data.deviceType,
      DEVICE_TYPES,
    ),
    deviceStatus: accountEnum(
      data.deviceStatus,
      DEVICE_STATUSES,
    ),
    membershipStatus: accountEnum(
      data.membershipStatus,
      MEMBERSHIP_STATUSES,
    ),
    circleTrustStatus: accountEnum(
      data.circleTrustStatus,
      CIRCLE_TRUST_STATUSES,
    ),
    createdAt: accountTimestamp(data.createdAt),
    lastUsed: accountNullable(
      data.lastUsed,
      accountTimestamp,
    ),
    compromisedAt: accountNullable(
      data.compromisedAt,
      accountTimestamp,
    ),
    isOwnDevice: accountBoolean(
      data.isOwnDevice,
    ),
    isCurrentDevice: accountBoolean(
      data.isCurrentDevice,
    ),
    canReportCompromised: accountBoolean(
      data.canReportCompromised,
    ),
  }
}

export function decodeAccountCircleView(
  value: unknown,
): AccountCircleView {
  const data = accountRecord(value)

  const permissions = accountRecord(
    data.permissions,
  )

  const result: AccountCircleView = {
    circle: decodeAccountCircle(data.circle),
    currentMembership: decodeAccountMembership(
      data.currentMembership,
    ),
    members: accountArray(
      data.members,
      decodeAccountCircleMember,
    ),
    devices: accountArray(
      data.devices,
      decodeAccountCircleDevice,
    ),
    permissions: {
      canInviteMembers: accountBoolean(
        permissions.canInviteMembers,
      ),
      canApproveMembership: accountBoolean(
        permissions.canApproveMembership,
      ),
      canApproveDevices: accountBoolean(
        permissions.canApproveDevices,
      ),
    },
  }

  const circleId = result.circle.circleId
  const viewer = result.currentMembership

  requireUnique(result.members, item => item.memberId)
  requireUnique(result.members, item => item.userId)
  requireUnique(result.devices, item => item.deviceId)

  if (
    viewer.circleId !== circleId ||
    viewer.status !== 'ACTIVE'
  ) {
    throw new Error('Invalid current membership.')
  }

  const currentMembers = result.members.filter(
    member => member.isCurrentUser,
  )

  if (
    currentMembers.length !== 1 ||
    currentMembers[0]?.memberId !== viewer.memberId ||
    currentMembers[0]?.userId !== viewer.userId
  ) {
    throw new Error('Circle viewer mismatch.')
  }

  for (const member of result.members) {
    if (member.circleId !== circleId) {
      throw new Error('Circle membership mismatch.')
    }
  }

  for (const device of result.devices) {
    const owner = result.members.find(
      member =>
        member.memberId === device.memberId,
    )

    if (
      !owner ||
      owner.userId !== device.userId ||
      owner.status !== device.membershipStatus ||
      owner.fullName !== device.fullName ||
      device.isOwnDevice !==
        (device.userId === viewer.userId) ||
      (
        device.isCurrentDevice &&
        !device.isOwnDevice
      ) ||
      (
        device.canReportCompromised &&
        (
          !device.isOwnDevice ||
          !['ACTIVE', 'SUSPENDED'].includes(
            device.deviceStatus,
          )
        )
      )
    ) {
      throw new Error('Circle device binding mismatch.')
    }
  }

  if (
    result.devices.filter(
      device => device.isCurrentDevice,
    ).length !== 1
  ) {
    throw new Error('Current circle device missing.')
  }

  return result
}

export function decodeMembershipApplication(
  value: unknown,
): MembershipApplication {
  const data = accountRecord(value)

  return {
    applicationId: accountString(
      data.applicationId,
    ),
    invitationId: accountString(data.invitationId),
    circleId: accountString(data.circleId),
    userId: accountString(data.userId),
    deviceId: accountString(data.deviceId),
    status: accountEnum(
      data.status,
      APPLICATION_STATUSES,
    ),
    submittedAt: accountTimestamp(
      data.submittedAt,
    ),
    updatedAt: accountTimestamp(data.updatedAt),
    decidedAt: accountNullable(
      data.decidedAt,
      accountTimestamp,
    ),
    decidedByMemberId: accountNullable(
      data.decidedByMemberId,
      accountString,
    ),
    approvedMemberId: accountNullable(
      data.approvedMemberId,
      accountString,
    ),
  }
}

export function decodePendingMembershipApplication(
  value: unknown,
): PendingMembershipApplication {
  const data = accountRecord(value)

  const application =
    decodeMembershipApplication(value)

  if (application.status !== 'PENDING_APPROVAL') {
    throw new Error('Application is not pending.')
  }

  return {
    ...application,
    status: 'PENDING_APPROVAL',
    fullName: accountString(data.fullName),
    deviceName: accountString(data.deviceName),
    deviceType: accountEnum(
      data.deviceType,
      DEVICE_TYPES,
    ),
    deviceStatus: accountEnum(
      data.deviceStatus,
      DEVICE_STATUSES,
    ),
    canApprove: accountBoolean(data.canApprove),
    canReject: accountBoolean(data.canReject),
  }
}

export function decodeMembershipApplications(
  value: unknown,
): MembershipApplicationsResponse {
  const data = accountRecord(value)

  const circleId = accountString(data.circleId)

  const pendingApplications = accountArray(
    data.pendingApplications,
    decodePendingMembershipApplication,
  )

  requireUnique(
    pendingApplications,
    item => item.applicationId,
  )

  if (
    pendingApplications.some(
      item => item.circleId !== circleId,
    )
  ) {
    throw new Error('Application circle mismatch.')
  }

  return {
    circleId,
    pendingApplications,
  }
}

export function decodeAccountOnboardingStatus(
  value: unknown,
): AccountOnboardingStatus {
  const data = accountRecord(value)

  const result: AccountOnboardingStatus = {
    state: accountEnum(
      data.state,
      ONBOARDING_STATES,
    ),
    identity: decodeAccountIdentity(data.identity),
    circle: accountNullable(
      data.circle,
      decodeAccountCircle,
    ),
    membership: accountNullable(
      data.membership,
      decodeAccountMembership,
    ),
    membershipApplication: accountNullable(
      data.membershipApplication,
      decodeMembershipApplication,
    ),
    applicationCircle: accountNullable(
      data.applicationCircle,
      decodeAccountCircle,
    ),
    canCreateCircle: accountBoolean(
      data.canCreateCircle,
    ),
    canJoinCircle: accountBoolean(
      data.canJoinCircle,
    ),
    canRequestDeviceApproval: accountBoolean(
      data.canRequestDeviceApproval,
    ),
    verificationAccessGranted: accountBoolean(
      data.verificationAccessGranted,
    ),
  }

  if (
    result.verificationAccessGranted !==
      result.identity.verificationAccessGranted ||
    (result.state === 'VERIFICATION_READY') !==
      result.verificationAccessGranted ||
    (result.circle?.circleId ?? null) !==
      result.identity.circleId ||
    (result.membership?.memberId ?? null) !==
      result.identity.memberId ||
    (
      result.membership !== null &&
      (
        result.membership.userId !==
          result.identity.userId ||
        result.membership.circleId !==
          result.identity.circleId
      )
    ) ||
    (
      result.membershipApplication !== null &&
      (
        result.membershipApplication.userId !==
          result.identity.userId ||
        result.membershipApplication.circleId !==
          result.applicationCircle?.circleId
      )
    )
  ) {
    throw new Error(
      'Inconsistent account onboarding status.',
    )
  }

  return result
}

export function decodeCreateCircle(
  value: unknown,
): CreateCircleResponse {
  const data = accountRecord(value)

  const result: CreateCircleResponse = {
    circle: decodeAccountCircle(data.circle),
    membership: decodeAccountMembership(
      data.membership,
    ),
    identity: decodeAccountIdentity(data.identity),
  }

  if (
    result.circle.circleId !==
      result.identity.circleId ||
    result.membership.circleId !==
      result.circle.circleId ||
    result.membership.memberId !==
      result.identity.memberId ||
    result.membership.userId !==
      result.identity.userId ||
    result.circle.createdByUserId !==
      result.identity.userId ||
    !result.identity.verificationAccessGranted
  ) {
    throw new Error('Created circle identity mismatch.')
  }

  return result
}

export function decodeCreatedInvitation(
  value: unknown,
): CreatedInvitation {
  const data = accountRecord(value)

  const invitationCode = accountString(
    data.invitationCode,
  )

  if (
    !/^[A-Za-z0-9_-]{43}$/.test(invitationCode) ||
    data.status !== 'ISSUED'
  ) {
    throw new Error('Invalid invitation response.')
  }

  return {
    invitationId: accountString(data.invitationId),
    circleId: accountString(data.circleId),
    invitationCode,
    createdAt: accountTimestamp(data.createdAt),
    expiresAt: accountTimestamp(data.expiresAt),
    status: 'ISSUED',
  }
}

export function decodeInvitationHistoryRecord(
  value: unknown,
): InvitationHistoryRecord {
  const data = accountRecord(value)

  return {
    invitationId: accountString(data.invitationId),
    circleId: accountString(data.circleId),
    createdByMemberId: accountString(
      data.createdByMemberId,
    ),
    createdAt: accountTimestamp(data.createdAt),
    expiresAt: accountTimestamp(data.expiresAt),
    consumedAt: accountNullable(
      data.consumedAt,
      accountTimestamp,
    ),
    revokedAt: accountNullable(
      data.revokedAt,
      accountTimestamp,
    ),
    status: accountEnum(
      data.status,
      INVITATION_STATUSES,
    ),
  }
}

export function decodeInvitationHistory(
  value: unknown,
): InvitationHistoryResponse {
  const data = accountRecord(value)

  const circleId = accountString(data.circleId)

  const invitations = accountArray(
    data.invitations,
    decodeInvitationHistoryRecord,
  )

  requireUnique(
    invitations,
    item => item.invitationId,
  )

  if (
    invitations.some(
      item => item.circleId !== circleId,
    )
  ) {
    throw new Error('Invitation circle mismatch.')
  }

  return {
    circleId,
    invitations,
  }
}

export function decodeAcceptInvitation(
  value: unknown,
): AcceptInvitationResponse {
  const data = accountRecord(value)

  const application = decodeMembershipApplication(
    data.application,
  )

  if (
    data.verificationAccessGranted !== false ||
    application.status !== 'PENDING_APPROVAL'
  ) {
    throw new Error('Invalid invitation acceptance.')
  }

  return {
    application,
    verificationAccessGranted: false,
  }
}

export function decodeMembershipDecision(
  value: unknown,
): MembershipDecisionResponse {
  const data = accountRecord(value)

  const application = decodeMembershipApplication(
    data.application,
  )

  const membership = accountNullable(
    data.membership,
    decodeAccountMembership,
  )

  if (
    data.verificationAccessGranted !== false ||
    application.status === 'PENDING_APPROVAL'
  ) {
    throw new Error('Invalid membership decision.')
  }

  if (
    application.status === 'APPROVED' &&
    (
      membership === null ||
      membership.memberId !==
        application.approvedMemberId ||
      membership.circleId !==
        application.circleId ||
      membership.userId !==
        application.userId ||
      membership.status !== 'ACTIVE'
    )
  ) {
    throw new Error('Approved membership mismatch.')
  }

  if (
    application.status === 'REJECTED' &&
    membership !== null
  ) {
    throw new Error('Rejected membership mismatch.')
  }

  return {
    application,
    membership,
    verificationAccessGranted: false,
  }
}

export function decodeRegisteredDevice(
  value: unknown,
): import('../types/accountFoundation').AccountRegisteredDevice {
  const data = accountRecord(value)

  return {
    deviceId: accountString(data.deviceId),
    ownerId: accountString(data.ownerId),
    deviceName: accountString(data.deviceName),
    deviceType: accountEnum(
      data.deviceType,
      DEVICE_TYPES,
    ),
    status: accountEnum(
      data.status,
      DEVICE_STATUSES,
    ),
    registeredAt: accountTimestamp(
      data.registeredAt,
    ),
    lastUsed: accountNullable(
      data.lastUsed,
      accountTimestamp,
    ),
    compromisedAt: accountNullable(
      data.compromisedAt,
      accountTimestamp,
    ),
  }
}

export function decodeRegisteredDevices(
  value: unknown,
): import('../types/accountFoundation').RegisteredDevicesResponse {
  const data = accountRecord(value)

  const devices = accountArray(
    data.devices,
    decodeRegisteredDevice,
  )

  requireUnique(devices, item => item.deviceId)

  return { devices }
}

export function decodeAccountDeviceCompromise(
  value: unknown,
): import('../types/accountFoundation').AccountDeviceCompromiseResponse {
  const data = accountRecord(value)

  const device = decodeRegisteredDevice(
    data.device,
  )

  const revokedSessions = data.revokedSessions

  if (
    typeof revokedSessions !== 'number' ||
    !Number.isSafeInteger(revokedSessions) ||
    revokedSessions < 0 ||
    device.status !== 'COMPROMISED' ||
    device.compromisedAt === null
  ) {
    throw new Error(
      'Invalid account device compromise response.',
    )
  }

  return {
    device,
    changed: accountBoolean(data.changed),
    revokedSessions,
    sessionInvalidated: accountBoolean(
      data.sessionInvalidated,
    ),
  }
}

export function decodeDeviceApproval(
  value: unknown,
): import('../types/accountFoundation').DeviceApproval {
  const data = accountRecord(value)

  const status = accountEnum(
    data.status,
    [
      'PENDING_APPROVAL',
      'TRUSTED',
      'REJECTED',
      'REVOKED',
    ] as const,
  )

  return {
    circleId: accountString(data.circleId),
    deviceId: accountString(data.deviceId),
    memberId: accountString(data.memberId),
    status,
    requestedAt: accountTimestamp(
      data.requestedAt,
    ),
    updatedAt: accountTimestamp(data.updatedAt),
    decidedByMemberId: accountNullable(
      data.decidedByMemberId,
      accountString,
    ),
  }
}

export function decodePendingDeviceApproval(
  value: unknown,
): import('../types/accountFoundation').PendingDeviceApproval {
  const data = accountRecord(value)

  const approval = decodeDeviceApproval(value)

  if (approval.status !== 'PENDING_APPROVAL') {
    throw new Error(
      'Device approval is not pending.',
    )
  }

  return {
    ...approval,
    status: 'PENDING_APPROVAL',
    userId: accountString(data.userId),
    fullName: accountString(data.fullName),
    membershipStatus: accountEnum(
      data.membershipStatus,
      MEMBERSHIP_STATUSES,
    ),
    deviceName: accountString(data.deviceName),
    deviceType: accountEnum(
      data.deviceType,
      DEVICE_TYPES,
    ),
    deviceStatus: accountEnum(
      data.deviceStatus,
      DEVICE_STATUSES,
    ),
    canDecide: accountBoolean(data.canDecide),
  }
}

export function decodePendingDeviceApprovals(
  value: unknown,
): import('../types/accountFoundation').PendingDeviceApprovalsResponse {
  const data = accountRecord(value)

  const circleId = accountString(data.circleId)

  const pendingApprovals = accountArray(
    data.pendingApprovals,
    decodePendingDeviceApproval,
  )

  requireUnique(
    pendingApprovals,
    item => item.deviceId,
  )

  if (
    pendingApprovals.some(
      item => item.circleId !== circleId,
    )
  ) {
    throw new Error(
      'Device approval circle mismatch.',
    )
  }

  return {
    circleId,
    pendingApprovals,
  }
}
