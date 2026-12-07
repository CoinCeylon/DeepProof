/**
 * DeepProof - Verification Result Presentation
 *
 * Frame 14A - Directly Authorised.
 * Frame 14A-1 - Expanded Technical Details.
 * Frame 14B - Rejected.
 * Frame 14D - Unverified.
 *
 * Authoritative outcomes must be supplied
 * by the consolidated backend.
 *
 * This component does not evaluate evidence,
 * generate proofs or determine authorisation.
 */

import { useId, useState } from 'react'

import { Link } from 'react-router'

import {
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  CircleAlert,
  CircleX,
  FileText,
  Fingerprint,
  LockKeyhole,
  ShieldCheck,
  Smartphone,
  UsersRound,
} from 'lucide-react'

import type { ReactNode } from 'react'

import { BackgroundWaves } from '../components/common/BackgroundWaves'

import {
  Button,
  Card,
  Dialog,
  EmptyState,
} from '../components/ui'

import { ROUTES } from '../routes/paths'

import './verification-result.css'

// 1. Presentation contracts

export type VerificationOutcome =
  | 'DIRECTLY_AUTHORISED'
  | 'REJECTED'
  | 'UNVERIFIED'

export type VerificationTone =
  | 'positive'
  | 'negative'
  | 'warning'
  | 'neutral'

export type ProofVerificationMode =
  | 'REAL_MIDNIGHT'
  | 'SIMULATED'
  | 'LOCAL_MIDNIGHT_PROTOTYPE'

export type ProofVerificationStatus =
  | 'VERIFIED'
  | 'PENDING'
  | 'REJECTED'
  | 'UNAVAILABLE'
  | 'NOT_APPLICABLE'

export interface ProofPresentation {
  readonly verificationMode:
    ProofVerificationMode | null

  readonly proofVerificationStatus:
    ProofVerificationStatus | null

  readonly proofVerificationReasonCode?: string | null
  readonly proofRef?: string | null
  readonly verifiedAt?: string | null
  readonly contextVersion?: number | null
  readonly contextDigest?: string | null
  readonly proofDigest?: string | null
  readonly verifierKeySha256?: string | null
}

export interface VerificationCheck {
  readonly label: string
  readonly description: string
  readonly tone: VerificationTone
}

export interface VerificationTechnicalDetails {
  readonly policyVersion?: string
  readonly outcomeReasonCode?: string
  readonly signatureVerification?: string
  readonly requestIntegrity?: string
  readonly historicalDeviceTrust?: string
  readonly currentDeviceTrust?: string
  readonly acceptedAt?: string

  readonly directMidnightRequired?:
    boolean | null

  readonly corroborationProof?:
    ProofPresentation | null

  readonly cardanoStatus?: string
  readonly cardanoNetwork?: string
  readonly receiptReference?: string
}

export interface VerificationResultPresentation {
  readonly outcome: VerificationOutcome
  readonly explanation: string

  readonly requestId: string
  readonly expectedSender: string
  readonly amount: string
  readonly destination: string
  readonly requester: string
  readonly channel: string
  readonly requestDescription: string

  readonly directResponse: VerificationCheck
  readonly corroboration: VerificationCheck
  readonly integrity: VerificationCheck
  readonly deviceValidation: VerificationCheck

  readonly technical:
    VerificationTechnicalDetails

  readonly receiptStatus:
    | 'available'
    | 'pending'
    | 'unavailable'

  readonly guidance: string
}

interface VerificationResultPageProps {
  readonly presentation?:
    VerificationResultPresentation

  readonly initiallyExpanded?: boolean
  readonly preview?: boolean

  readonly onRefresh?: () => void
  readonly onViewReceipt?: () => void
}

// 2. Outcome presentation settings

const OUTCOMES = {
  DIRECTLY_AUTHORISED: {
    label: 'Directly Authorised',
    tone: 'positive',
    icon: CheckCircle2,
  },

  REJECTED: {
    label: 'Rejected',
    tone: 'negative',
    icon: CircleX,
  },

  UNVERIFIED: {
    label: 'Unverified',
    tone: 'warning',
    icon: CircleAlert,
  },
} as const

