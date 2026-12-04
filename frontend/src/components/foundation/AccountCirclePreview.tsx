import { useState } from 'react'

import {
  AccountCircleManagement,
} from './AccountCircleManagement'

import type {
  AccountCircleTab,
  AccountCircleManagementProps,
} from './AccountCircleManagement'

import {
  AccountInviteMembersPage,
} from '../../pages/AccountInviteMembersPage'

import { BrandLogo } from '../common/BrandLogo'
import { DashboardBackgroundWaves } from '../layout/DashboardBackgroundWaves'
import { Button } from '../ui/Button'
import { Card } from '../ui/Card'

import type {
  AccountCircleView,
  AccountCircleDevice,
  AccountCircleMember,
  AccountFoundationIdentity,
  PendingMembershipApplication,
  PendingDeviceApproval,
  AccountDeviceCompromiseResponse,
} from '../../types/accountFoundation'

const NOW = new Date().toISOString()

const CIRCLE_ID = 'preview_circle'
const USER_ID = 'preview_alex'
const MEMBER_ID = 'preview_member_alex'
const DEVICE_ID = 'preview_alex_phone'

type PreviewMode = 'administrator' | 'member'

function createRuntime(mode: PreviewMode) {
  const admin = mode === 'administrator'

  const controller = new AbortController()

  const identity: AccountFoundationIdentity = {
    userId: USER_ID,
    deviceId: DEVICE_ID,
    circleId: CIRCLE_ID,
    memberId: MEMBER_ID,
    membershipStatus: 'ACTIVE',
    deviceStatus: 'ACTIVE',
    circleTrustStatus: 'TRUSTED',
    verificationAccessGranted: true,
    simulated: false,
  }

  const currentMember: AccountCircleMember = {
    memberId: MEMBER_ID,
    circleId: CIRCLE_ID,
    userId: USER_ID,
    fullName: 'Alex',
    status: 'ACTIVE',
    roles: admin
      ? ['MEMBER', 'CIRCLE_ADMIN']
      : ['MEMBER'],
    permissions: admin
      ? [
          'INVITE_MEMBER',
          'APPROVE_MEMBERSHIP',
          'APPROVE_DEVICE',
          'CORROBORATE_REQUEST',
        ]
      : ['CORROBORATE_REQUEST'],
    joinedAt: NOW,
    updatedAt: NOW,
    isCurrentUser: true,
  }

  const otherMember: AccountCircleMember = {
    memberId: 'preview_member_dilini',
    circleId: CIRCLE_ID,
    userId: 'preview_dilini',
    fullName: 'Dilini',
    status: 'ACTIVE',
    roles: ['MEMBER'],
    permissions: ['CORROBORATE_REQUEST'],
    joinedAt: NOW,
    updatedAt: NOW,
    isCurrentUser: false,
  }

  const currentDevice: AccountCircleDevice = {
    deviceId: DEVICE_ID,
    memberId: MEMBER_ID,
    userId: USER_ID,
    fullName: 'Alex',
    deviceName: "Alex's phone",
    deviceType: 'mobile',
    deviceStatus: 'ACTIVE',
    membershipStatus: 'ACTIVE',
    circleTrustStatus: 'TRUSTED',
    createdAt: NOW,
    lastUsed: NOW,
    compromisedAt: null,
    isOwnDevice: true,
    isCurrentDevice: true,
    canReportCompromised: true,
  }

  const view: AccountCircleView = {
    circle: {
      circleId: CIRCLE_ID,
      circleName: 'Perera Family',
      description: 'Account-mode preview circle.',
      createdByUserId: USER_ID,
      createdAt: NOW,
    },

    currentMembership: currentMember,

    members: [
      currentMember,
      otherMember,
    ],

    devices: [
      currentDevice,

      {
        ...currentDevice,
        deviceId: 'preview_alex_laptop',
        deviceName: "Alex's laptop",
        deviceType: 'laptop',
        isCurrentDevice: false,
      },

      {
        ...currentDevice,
        deviceId: 'preview_dilini_phone',
        memberId: otherMember.memberId,
        userId: otherMember.userId,
        fullName: otherMember.fullName,
        deviceName: "Dilini's phone",
        isOwnDevice: false,
        isCurrentDevice: false,
        canReportCompromised: false,
      },

      {
        ...currentDevice,
        deviceId: 'preview_dilini_tablet',
        memberId: otherMember.memberId,
        userId: otherMember.userId,
        fullName: otherMember.fullName,
        deviceName: "Dilini's tablet",
        deviceType: 'tablet',
        deviceStatus: 'SUSPENDED',
        circleTrustStatus: 'PENDING_APPROVAL',
        isOwnDevice: false,
        isCurrentDevice: false,
        canReportCompromised: false,
        lastUsed: null,
      },
    ],

    permissions: {
      canInviteMembers: admin,
      canApproveMembership: admin,
      canApproveDevices: admin,
    },
  }

  let applications: PendingMembershipApplication[] = [
    {
      applicationId: 'preview_application_1',
      invitationId: 'preview_invitation_1',
      circleId: CIRCLE_ID,
      userId: 'preview_kamal',
      deviceId: 'preview_kamal_laptop',
      status: 'PENDING_APPROVAL',
      submittedAt: NOW,
      updatedAt: NOW,
      decidedAt: null,
      decidedByMemberId: null,
      approvedMemberId: null,
      fullName: 'Kamal',
      deviceName: "Kamal's laptop",
      deviceType: 'laptop',
      deviceStatus: 'SUSPENDED',
      canApprove: admin,
      canReject: admin,
    },
  ]

  let approvals: PendingDeviceApproval[] = [
    {
      circleId: CIRCLE_ID,
      deviceId: 'preview_dilini_tablet',
      memberId: otherMember.memberId,
      status: 'PENDING_APPROVAL',
      requestedAt: NOW,
      updatedAt: NOW,
      decidedByMemberId: null,
      userId: otherMember.userId,
      fullName: otherMember.fullName,
      membershipStatus: 'ACTIVE',
      deviceName: "Dilini's tablet",
      deviceType: 'tablet',
      deviceStatus: 'SUSPENDED',
      canDecide: admin,
    },
  ]

  function requireActiveSession(
    signal?: AbortSignal,
  ) {
    controller.signal.throwIfAborted()
    signal?.throwIfAborted()
  }

  const foundationService:
    AccountCircleManagementProps['foundationService'] = {

    async getCircle(circleId, signal) {
      requireActiveSession(signal)

      if (circleId !== CIRCLE_ID) {
        throw new Error('Unknown preview circle.')
      }

      return structuredClone(view)
    },

    async getMembershipApplications(
      circleId,
      signal,
    ) {
      requireActiveSession(signal)

      if (!admin || circleId !== CIRCLE_ID) {
        throw new Error('Not permitted.')
      }

      return {
        circleId,
        pendingApplications:
          structuredClone(applications),
      }
    },

    async decideMembershipApplication(
      circleId,
      applicationId,
      input,
      signal,
    ) {
      requireActiveSession(signal)

      const application = applications.find(
        item => item.applicationId === applicationId,
      )

      if (
        !admin ||
        circleId !== CIRCLE_ID ||
        !application ||
        application.updatedAt !== input.expectedUpdatedAt
      ) {
        throw new Error('Invalid preview decision.')
      }

      const approved =
        input.decision === 'APPROVE'

      const timestamp =
        new Date().toISOString()

      const member: AccountCircleMember | null =
        approved
          ? {
              memberId: 'preview_member_kamal',
              circleId,
              userId: application.userId,
              fullName: application.fullName,
              status: 'ACTIVE',
              roles: ['MEMBER'],
              permissions: ['CORROBORATE_REQUEST'],
              joinedAt: timestamp,
              updatedAt: timestamp,
              isCurrentUser: false,
            }
          : null

      if (member) {
        view.members.push(member)

        view.devices.push({
          deviceId: application.deviceId,
          memberId: member.memberId,
          userId: member.userId,
          fullName: member.fullName,
          deviceName: application.deviceName,
          deviceType: application.deviceType,
          deviceStatus: 'SUSPENDED',
          membershipStatus: 'ACTIVE',
          circleTrustStatus: 'NOT_APPROVED',
          createdAt: timestamp,
          lastUsed: null,
          compromisedAt: null,
          isOwnDevice: false,
          isCurrentDevice: false,
          canReportCompromised: false,
        })
      }

      applications = applications.filter(
        item => item.applicationId !== applicationId,
      )

      return {
        application: {
          ...application,
          status: approved
            ? 'APPROVED'
            : 'REJECTED',
          updatedAt: timestamp,
          decidedAt: timestamp,
          decidedByMemberId: MEMBER_ID,
          approvedMemberId:
            member?.memberId ?? null,
        },

        membership: member,
        verificationAccessGranted: false,
      }
    },
  }

  const deviceService:
    AccountCircleManagementProps['deviceService'] = {

    async getPendingApprovals(
      circleId,
      signal,
    ) {
      requireActiveSession(signal)

      if (!admin || circleId !== CIRCLE_ID) {
        throw new Error('Not permitted.')
      }

      return {
        circleId,
        pendingApprovals:
          structuredClone(approvals),
      }
    },

    async decideDeviceApproval(
      circleId,
      deviceId,
      input,
      signal,
    ) {
      requireActiveSession(signal)

      const approval = approvals.find(
        item => item.deviceId === deviceId,
      )

      if (
        !admin ||
        circleId !== CIRCLE_ID ||
        !approval ||
        approval.updatedAt !== input.expectedUpdatedAt
      ) {
        throw new Error('Invalid device decision.')
      }

      const approved =
        input.decision === 'APPROVE'

      const status = approved
        ? 'TRUSTED'
        : 'REJECTED'

      view.devices = view.devices.map(
        device => device.deviceId === deviceId
          ? {
              ...device,
              deviceStatus: approved
                ? 'ACTIVE'
                : 'SUSPENDED',
              circleTrustStatus: status,
            }
          : device,
      )

      approvals = approvals.filter(
        item => item.deviceId !== deviceId,
      )

      return {
        ...approval,
        status,
        updatedAt: new Date().toISOString(),
        decidedByMemberId: MEMBER_ID,
      }
    },

    async reportCompromised(
      deviceId,
      userId,
      currentDeviceId,
      signal,
    ) {
      requireActiveSession(signal)

      const device = view.devices.find(
        item => item.deviceId === deviceId,
      )

      if (
        !device ||
        userId !== USER_ID ||
        device.userId !== USER_ID ||
        !device.canReportCompromised ||
        currentDeviceId !== DEVICE_ID
      ) {
        throw new Error('Invalid compromise report.')
      }

      const timestamp =
        new Date().toISOString()

      device.deviceStatus = 'COMPROMISED'
      device.circleTrustStatus = 'REVOKED'
      device.compromisedAt = timestamp
      device.canReportCompromised = false

      return {
        device: {
          deviceId,
          ownerId: userId,
          deviceName: device.deviceName,
          deviceType: device.deviceType,
          status: 'COMPROMISED',
          registeredAt: device.createdAt,
          lastUsed: device.lastUsed,
          compromisedAt: timestamp,
        },

        changed: true,

        revokedSessions:
          deviceId === DEVICE_ID ? 1 : 0,

        sessionInvalidated:
          deviceId === DEVICE_ID,
      }
    },
  }

  return {
    controller,
    identity,
    foundationService,
    deviceService,
  }
}

