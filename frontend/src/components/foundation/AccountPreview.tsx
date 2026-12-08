import {
  OnboardingStatusPage,
  type OnboardingPresentation,
} from '../../pages/OnboardingStatusPage'

import { useState } from 'react'

import {
  AccountSignUpPage,
} from '../../pages/AccountSignUpPage'

import {
  AccountLoginPage,
} from '../../pages/AccountLoginPage'

import {
  AccountRegisterDevicePage,
} from '../../pages/AccountRegisterDevicePage'

import {
  AccountCircleChoicePage,
} from '../../pages/AccountCircleChoicePage'

import {
  AccountCreateCirclePage,
  AccountJoinCirclePage,
} from '../../pages/AccountCircleForms'

import {
  AccountInviteMembersPage,
} from '../../pages/AccountInviteMembersPage'

import { Button } from '../ui/Button'

import type {
  AccountRegistrationService,
} from '../../services/accountRegistrationApi'

import type {
  AccountFoundationService,
} from '../../services/accountFoundationApi'

import type {
  AccountCircle,
  AccountMembership,
  AccountFoundationIdentity,
} from '../../types/accountFoundation'

type PreviewFrame =
  | 'signup'
  | 'login'
  | 'device'
  | 'choice'
  | 'create'
  | 'join'
  | 'invite'
  | 'status'

const FRAMES: ReadonlyArray<{
  value: PreviewFrame
  label: string
}> = [
  { value: 'signup', label: '02 - Sign Up' },
  { value: 'login', label: '03 - Log In' },
  { value: 'device', label: '04 - Register Device' },
  { value: 'choice', label: '05A - Circle Choice' },
  { value: 'create', label: '05 - Create Circle' },
  { value: 'join', label: '05B - Join Circle' },
  { value: 'invite', label: '06 - Invite Members' },
]

const NOW = new Date().toISOString()

const EXPIRY = new Date(Date.now() + 86400000).toISOString()

const PREVIEW_CODE =
  'A'.repeat(43)

const DEFAULT_CIRCLE: AccountCircle = {
  circleId: 'preview_circle',
  circleName: 'Preview Family',
  description: null,
  createdByUserId: 'preview_user',
  createdAt: NOW,
}

const PREVIEW_MEMBERSHIP: AccountMembership = {
  memberId: 'preview_member',
  circleId: 'preview_circle',
  userId: 'preview_user',
  status: 'ACTIVE',
  roles: ['MEMBER', 'CIRCLE_ADMIN'],
  permissions: [
    'INVITE_MEMBER',
    'APPROVE_MEMBERSHIP',
    'APPROVE_DEVICE',
    'CORROBORATE_REQUEST',
  ],
  joinedAt: NOW,
  updatedAt: NOW,
}

const PREVIEW_IDENTITY: AccountFoundationIdentity = {
  userId: 'preview_user',
  deviceId: 'preview_device',
  circleId: 'preview_circle',
  memberId: 'preview_member',
  membershipStatus: 'ACTIVE',
  deviceStatus: 'ACTIVE',
  circleTrustStatus: 'TRUSTED',
  verificationAccessGranted: true,
  simulated: false,
}

const registrationService:
  AccountRegistrationService = {
    async register() {
      return {
        userId: 'preview_user',
        fullName: 'Preview User',
        email: 'preview@example.com',
        emailVerified: false,
        deviceId: null,
        circleId: null,
        simulated: false,
      }
    },
  }

const circleService: Pick<
  AccountFoundationService,
  'createCircle' |
  'acceptInvitation' |
  'createInvitation'
> = {
  async createCircle(input) {
    return {
      circle: {
        ...DEFAULT_CIRCLE,
        circleName: input.circleName,
        description:
          input.description ?? null,
      },
      membership: PREVIEW_MEMBERSHIP,
      identity: PREVIEW_IDENTITY,
    }
  },

  async acceptInvitation(code) {
    if (code !== PREVIEW_CODE) {
      throw new Error(
        'Invalid preview invitation code.',
      )
    }

    return {
      application: {
        applicationId: 'preview_application',
        invitationId: 'preview_invitation',
        circleId: 'preview_circle',
        userId: 'preview_user',
        deviceId: 'preview_device',
        status: 'PENDING_APPROVAL',
        submittedAt: NOW,
        updatedAt: NOW,
        decidedAt: null,
        decidedByMemberId: null,
        approvedMemberId: null,
      },
      verificationAccessGranted: false,
    }
  },

  async createInvitation(circleId) {
    return {
      invitationId: 'preview_invitation',
      circleId,
      invitationCode: PREVIEW_CODE,
      createdAt: NOW,
      expiresAt: EXPIRY,
      status: 'ISSUED',
    }
  },
}

