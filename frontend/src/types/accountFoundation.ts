export type AccountDeviceType =
  | 'mobile'
  | 'tablet'
  | 'desktop'
  | 'laptop'
  | 'other'

export type AccountDeviceStatus =
  | 'ACTIVE'
  | 'SUSPENDED'
  | 'COMPROMISED'
  | 'REVOKED'

export type AccountMembershipStatus =
  | 'ACTIVE'
  | 'SUSPENDED'
  | 'REMOVED'

export type CircleTrustStatus =
  | 'NOT_APPROVED'
  | 'PENDING_APPROVAL'
  | 'TRUSTED'
  | 'REJECTED'
  | 'REVOKED'

export type ApprovalDecision =
  | 'APPROVE'
  | 'REJECT'

export type MembershipApplicationStatus =
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'REJECTED'

export type InvitationStatus =
  | 'ISSUED'
  | 'USED'
  | 'EXPIRED'
  | 'REVOKED'

export type OnboardingState =
  | 'DEVICE_REGISTRATION_REQUIRED'
  | 'CIRCLE_REQUIRED'
  | 'MEMBERSHIP_PENDING'
  | 'MEMBERSHIP_REJECTED'
  | 'DEVICE_APPROVAL_REQUIRED'
  | 'DEVICE_APPROVAL_PENDING'
  | 'DEVICE_APPROVAL_REJECTED'
  | 'DEVICE_UNAVAILABLE'
  | 'VERIFICATION_READY'

export interface AccountFoundationIdentity {
  userId: string
  deviceId: string | null
  circleId: string | null
  memberId: string | null
  membershipStatus: AccountMembershipStatus | null
  deviceStatus: AccountDeviceStatus | null
  circleTrustStatus: CircleTrustStatus | null
  verificationAccessGranted: boolean
  simulated: false
}

export interface AccountCircle {
  circleId: string
  circleName: string
  description: string | null
  createdByUserId: string
  createdAt: string
}

export interface AccountMembership {
  memberId: string
  circleId: string
  userId: string
  status: AccountMembershipStatus
  roles: string[]
  permissions: string[]
  joinedAt: string
  updatedAt: string
}

export interface AccountCircleMember
  extends AccountMembership {
  fullName: string
  isCurrentUser: boolean
}

export interface AccountRegisteredDevice {
  deviceId: string
  ownerId: string
  deviceName: string
  deviceType: AccountDeviceType
  status: AccountDeviceStatus
  registeredAt: string
  lastUsed: string | null
  compromisedAt: string | null
}

export interface AccountCircleDevice {
  deviceId: string
  memberId: string
  userId: string
  fullName: string
  deviceName: string
  deviceType: AccountDeviceType
  deviceStatus: AccountDeviceStatus
  membershipStatus: AccountMembershipStatus
  circleTrustStatus: CircleTrustStatus
  createdAt: string
  lastUsed: string | null
  compromisedAt: string | null
  isOwnDevice: boolean
  isCurrentDevice: boolean
  canReportCompromised: boolean
}

export interface AccountCirclePermissions {
  canInviteMembers: boolean
  canApproveMembership: boolean
  canApproveDevices: boolean
}

export interface AccountCircleView {
  circle: AccountCircle
  currentMembership: AccountMembership
  members: AccountCircleMember[]
  devices: AccountCircleDevice[]
  permissions: AccountCirclePermissions
}

export interface MembershipApplication {
  applicationId: string
  invitationId: string
  circleId: string
  userId: string
  deviceId: string
  status: MembershipApplicationStatus
  submittedAt: string
  updatedAt: string
  decidedAt: string | null
  decidedByMemberId: string | null
  approvedMemberId: string | null
}

export interface PendingMembershipApplication
  extends MembershipApplication {
  status: 'PENDING_APPROVAL'
  fullName: string
  deviceName: string
  deviceType: AccountDeviceType
  deviceStatus: AccountDeviceStatus
  canApprove: boolean
  canReject: boolean
}

export interface MembershipApplicationsResponse {
  circleId: string
  pendingApplications: PendingMembershipApplication[]
}

export interface AccountOnboardingStatus {
  state: OnboardingState
  identity: AccountFoundationIdentity
  circle: AccountCircle | null
  membership: AccountMembership | null
  membershipApplication: MembershipApplication | null
  applicationCircle: AccountCircle | null
  canCreateCircle: boolean
  canJoinCircle: boolean
  canRequestDeviceApproval: boolean
  verificationAccessGranted: boolean
}

export interface CreateCircleInput {
  circleName: string
  description?: string | null
}

export interface CreateCircleResponse {
  circle: AccountCircle
  membership: AccountMembership
  identity: AccountFoundationIdentity
}

export interface CreatedInvitation {
  invitationId: string
  circleId: string
  invitationCode: string
  createdAt: string
  expiresAt: string
  status: 'ISSUED'
}

export interface InvitationHistoryRecord {
  invitationId: string
  circleId: string
  createdByMemberId: string
  createdAt: string
  expiresAt: string
  consumedAt: string | null
  revokedAt: string | null
  status: InvitationStatus
}

export interface InvitationHistoryResponse {
  circleId: string
  invitations: InvitationHistoryRecord[]
}

export interface AcceptInvitationResponse {
  application: MembershipApplication
  verificationAccessGranted: false
}

export interface ApprovalDecisionInput {
  decision: ApprovalDecision
  expectedUpdatedAt: string
}

export interface MembershipDecisionResponse {
  application: MembershipApplication
  membership: AccountMembership | null
  verificationAccessGranted: false
}

export interface DeviceApproval {
  circleId: string
  deviceId: string
  memberId: string
  status: Exclude<CircleTrustStatus, 'NOT_APPROVED'>
  requestedAt: string
  updatedAt: string
  decidedByMemberId: string | null
}

export interface PendingDeviceApproval
  extends DeviceApproval {
  status: 'PENDING_APPROVAL'
  userId: string
  fullName: string
  membershipStatus: AccountMembershipStatus
  deviceName: string
  deviceType: AccountDeviceType
  deviceStatus: AccountDeviceStatus
  canDecide: boolean
}

export interface PendingDeviceApprovalsResponse {
  circleId: string
  pendingApprovals: PendingDeviceApproval[]
}

export interface RegisteredDevicesResponse {
  devices: AccountRegisteredDevice[]
}

export interface AccountDeviceCompromiseResponse {
  device: AccountRegisteredDevice
  changed: boolean
  revokedSessions: number
  sessionInvalidated: boolean
}