// 3. Midnight proof presentation

export function getProofPresentationLabel(
  proof: ProofPresentation | null | undefined,
): string {
  if (!proof) {
    return 'Verification information unavailable'
  }

  switch (proof.proofVerificationStatus) {
    case 'PENDING':
      return 'Verification pending'

    case 'REJECTED':
      return 'Proof verification rejected'

    case 'UNAVAILABLE':
      return 'Verification unavailable'

    case 'NOT_APPLICABLE':
      return 'Not applicable'

    case 'VERIFIED':
      switch (proof.verificationMode) {
        case 'REAL_MIDNIGHT':
          return 'Genuine Midnight verified'

        case 'SIMULATED':
          return 'Simulated verification'

        case 'LOCAL_MIDNIGHT_PROTOTYPE':
          return 'Local prototype verification'

        default:
          return 'Verification mode unavailable'
      }

    default:
      return 'Verification information unavailable'
  }
}

// 4. Reusable verification card

function CheckCard({
  title,
  check,
  icon,
  className,
}: {
  readonly title: string
  readonly check: VerificationCheck
  readonly icon: ReactNode
  readonly className?: string
}) {
  return (
    <Card
      padding="md"
      className={[
        'result-check-card',
        className,
      ].filter(Boolean).join(' ')}
    >
      <div className="result-check-heading">
        <span
          className="result-check-icon"
          aria-hidden="true"
        >
          {icon}
        </span>

        <h2>{title}</h2>
      </div>

      <p
        className={
          `result-check-label result-tone--${check.tone}`
        }
      >
        {check.label}
      </p>

      <p className="result-check-description">
        {check.description}
      </p>
    </Card>
  )
}

// 5. Read-only technical information

function TechnicalField({
  label,
  value,
}: {
  readonly label: string
  readonly value:
    string | number | null | undefined
}) {
  return (
    <div className="result-technical-field">
      <dt>{label}</dt>

      <dd>
        {value ?? 'Unavailable'}
      </dd>
    </div>
  )
}

// 6. Expanded technical details

