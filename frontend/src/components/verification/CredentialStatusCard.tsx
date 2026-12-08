/**
 * DeepProof - Corroboration Credential Status
 *
 * Presents credential readiness independently
 * from membership and device trust.
 */

import { ShieldCheck } from 'lucide-react'

import { Card } from '../ui/Card'

// 1. Presentation contract

export type CredentialPresentationTone =
  | 'positive'
  | 'pending'
  | 'restricted'
  | 'neutral'

export interface CredentialStatusCardProps {
  readonly label: string
  readonly description: string
  readonly tone: CredentialPresentationTone
  readonly restriction?: string
}

// 2. Credential status card

export function CredentialStatusCard({
  label,
  description,
  tone,
  restriction,
}: CredentialStatusCardProps) {
  return (
    <Card
      className="verification-status-card onboarding-status-card"
      padding="md"
    >
      <div className="onboarding-card-header">
        <span className="onboarding-card-icon">
          <ShieldCheck aria-hidden="true" />
        </span>

        <h2>Corroboration Credential</h2>
      </div>

      <span
        className={
          `onboarding-card-status onboarding-card-status--${tone}`
        }
      >
        {label}
      </span>

      <p>{description}</p>

      {restriction && (
        <p>{restriction}</p>
      )}
    </Card>
  )
}