function CirclePreviewSession({
  mode,
}: {
  mode: PreviewMode
}) {
  const [runtime] = useState(
    () => createRuntime(mode),
  )

  const [tab, setTab] =
    useState<AccountCircleTab>('members')

  const [notice, setNotice] =
    useState('')

  const [showInvite, setShowInvite] =
    useState(false)

  const [invalidated, setInvalidated] =
    useState<AccountDeviceCompromiseResponse | null>(
      null,
    )

  return (
    <>
      {notice && (
        <p role="status">{notice}</p>
      )}

      {invalidated ? (
        <Card padding="lg">
          <h1>Device Reported</h1>

          <p role="status">
            {invalidated.device.deviceName}
            {' '}has been reported as compromised.
          </p>

          <p>
            Your current session has ended.
            Protected circle information is
            no longer displayed.
          </p>

          <p>
            Select Reset Preview to start
            a new fictional session.
          </p>
        </Card>
      ) : showInvite ? (
        <AccountInviteMembersPage
          circleId={CIRCLE_ID}
          circleName="Perera Family"
          canInviteMembers={
            mode === 'administrator'
          }
          service={{
            async createInvitation(circleId, signal) {
              signal?.throwIfAborted()

              return {
                invitationId: 'preview_new_invitation',
                circleId,
                invitationCode: 'B'.repeat(43),
                createdAt: new Date().toISOString(),
                expiresAt: new Date(
                  Date.now() + 86400000,
                ).toISOString(),
                status: 'ISSUED',
              }
            },
          }}
          onContinue={() => setShowInvite(false)}
          onCheckStatus={() => setShowInvite(false)}
        />
      ) : (
        <AccountCircleManagement
          identity={runtime.identity}
          sessionSignal={runtime.controller.signal}
          foundationService={runtime.foundationService}
          deviceService={runtime.deviceService}
          tab={tab}
          onTabChange={setTab}
          onInvite={() => setShowInvite(true)}
          onVerificationRules={() => {
            setNotice(
              'Verification Rules will use the existing shared application route.',
            )
          }}
          onSessionInvalidated={result => {
            runtime.controller.abort()
            setInvalidated(result)
            setNotice('')
          }}
          onReconcileSession={() => {
            setNotice(
              'Preview reconciliation requested. Production integration must retrieve authoritative identity and onboarding status.',
            )
          }}
        />
      )}
    </>
  )
}

