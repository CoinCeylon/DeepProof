import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router'

import { useAuth } from '../hooks/useAuth'
import { useAccountOnboarding } from '../hooks/useAccountOnboarding'

import {
  AccountCircleManagement,
} from '../components/foundation/AccountCircleManagement'

import type {
  AccountCircleTab,
} from '../components/foundation/AccountCircleManagement'

import {
  AccountInviteMembersPage,
} from '../pages/AccountInviteMembersPage'

import {
  FoundationMembersPage,
  FoundationDevicesPage,
} from '../pages/FoundationPages'

import {
  createAccountDeviceService,
} from '../services/accountDeviceApi'

import { ROUTES } from './paths'

interface AccountCircleManagementRouteProps {
  readonly tab: AccountCircleTab
}

export function AccountCircleManagementRoute({
  tab,
}: AccountCircleManagementRouteProps) {
  const navigate = useNavigate()

  const {
    identity,
    apiClient,
    sessionSignal,
    sessionVersion,
    refreshIdentity,
    invalidateSession,
  } = useAuth()

  const onboarding = useAccountOnboarding()

  const deviceService = useMemo(
    () => createAccountDeviceService(apiClient),
    [apiClient],
  )

  const [inviteSession, setInviteSession] =
    useState<number | null>(null)

  const [reconciling, setReconciling] =
    useState(false)

  const [reconciliationError, setReconciliationError] =
    useState(false)

  async function reconcileSession() {
    if (reconciling || sessionSignal.aborted) {
      return
    }

    setReconciling(true)
    setReconciliationError(false)

    try {
      await refreshIdentity()
      onboarding.refresh()
    } catch {
      setReconciliationError(true)
    } finally {
      setReconciling(false)
    }
  }

  if (identity?.simulated === true) {
    return tab === 'members'
      ? <FoundationMembersPage />
      : <FoundationDevicesPage />
  }

  if (reconciling) {
    return (
      <div role="status" aria-live="polite">
        Checking your account status...
      </div>
    )
  }

  if (reconciliationError) {
    return (
      <section>
        <h1>Account status requires confirmation</h1>

        <p role="alert">
          Check your current account status before continuing.
        </p>

        <button
          type="button"
          onClick={() => void reconcileSession()}
        >
          Check status
        </button>
      </section>
    )
  }

  if (onboarding.phase === 'error') {
    return (
      <section>
        <h1>Unable to load circle information</h1>

        <p role="alert">{onboarding.error}</p>

        <button
          type="button"
          onClick={onboarding.refresh}
        >
          Try again
        </button>
      </section>
    )
  }

  if (
    onboarding.phase !== 'ready' ||
    onboarding.data === null
  ) {
    return (
      <div role="status" aria-live="polite">
        Loading circle information...
      </div>
    )
  }

  const data = onboarding.data

  if (
    sessionSignal.aborted ||
    !onboarding.verificationReady ||
    data.circle === null ||
    data.membership === null
  ) {
    return (
      <section>
        <h1>Circle access unavailable</h1>

        <button
          type="button"
          onClick={() =>
            navigate(ROUTES.ONBOARDING_STATUS)
          }
        >
          Check account status
        </button>
      </section>
    )
  }

  if (inviteSession === sessionVersion) {
    return (
      <AccountInviteMembersPage
          embedded
        circleId={data.circle.circleId}
        circleName={data.circle.circleName}
        canInviteMembers={
          data.membership.status === 'ACTIVE' &&
          data.membership.permissions.includes('INVITE_MEMBER')
        }
        service={onboarding.service}
        onContinue={() => setInviteSession(null)}
        onCheckStatus={() => {
          setInviteSession(null)
          void reconcileSession()
        }}
      />
    )
  }

  return (
    <AccountCircleManagement
      identity={data.identity}
      sessionSignal={sessionSignal}
      foundationService={onboarding.service}
      deviceService={deviceService}
      tab={tab}
      onTabChange={next =>
        navigate(
          next === 'members'
            ? ROUTES.CIRCLE_MEMBERS
            : ROUTES.CIRCLE_DEVICES,
        )
      }
      onInvite={() =>
        setInviteSession(sessionVersion)
      }
      onVerificationRules={() =>
        navigate(ROUTES.CIRCLE_RULES)
      }
      onSessionInvalidated={() => {
        invalidateSession()

        navigate(ROUTES.LOGIN, {
          replace: true,
          state: { deviceReported: true },
        })
      }}
      onReconcileSession={() =>
        void reconcileSession()
      }
    />
  )
}
