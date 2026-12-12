import {
  useEffect,
  useRef,
  useState,
} from 'react'

import {
  UserPlus,
  Copy,
  Check,
} from 'lucide-react'

import {
  BrandLogo,
} from '../components/common/BrandLogo'

import {
  DashboardBackgroundWaves,
} from '../components/layout/DashboardBackgroundWaves'

import { Button } from '../components/ui/Button'

import type {
  AccountFoundationService,
} from '../services/accountFoundationApi'

import type {
  CreatedInvitation,
} from '../types/accountFoundation'

import { ApiError } from '../services/apiClient'

import '../styles/dashboard.css'
import './accountOnboarding.css'

export interface AccountInviteMembersPageProps {
  circleId: string
  circleName: string
  canInviteMembers: boolean

  service: Pick<
    AccountFoundationService,
    'createInvitation'
  >

  embedded?: boolean
  onContinue: () => void
  onCheckStatus: () => void
}

function invitationError(
  failure: unknown,
): string {
  if (failure instanceof ApiError) {
    if (failure.info.status === 401) {
      return 'Your session has expired. Please log in again.'
    }

    if (failure.info.status === 403) {
      return 'You do not currently have permission to invite members.'
    }

    if (failure.info.status === 429) {
      return 'Too many attempts. Please try again later.'
    }
  }

  return 'Unable to confirm invitation creation. Check your current circle status before trying again.'
}

export function AccountInviteMembersPage({
  circleId,
  circleName,
  canInviteMembers,
  service,
  embedded = false,
  onContinue,
  onCheckStatus,
}: AccountInviteMembersPageProps) {
  const [invitation, setInvitation] =
    useState<CreatedInvitation | null>(null)

  const [pending, setPending] =
    useState(false)

  const [uncertain, setUncertain] =
    useState(false)

  const [copied, setCopied] =
    useState(false)

  const [error, setError] =
    useState('')

  const [copyError, setCopyError] =
    useState('')

  const operation =
    useRef<AbortController | null>(null)

  useEffect(() => {
    return () => operation.current?.abort()
  }, [])

  async function generateInvitation() {
    if (
      operation.current ||
      !canInviteMembers ||
      uncertain ||
      invitation !== null
    ) {
      return
    }

    const controller = new AbortController()

    operation.current = controller

    setPending(true)
    setError('')
    setCopied(false)
    setCopyError('')

    try {
      const result =
        await service.createInvitation(
          circleId,
          controller.signal,
        )

      if (!controller.signal.aborted) {
        setInvitation(result)
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(invitationError(failure))
        setUncertain(true)
      }
    } finally {
      if (operation.current === controller) {
        operation.current = null
      }

      if (!controller.signal.aborted) {
        setPending(false)
      }
    }
  }

  async function copyInvitation() {
    if (!invitation) {
      return
    }

    setCopyError('')
    setCopied(false)

    try {
      await navigator.clipboard.writeText(
        invitation.invitationCode,
      )

      setCopied(true)
    } catch {
      setCopyError(
        'Unable to copy automatically. Select and copy the invitation code manually.',
      )
    }
  }

  return (
    <main className={embedded ? "dp-dashboard-theme account-onboarding-page account-invitation-embedded" : "dp-dashboard-theme account-onboarding-page"}>
      <DashboardBackgroundWaves />

      <section
        className="account-onboarding-card"
        aria-labelledby="invite-members-heading"
      >
        <div className="account-onboarding-brand">
          <BrandLogo
            variant="horizontal"
            theme="dark"
          />

          <p className="account-onboarding-tagline">
            Trust beyond appearances.
          </p>
        </div>

        <div className="account-circle-form-icon">
          <UserPlus
            size={32}
            aria-hidden="true"
          />
        </div>

        <p className="account-onboarding-step">Step 3 of 3 - Invitations &amp; onboarding status</p>
        <h1 id="invite-members-heading">
          Invite Members
        </h1>

        <p>
          Invite people you trust to join
          your circle.
        </p>

        <div className="account-invitation-circle">
          <small>Trusted circle</small>
          <strong>{circleName}</strong>
        </div>

        <div className="account-onboarding-form">
          <p className="account-onboarding-notice">
            Each invitation code can be used
            once and expires after 24 hours.
            New members require administrator
            approval before joining.
          </p>

          {!canInviteMembers && (
            <p role="status">
              Invitation creation is not
              currently available for your
              account.
            </p>
          )}

          {invitation === null && (
            <Button
              type="button"
              variant="primary"
              disabled={
                pending ||
                uncertain ||
                !canInviteMembers
              }
              onClick={() => {
                void generateInvitation()
              }}
            >
              {pending
                ? 'Generating invitation...'
                : 'Generate Invitation Code'}
            </Button>
          )}

          {invitation !== null && (
            <div className="account-invitation-result">
              <p role="status">
                Invitation generated successfully.
              </p>

              <label htmlFor="generated-invitation-code">
                Invitation code
              </label>

              <input
                id="generated-invitation-code"
                className="account-invitation-code"
                value={invitation.invitationCode}
                readOnly
                autoComplete="off"
                spellCheck={false}
                onFocus={event =>
                  event.currentTarget.select()
                }
              />

              <Button
                type="button"
                variant="secondary"
                onClick={() => {
                  void copyInvitation()
                }}
              >
                {copied ? (
                  <Check
                    size={18}
                    aria-hidden="true"
                  />
                ) : (
                  <Copy
                    size={18}
                    aria-hidden="true"
                  />
                )}

                {copied
                  ? 'Copied'
                  : 'Copy Invitation Code'}
              </Button>

              <small>
                Expires:{' '}
                <time dateTime={invitation.expiresAt}>
                  {new Date(
                    invitation.expiresAt,
                  ).toLocaleString()}
                </time>
              </small>

              {copied && (
                <small role="status">
                  Invitation code copied.
                </small>
              )}

              {copyError && (
                <p
                  role="alert"
                  className="account-onboarding-error"
                >
                  {copyError}
                </p>
              )}

              <p className="account-onboarding-notice">
                Share this code privately with
                your intended circle member.
              </p>
            </div>
          )}

          {error && (
            <p
              role="alert"
              className="account-onboarding-error"
            >
              {error}
            </p>
          )}

          {uncertain && (
            <Button
              type="button"
              variant="secondary"
              onClick={onCheckStatus}
            >
              Check circle status
            </Button>
          )}

          <Button
            type="button"
            variant={
              invitation
                ? 'primary'
                : 'ghost'
            }
            disabled={pending || uncertain}
            onClick={onContinue}
          >
            {invitation
              ? 'Continue'
              : 'Invite Members Later'}
          </Button>
        </div>
      </section>
    </main>
  )
}