export function AccountCirclePreview() {
  const [mode, setMode] =
    useState<PreviewMode>('administrator')

  const [revision, setRevision] =
    useState(0)

  function reset(nextMode: PreviewMode) {
    setMode(nextMode)
    setRevision(previous => previous + 1)

    window.scrollTo({
      top: 0,
      behavior: 'instant',
    })
  }

  return (
    <div
      className="dp-dashboard-theme"
      style={{
        position: 'relative',
        isolation: 'isolate',
        minHeight: '100dvh',
      }}
    >
      <DashboardBackgroundWaves />

      <header
        style={{
          position: 'relative',
          padding: 'var(--dp-space-4)',
          background: 'var(--dp-bg-surface)',
          borderBottom: '1px solid var(--dp-border)',
        }}
      >
        <BrandLogo
          variant="horizontal"
          theme="dark"
        />

        <h2>Person 1 - Circle Management Preview</h2>

        <p>
          Fictional account data only.
          No backend mutations are performed.
        </p>

        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            gap: 'var(--dp-space-2)',
          }}
        >
          <Button
            variant={
              mode === 'administrator'
                ? 'primary'
                : 'secondary'
            }
            onClick={() => reset('administrator')}
          >
            Administrator
          </Button>

          <Button
            variant={
              mode === 'member'
                ? 'primary'
                : 'secondary'
            }
            onClick={() => reset('member')}
          >
            Ordinary Member
          </Button>

          <Button
            variant="ghost"
            onClick={() => reset(mode)}
          >
            Reset Preview
          </Button>
        </div>
      </header>

      <main
        style={{
          position: 'relative',
          width: '100%',
          maxWidth: '1280px',
          boxSizing: 'border-box',
          margin: '0 auto',
          padding: 'var(--dp-space-4)',
        }}
      >
        <CirclePreviewSession
          key={`${mode}-${revision}`}
          mode={mode}
        />
      </main>
    </div>
  )
}