export function AccountPreview({ initialFrame = 'signup' }: { initialFrame?: PreviewFrame } = {}) {
  const [frame, setFrame] =
    useState<PreviewFrame>(initialFrame)

  const [revision, setRevision] =
    useState(0)

  const [circle, setCircle] =
    useState<AccountCircle>(DEFAULT_CIRCLE)

  const [notice, setNotice] =
    useState('')

  const [accessReady, setAccessReady] = useState(false)

  const [statusMessage, setStatusMessage] =
    useState('')

  const presentation: OnboardingPresentation = {
    circleName: circle.circleName,
    membership: {
      label: accessReady ? 'Active' : 'Pending approval',
      description: accessReady
        ? 'Preview membership is active.'
        : 'Administrator approval is required.',
      tone: accessReady ? 'positive' : 'pending',
    },
    device: {
      label: accessReady ? 'Trusted' : 'Trust pending',
      description: accessReady
        ? 'Preview device is registered and trusted.'
        : 'Device trust has not been confirmed.',
      tone: accessReady ? 'positive' : 'pending',
    },
    credential: {
      label: 'Not confirmed',
      description:
        'Credential readiness is independent of account access.',
      tone: 'neutral',
    },
    access: {
      label: accessReady ? 'Access granted' : 'Access restricted',
      description: accessReady
        ? 'Preview verification access is available.'
        : 'Membership and device trust must be confirmed.',
      tone: accessReady ? 'positive' : 'restricted',
    },
    canContinue: accessReady,
    canRetryProvisioning: false,
  }

  function openFrame(next: PreviewFrame) {
    setFrame(next)
    setNotice('')
    setRevision(previous => previous + 1)

    window.scrollTo({
      top: 0,
      behavior: 'instant',
    })
  }

  function showStatus(message: string, ready = false) {
    setAccessReady(ready)
    setStatusMessage(message)
    openFrame('status')
  }

  function checkStatus() {
    showStatus(
      'Authoritative onboarding status will be retrieved during shared authentication integration.',
    )
  }

  return (
    <div className="dp-dashboard-theme">
      <aside
        aria-label="Development preview controls"
        style={{
          position: 'relative',
          zIndex: 2,
          padding: 'var(--dp-space-4)',
          background: 'var(--dp-bg-surface)',
          borderBottom:
            '1px solid var(--dp-border)',
        }}
      >
        <strong>
          Person 1 - Account Frame Preview
        </strong>

        <p>
          Development preview only.
          All operations use fictional data.
          No live accounts, circles or
          invitations are created.
        </p>

        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            gap: 'var(--dp-space-2)',
          }}
        >
          {FRAMES.map(item => (
            <Button
              key={item.value}
              variant={
                frame === item.value
                  ? 'primary'
                  : 'secondary'
              }
              onClick={() =>
                openFrame(item.value)
              }
            >
              {item.label}
            </Button>
          ))}

          <Button
            variant="ghost"
            onClick={() => {
              setCircle(DEFAULT_CIRCLE)
              setStatusMessage('')
              openFrame('signup')
            }}
          >
            Reset preview
          </Button>
        </div>

        {frame === 'join' && (
          <p>
            Test invitation code: {PREVIEW_CODE}
          </p>
        )}

        {notice && (
          <p role="status">{notice}</p>
        )}
      </aside>

      {frame === 'signup' && (
        <AccountSignUpPage
          key={`signup-${revision}`}
          registrationService={
            registrationService
          }
          onLogin={() => openFrame('login')}
        />
      )}

      {frame === 'login' && (
        <AccountLoginPage
          key={`login-${revision}`}
          onAuthenticate={async () => {
            openFrame('device')
          }}
          onSignUp={() => openFrame('signup')}
          onDemoLogin={() => {
            setNotice(
              'Demo Login remains available in the original application.',
            )
          }}
        />
      )}

      {frame === 'device' && (
        <AccountRegisterDevicePage
          key={`device-${revision}`}
          onRegister={async () => {}}
          onContinue={() =>
            openFrame('choice')
          }
        />
      )}

      {frame === 'choice' && (
        <AccountCircleChoicePage
          key={`choice-${revision}`}
          canCreateCircle={true}
          canJoinCircle={true}
          onCreateCircle={() =>
            openFrame('create')
          }
          onJoinCircle={() =>
            openFrame('join')
          }
          onCheckStatus={checkStatus}
        />
      )}

      {frame === 'create' && (
        <AccountCreateCirclePage
          key={`create-${revision}`}
          service={circleService}
          canCreateCircle={true}
          onCreated={result => {
            setCircle(result.circle)
            openFrame('invite')
          }}
          onBack={() => openFrame('choice')}
          onCheckStatus={checkStatus}
        />
      )}

      {frame === 'join' && (
        <AccountJoinCirclePage
          key={`join-${revision}`}
          service={circleService}
          canJoinCircle={true}
          onJoined={() => {
            showStatus(
              'Membership application submitted in preview. Administrator approval is required. Verification access has not been granted.',
            )
          }}
          onBack={() => openFrame('choice')}
          onCheckStatus={checkStatus}
        />
      )}

      {frame === 'invite' && (
        <AccountInviteMembersPage
          key={`invite-${revision}`}
          circleId={circle.circleId}
          circleName={circle.circleName}
          canInviteMembers={true}
          service={circleService}
          onContinue={() => {
            showStatus(
              'Circle creation completed in development preview.', true,
            )
          }}
          onCheckStatus={checkStatus}
        />
      )}

      {frame === 'status' && (
        <OnboardingStatusPage
          presentation={presentation}
          feedback={statusMessage}
          onRefresh={() =>
            setStatusMessage(
              'Development preview status refreshed.',
            )
          }
        />
      )}
    </div>
  )
}