function TechnicalDetails({
  technical,
  receiptStatus,
  initiallyExpanded,
}: {
  readonly technical:
    VerificationTechnicalDetails

  readonly receiptStatus:
    VerificationResultPresentation['receiptStatus']

  readonly initiallyExpanded: boolean
}) {
  const [expanded, setExpanded] =
    useState(initiallyExpanded)

  const contentId = useId()

  const directMidnight =
    technical.directMidnightRequired === false
      ? 'Not required'
      : technical.directMidnightRequired === true
        ? 'Required'
        : 'Unavailable'

  const proofLabel =
    getProofPresentationLabel(
      technical.corroborationProof,
    )

  const proof =
    technical.corroborationProof

  const receiptLabel =
    receiptStatus === 'available'
      ? 'Available'
      : receiptStatus === 'pending'
        ? 'Pending'
        : 'Unavailable'

  return (
    <Card
      className="result-technical-card"
      padding="none"
    >
      <button
        type="button"
        className="result-technical-toggle"
        aria-expanded={expanded}
        aria-controls={contentId}
        onClick={() =>
          setExpanded(current => !current)
        }
      >
        <span className="result-technical-title">
          {expanded ? (
            <ChevronUp
              size={18}
              aria-hidden="true"
            />
          ) : (
            <ChevronDown
              size={18}
              aria-hidden="true"
            />
          )}

          Technical details
        </span>

        <span className="result-technical-summary">
          Midnight: {directMidnight}
          {' · '}
          Cardano: {
            technical.cardanoStatus ??
              'Unavailable'
          }
        </span>
      </button>

      <div
        id={contentId}
        className="result-technical-content"
        hidden={!expanded}
      >
        <h3>Verification information</h3>

        <dl className="result-technical-grid">
          <TechnicalField
            label="Outcome reason"
            value={technical.outcomeReasonCode}
          />

          <TechnicalField
            label="Policy version"
            value={technical.policyVersion}
          />

          <TechnicalField
            label="Signature verification"
            value={technical.signatureVerification}
          />

          <TechnicalField
            label="Request integrity"
            value={technical.requestIntegrity}
          />

          <TechnicalField
            label="Historical device trust"
            value={technical.historicalDeviceTrust}
          />

          <TechnicalField
            label="Current device trust"
            value={technical.currentDeviceTrust}
          />

          <TechnicalField
            label="Accepted at"
            value={technical.acceptedAt}
          />

          <TechnicalField
            label="Direct response Midnight requirement"
            value={directMidnight}
          />
        </dl>

        <div className="result-technical-section">
          <h3>Corroboration proof</h3>

          <p className="result-proof-label">
            {proofLabel}
          </p>

          <dl className="result-technical-grid">
            <TechnicalField
              label="Verification mode"
              value={proof?.verificationMode}
            />

            <TechnicalField
              label="Proof verification status"
              value={proof?.proofVerificationStatus}
            />

            <TechnicalField
              label="Proof verification reason"
              value={proof?.proofVerificationReasonCode}
            />

            <TechnicalField
              label="Verified at"
              value={proof?.verifiedAt}
            />

            {proof?.contextVersion != null && (
              <TechnicalField
                label="Context version"
                value={proof.contextVersion}
              />
            )}

            {proof?.proofRef && (
              <TechnicalField
                label="Proof reference"
                value={proof.proofRef}
              />
            )}

            {proof?.contextDigest && (
              <TechnicalField
                label="Context digest"
                value={proof.contextDigest}
              />
            )}

            {proof?.proofDigest && (
              <TechnicalField
                label="Proof digest"
                value={proof.proofDigest}
              />
            )}

            {proof?.verifierKeySha256 && (
              <TechnicalField
                label="Verifier key SHA-256"
                value={proof.verifierKeySha256}
              />
            )}
          </dl>

          <p className="result-technical-note">
            Proof verification alone does not
            establish accepted corroboration or
            direct sender authorisation.
          </p>
        </div>

        <div className="result-technical-section">
          <h3>Receipt information</h3>

          <dl className="result-technical-grid">
            <TechnicalField
              label="Receipt availability"
              value={receiptLabel}
            />

            <TechnicalField
              label="Cardano registration"
              value={technical.cardanoStatus}
            />

            <TechnicalField
              label="Cardano network"
              value={technical.cardanoNetwork}
            />

            {technical.receiptReference && (
              <TechnicalField
                label="Receipt reference"
                value={technical.receiptReference}
              />
            )}
          </dl>
        </div>
      </div>
    </Card>
  )
}

// 7. Verification result page

