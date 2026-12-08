/**
 * DeepProof - Onboarding Status
 *
 * Frame 07
 *
 * Presents authoritative membership, device,
 * credential and verification access information.
 *
 * Credential readiness remains separate from
 * foundation onboarding readiness.
 */

import type { ReactNode } from 'react'

import {
  UsersRound,
  Smartphone,
  LockKeyhole,
  RefreshCw,
} from 'lucide-react'

import { useNavigate } from 'react-router'

import { BackgroundWaves } from '../components/common/BackgroundWaves'

import { Card } from '../components/ui/Card'
import { Button } from '../components/ui/Button'

import {
  CredentialStatusCard,
} from '../components/verification/CredentialStatusCard'

import type {
  CredentialPresentationTone,
} from '../components/verification/CredentialStatusCard'

import { ROUTES } from '../routes/paths'

import './onboarding-status.css'

// 1. Presentation contracts

interface StatusInformation {
  readonly label: string
  readonly description: string
  readonly tone: CredentialPresentationTone
}

export interface OnboardingPresentation {
  readonly circleName: string | null
  readonly membership: StatusInformation
  readonly device: StatusInformation
  readonly credential: StatusInformation
  readonly access: StatusInformation
  readonly canContinue: boolean
  readonly canRetryProvisioning: boolean
}

interface OnboardingStatusPageProps {
  readonly presentation?: OnboardingPresentation | undefined
  readonly refreshing?: boolean | undefined
  readonly provisioning?: boolean | undefined
  readonly feedback?: string | undefined
  readonly onRefresh?: (() => void) | undefined
  readonly onRetryProvisioning?: (() => void) | undefined
}

// 2. Unavailable presentation state

const UNAVAILABLE_PRESENTATION: OnboardingPresentation = {
  circleName: null,

  membership: {
    label: 'Status unavailable',
    description:
      'We could not load your circle membership information.',
    tone: 'neutral',
  },

  device: {
    label: 'Status unavailable',
    description:
      'We could not check whether your device is registered and trusted by your circle.',
    tone: 'neutral',
  },

  credential: {
    label: 'Status unavailable',
    description:
      'We could not check whether your verification credential is ready.',
    tone: 'neutral',
  },

  access: {
    label: 'Access not confirmed',
    description:
      'Your membership and device trust must be confirmed before verification features become available.',
    tone: 'neutral',
  },

  canContinue: false,
  canRetryProvisioning: false,
}

// 3. Reusable onboarding status card

interface OnboardingCardProps {
  readonly title: string
  readonly icon: ReactNode
  readonly information: StatusInformation
}

function OnboardingCard({
  title,
  icon,
  information,
}: OnboardingCardProps) {
  return (
    <Card
      className="onboarding-status-card"
      padding="md"
    >
      <div className="onboarding-card-header">
        <span className="onboarding-card-icon">
          {icon}
        </span>

        <h2>{title}</h2>
      </div>

      <span
        className={
          `onboarding-card-status onboarding-card-status--${information.tone}`
        }
      >
        {information.label}
      </span>

      <p>{information.description}</p>
    </Card>
  )
}

// 4. Onboarding Status page

export function OnboardingStatusPage({
  presentation = UNAVAILABLE_PRESENTATION,
  refreshing = false,
  provisioning = false,
  feedback,
  onRefresh,
  onRetryProvisioning,
}: OnboardingStatusPageProps) {
  const navigate = useNavigate()

  const busy = refreshing || provisioning

  function continueToDashboard() {
    if (!presentation.canContinue || busy) {
      return
    }

    navigate(ROUTES.DASHBOARD)
  }

  return (
    <section
      className="onboarding-status-page"
      aria-labelledby="onboarding-status-title"
    >

      {/* 5. Full-page background artwork */}

      <div
        className="onboarding-background"
        aria-hidden="true"
      >
        <BackgroundWaves />
      </div>

      {/* 6. Onboarding content */}

      <div
        className="onboarding-status-content"
        aria-busy={busy}
      >
        <div className="onboarding-status-heading">
          <p className="onboarding-status-step">
            Step 3 of 3 · Account readiness
          </p>

          <h1 id="onboarding-status-title">
            Onboarding Status
          </h1>

          <p className="onboarding-status-circle">
            {presentation.circleName ??
              'Trusted circle unavailable'}
          </p>
        </div>

        {/* 7. Membership status */}

        <OnboardingCard
          title="Membership"
          icon={<UsersRound aria-hidden="true" />}
          information={presentation.membership}
        />

        {/* 8. Device status */}

        <OnboardingCard
          title="Device"
          icon={<Smartphone aria-hidden="true" />}
          information={presentation.device}
        />

        {/* 9. Credential readiness */}

        <CredentialStatusCard
          label={presentation.credential.label}
          description={presentation.credential.description}
          tone={presentation.credential.tone}
        />

        {/* 10. Access restrictions */}

        <OnboardingCard
          title="Access Restrictions"
          icon={<LockKeyhole aria-hidden="true" />}
          information={presentation.access}
        />

        {/* 11. Operation feedback */}

        {feedback && (
          <p
            className="onboarding-status-feedback"
            role="status"
          >
            {feedback}
          </p>
        )}

        {/* 12. Conditional actions */}

        <div className="onboarding-status-actions">
          <Button
            variant="secondary"
            fullWidth
            disabled={busy || !onRefresh}
            loading={refreshing}
            loadingText="Refreshing status..."
            leadingIcon={
              <RefreshCw aria-hidden="true" />
            }
            onClick={() => onRefresh?.()}
          >
            Refresh Status
          </Button>

          {presentation.canRetryProvisioning &&
            onRetryProvisioning && (
              <Button
                variant="secondary"
                fullWidth
                disabled={busy}
                loading={provisioning}
                loadingText="Preparing credential..."
                onClick={onRetryProvisioning}
              >
                Retry Provisioning
              </Button>
            )}

          <Button
            variant="primary"
            fullWidth
            disabled={
              busy ||
              !presentation.canContinue
            }
            onClick={continueToDashboard}
          >
            Continue to Dashboard
          </Button>
        </div>

      </div>
    </section>
  )
}