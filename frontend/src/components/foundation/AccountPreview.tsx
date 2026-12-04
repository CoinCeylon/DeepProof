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

const NOW = '2026-12-04T10:00:00.000000Z'

const EXPIRY = '2026-12-05T10:00:00.000000Z'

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

export function AccountPreview() {
  const [frame, setFrame] =
    useState<PreviewFrame>('signup')

  const [revision, setRevision] =
    useState(0)

  const [circle, setCircle] =
    useState<AccountCircle>(DEFAULT_CIRCLE)

  const [notice, setNotice] =
    useState('')

  const [statusMessage, setStatusMessage] =
    useState('')

  function openFrame(next: PreviewFrame) {
    setFrame(next)
    setNotice('')
    setRevision(previous => previous + 1)

    window.scrollTo({
      top: 0,
      behavior: 'instant',
    })
  }

  function showStatus(message: string) {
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
              'Circle creation and invitation preview completed. Continue to Person 5 onboarding status during consolidation.',
            )
          }}
          onCheckStatus={checkStatus}
        />
      )}

      {frame === 'status' && (
        <section
          aria-label="Preview workflow result"
          style={{
            maxWidth: '640px',
            margin: '48px auto',
            padding: 'var(--dp-space-6)',
            background: 'var(--dp-bg-surface)',
            border:
              '1px solid var(--dp-border)',
            borderRadius: 'var(--dp-radius-lg)',
          }}
        >
          <h1>Preview workflow result</h1>

          <p role="status">
            {statusMessage}
          </p>

          <p>
            This is a development checkpoint,
            not the production Onboarding Status
            screen.
          </p>

          <Button
            variant="secondary"
            onClick={() =>
              openFrame('choice')
            }
          >
            Return to circle choice
          </Button>
        </section>
      )}
    </div>
  )
}
