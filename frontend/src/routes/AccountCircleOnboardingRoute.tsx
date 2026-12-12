import { useState } from 'react'
import { Navigate } from 'react-router'

import { useAuth } from '../hooks/useAuth'
import { useAccountOnboarding } from '../hooks/useAccountOnboarding'

import {
  AccountCircleChoicePage,
} from '../pages/AccountCircleChoicePage'

import {
  AccountCreateCirclePage,
  AccountJoinCirclePage,
} from '../pages/AccountCircleForms'

import {
  AccountInviteMembersPage,
} from '../pages/AccountInviteMembersPage'

import { ROUTES } from './paths'

type CircleStep = 'choice' | 'create' | 'join'

export function AccountCircleOnboardingRoute() {


  const { refreshIdentity } = useAuth()

  const onboarding = useAccountOnboarding()

  const [step, setStep] =
    useState<CircleStep>('choice')

  const [reconciling, setReconciling] =
    useState(false)

  const [reconciliationError, setReconciliationError] =
    useState(false)

  const [createdCircleId, setCreatedCircleId] =
    useState<string | null>(null)

  const [continueToStatus, setContinueToStatus] =
    useState(false)

  async function reconcile(
    nextCircleId: string | null = null,
  ) {
    if (reconciling) {
      return
    }

    setCreatedCircleId(nextCircleId)
    setReconciling(true)
    setReconciliationError(false)

    try {
      await refreshIdentity()

      if (nextCircleId !== null) {
        onboarding.refresh()
      } else {

        setContinueToStatus(true)
      }
    } catch {
      setReconciliationError(true)
    } finally {
      setReconciling(false)
    }
  }

  if (reconciling) {
    return (
      <div role="status" aria-live="polite">
        Checking your latest account status...
      </div>
    )
  }

  if (reconciliationError) {
    return (
      <section>
        <h1>Account status requires confirmation</h1>

        <p role="alert">
          Your previous operation may have completed.
          Check your account status before trying again.
        </p>

        <button
          type="button"
          onClick={() => void reconcile(createdCircleId)}
        >
          Check status
        </button>
      </section>
    )
  }

  if (continueToStatus) {
    return (
      <Navigate
        to={ROUTES.ONBOARDING_STATUS}
        replace
      />
    )
  }

  if (onboarding.phase === 'error') {
    return (
      <section>
        <h1>Unable to check circle eligibility</h1>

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
        Checking circle eligibility...
      </div>
    )
  }

  const data = onboarding.data

  if (
    createdCircleId !== null &&
    data.circle?.circleId === createdCircleId &&
    data.membership?.circleId === createdCircleId &&
    data.membership.userId === data.identity.userId
  ) {
    return (
      <AccountInviteMembersPage
        circleId={data.circle.circleId}
        circleName={data.circle.circleName}
        canInviteMembers={
          data.membership.status === 'ACTIVE' &&
          data.membership.permissions.includes('INVITE_MEMBER')
        }
        service={onboarding.service}
        onContinue={() => void reconcile()}
        onCheckStatus={() => void reconcile()}
      />
    )
  }

  if (
    onboarding.destination !==
    ROUTES.ONBOARDING_CIRCLE
  ) {
    return (
      <Navigate
        to={
          onboarding.destination ??
          ROUTES.ONBOARDING_STATUS
        }
        replace
      />
    )
  }

  if (step === 'create' && data.canCreateCircle) {
    return (
      <AccountCreateCirclePage
        service={onboarding.service}
        canCreateCircle={data.canCreateCircle}
        onCreated={result => void reconcile(result.circle.circleId)}
        onBack={() => setStep('choice')}
        onCheckStatus={() => void reconcile()}
      />
    )
  }

  if (step === 'join' && data.canJoinCircle) {
    return (
      <AccountJoinCirclePage
        service={onboarding.service}
        canJoinCircle={data.canJoinCircle}
        onJoined={() => void reconcile()}
        onBack={() => setStep('choice')}
        onCheckStatus={() => void reconcile()}
      />
    )
  }

  return (
    <AccountCircleChoicePage
      canCreateCircle={data.canCreateCircle}
      canJoinCircle={data.canJoinCircle}
      onCreateCircle={() => setStep('create')}
      onJoinCircle={() => setStep('join')}
      onCheckStatus={() => void reconcile()}
    />
  )
}