export function VerificationResultPage({
  presentation,
  initiallyExpanded = false,
  preview = false,
  onRefresh,
  onViewReceipt,
}: VerificationResultPageProps) {
  const [receiptOpen, setReceiptOpen] =
    useState(false)

  if (!presentation) {
    return (
      <section className="verification-result-page">
        <div
          className="result-background"
          aria-hidden="true"
        >
          <BackgroundWaves />
        </div>

        <h1>Request Details</h1>

        <Card className="result-summary-card">
          <EmptyState
            title="Verification result unavailable"
            description="The authoritative verification record is not available."
          />
        </Card>
      </section>
    )
  }

  const outcome =
    OUTCOMES[presentation.outcome]

  const OutcomeIcon =
    outcome.icon

  const receiptAvailable =
    presentation.receiptStatus === 'available'

  const receiptActionLabel =
    presentation.outcome === 'UNVERIFIED'
      ? 'View Verification Record'
      : 'View Receipt'

  function openReceipt() {
    if (!receiptAvailable) {
      return
    }

    if (onViewReceipt) {
      onViewReceipt()
    } else if (preview) {
      setReceiptOpen(true)
    }
  }

  return (
    <section
      className="verification-result-page"
      aria-labelledby="result-page-heading"
    >
      <div
        className="result-background"
        aria-hidden="true"
      >
        <BackgroundWaves />
      </div>

      {/* 8. Back navigation */}

      <Link
        className="result-back-link"
        to={ROUTES.REQUESTS}
      >
        <ArrowLeft
          size={18}
          aria-hidden="true"
        />

        Back to My Requests
      </Link>

      {/* 9. Page introduction */}

      <div className="result-page-heading">
        <h1 id="result-page-heading">
          Request Details
        </h1>

        <p>
          Review the verification outcome
          and supporting information for
          this request.
        </p>
      </div>

      {/* 10. Authoritative outcome banner */}

      <div
        className={
          `result-outcome-banner result-outcome--${outcome.tone}`
        }
      >
        <OutcomeIcon
          className="result-outcome-icon"
          size={28}
          aria-hidden="true"
        />

        <div>
          <h2>{outcome.label}</h2>

          <p>{presentation.explanation}</p>
        </div>
      </div>

      {/* 11. Locked request summary */}

      <Card
        className="result-summary-card"
        padding="md"
      >
        <div className="result-summary-top">
          <span className="result-request-id">
            Request {presentation.requestId}
          </span>

          <span className="result-locked-label">
            <LockKeyhole
              size={14}
              aria-hidden="true"
            />

            Locked request
          </span>
        </div>

        <h2>
          {presentation.expectedSender}
          {' · '}
          {presentation.amount}
        </h2>

        <p className="result-destination">
          {presentation.destination}
        </p>

        <p className="result-request-meta">
          Requested by {presentation.requester}
          {' · '}
          {presentation.channel}
        </p>

        <p className="result-request-description">
          {presentation.requestDescription}
        </p>
      </Card>

      {/* 12. Verification check grid */}

      <div className="result-check-grid">
        <CheckCard
          title="Direct response"
          check={presentation.directResponse}
          icon={<CheckCircle2 size={20} />}
          className="result-response-card"
        />

        <CheckCard
          title="Corroboration"
          check={presentation.corroboration}
          icon={<UsersRound size={20} />}
          className="result-response-card"
        />

        <CheckCard
          title="Integrity"
          check={presentation.integrity}
          icon={<Fingerprint size={20} />}
        />

        <CheckCard
          title="Device validation"
          check={presentation.deviceValidation}
          icon={<Smartphone size={20} />}
        />
      </div>

      {/* 13. Technical evidence */}

      <TechnicalDetails
        technical={presentation.technical}
        receiptStatus={presentation.receiptStatus}
        initiallyExpanded={initiallyExpanded}
      />

      {/* 14. Guidance and receipt action */}

      <div className="result-bottom">
        <div className="result-guidance">
          <p>{presentation.guidance}</p>

          {!receiptAvailable && (
            <p className="result-receipt-note">
              {presentation.receiptStatus === 'pending'
                ? 'Your verification receipt is not yet available.'
                : 'The verification record is currently unavailable.'}
            </p>
          )}
        </div>

        <div className="result-bottom-actions">
          {presentation.receiptStatus ===
            'pending' &&
            onRefresh && (
              <Button
                variant="secondary"
                onClick={onRefresh}
              >
                Refresh
              </Button>
            )}

          <Button
            className="result-receipt-button"
            leadingIcon={
              <FileText
                size={18}
                aria-hidden="true"
              />
            }
            disabled={
              !receiptAvailable ||
              (!preview && !onViewReceipt)
            }
            onClick={openReceipt}
          >
            {receiptActionLabel}
          </Button>
        </div>
      </div>

      {/* 15. Isolated receipt preview */}

      {receiptOpen && preview && (
        <Dialog
          open
          title="Verification record preview"
          onClose={() =>
            setReceiptOpen(false)
          }
          actions={
            <Button
              variant="secondary"
              onClick={() =>
                setReceiptOpen(false)
              }
            >
              Close
            </Button>
          }
        >
          <div className="result-receipt-preview">
            <ShieldCheck
              size={28}
              aria-hidden="true"
            />

            <p>
              Request {presentation.requestId}
            </p>

            <p>
              {outcome.label}
            </p>

            <p>
              This is an example verification
              record. No receipt has been
              generated or registered on Cardano
              by this preview.
            </p>
          </div>
        </Dialog>
      )}
    </section>
  )
}