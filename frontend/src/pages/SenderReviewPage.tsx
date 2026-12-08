/**
 * DeepProof - Sender Review Presentation
 *
 * Frame 12: Review Request - Sender mode.
 * Frame 12A: Confirm Request popup.
 * Frame 12B: Reject Request popup.
 *
 * Independent frontend presentation.
 * No real decisions are signed or submitted.
 */

import { useState } from 'react'

import { Link } from 'react-router'

import {
  ArrowLeft,
  LockKeyhole,
  Smartphone,
  ShieldCheck,
  Clock3,
  CircleAlert,
} from 'lucide-react'

import {
  BackgroundWaves,
} from '../components/common/BackgroundWaves'

import {
  Button,
  Card,
  ConfirmationDialog,
  Dialog,
  EmptyState,
} from '../components/ui'

import { ROUTES } from '../routes/paths'

import './sender-review.css'

// 1. Presentation contracts

export type SenderDecision =
  | 'CONFIRMED'
  | 'REJECTED'

export type SenderReviewDialog =
  | 'confirm'
  | 'reject'

export type SenderReviewState =
  | 'ready'
  | 'processing'
  | 'accepted'
  | 'failed'
  | 'uncertain'
  | 'expired'
  | 'cancelled'
  | 'restricted'
  | 'unavailable'

export interface SenderReviewPresentation {
  readonly requestId: string
  readonly challengeId: string

  readonly requesterName: string
  readonly expectedSenderName: string

  readonly requestType: string
  readonly channel: string
  readonly amount: string
  readonly destination: string
  readonly description: string

  readonly deviceName: string
  readonly deviceRequirement: string

  readonly timeRemaining: string
  readonly expiresAt: string

  readonly canRespond: boolean
  readonly state: SenderReviewState

  readonly acceptedDecision?: SenderDecision

  readonly restrictionReason?: string
}

interface SenderReviewPageProps {
  readonly presentation?:
    SenderReviewPresentation

  readonly initialDialog?:
    SenderReviewDialog

  readonly preview?: boolean

  readonly onSubmitDecision?: (
    decision: SenderDecision,
  ) => Promise<void>

  readonly onCheckStatus?: () => void
  readonly onRetry?: () => void
  readonly onViewResponse?: () => void
}

// 2. Response eligibility presentation

export function canReviewRespond(
  presentation:
    SenderReviewPresentation | undefined,
): boolean {
  return (
    presentation?.state === 'ready' &&
    presentation.canRespond === true
  )
}

// 3. Authoritative response state labels

const RESPONSE_STATES = {
  processing: {
    title: 'Processing',

    description:
      'Awaiting backend acceptance. Do not submit another response.',
  },

  accepted: {
    title: 'Response accepted',

    description:
      'Your accepted response is read-only and cannot be submitted again.',
  },

  failed: {
    title: 'Response not accepted',

    description:
      'Recheck response eligibility before attempting another submission.',
  },

  uncertain: {
    title: 'Acceptance unknown',

    description:
      'Check the authoritative response status before attempting any retry.',
  },

  expired: {
    title: 'Request expired',

    description:
      'This request can no longer accept a new response.',
  },

  cancelled: {
    title: 'Request cancelled',

    description:
      'The requester cancelled this request. New responses are unavailable.',
  },

  restricted: {
    title: 'Response unavailable',

    description:
      'Your account or responding device does not currently meet the required conditions.',
  },

  unavailable: {
    title: 'Review unavailable',

    description:
      'The authoritative request information is currently unavailable.',
  },
} as const

// 4. Sender review page

export function SenderReviewPage({
  presentation,
  initialDialog,
  preview = false,
  onSubmitDecision,
  onCheckStatus,
  onRetry,
  onViewResponse,
}: SenderReviewPageProps) {
  const [activeDialog, setActiveDialog] =
    useState<SenderReviewDialog | null>(
      preview &&
      canReviewRespond(presentation)
        ? initialDialog ?? null
        : null,
    )

  const [
    localDecision,
    setLocalDecision,
  ] = useState<SenderDecision | null>(
    null,
  )

  const [
    responseDetailsOpen,
    setResponseDetailsOpen,
  ] = useState(false)

  const state =
    presentation?.state ?? 'unavailable'

  const acceptedDecision =
    presentation?.acceptedDecision

  const canRespond =
    (preview || onSubmitDecision !== undefined) &&
    canReviewRespond(presentation) &&
    localDecision === null

  function closeDialog() {
    setActiveDialog(null)
  }

  function openDialog(
    dialog: SenderReviewDialog,
  ) {
    if (!canRespond) {
      return
    }

    setActiveDialog(dialog)
  }

  async function confirmDecision() {
    if (
      !canRespond ||
      activeDialog === null
    ) {
      closeDialog()
      return
    }

    const decision: SenderDecision =
      activeDialog === 'confirm'
        ? 'CONFIRMED'
        : 'REJECTED'

    try {
      if (preview) {
        setLocalDecision(decision)
      } else if (onSubmitDecision) {
        await onSubmitDecision(decision)
      }
    } catch {
      onCheckStatus?.()
    } finally {
      closeDialog()
    }
  }

  function viewResponse() {
    if (onViewResponse) {
      onViewResponse()
    } else if (preview) {
      setResponseDetailsOpen(true)
    }
  }

  const decisionRecorded =
    localDecision !== null

  const dialogIsReject =
    activeDialog === 'reject'

  const visibleState =
    state === 'ready'
      ? null
      : RESPONSE_STATES[state]

  return (
    <section
      className="sender-review-page"
      aria-labelledby="sender-review-heading"
    >
      {/* 5. Full application background */}

      {preview && (
        <div
          className="sender-review-background"
          aria-hidden="true"
        >
          <BackgroundWaves />
        </div>
      )}

      {/* 6. Back navigation */}

      <Link
        to={ROUTES.INBOX}
        className="sender-review-back"
      >
        <ArrowLeft
          size={18}
          aria-hidden="true"
        />

        Back to Inbox
      </Link>

      {/* 7. Page introduction */}

      <div className="sender-review-heading">
        <h1 id="sender-review-heading">
          Review Request
        </h1>

        <p>
          Review the locked request details
          before confirming or rejecting
          this request.
        </p>
      </div>

      {!presentation ? (
        <Card className="sender-review-card">
          <EmptyState
            title="Review unavailable"
            description="The authoritative request information is currently unavailable."
          />
        </Card>
      ) : (
        <>
          {/* 8. Locked request details */}

          <Card
            padding="md"
            className="sender-review-card sender-locked-card"
          >
            <div className="sender-locked-header">
              <span className="sender-request-id">
                Request {presentation.requestId}
              </span>

              <span className="sender-locked-badge">
                <LockKeyhole
                  size={14}
                  aria-hidden="true"
                />

                Locked request
              </span>
            </div>

            <h2>
              {presentation.requesterName}
              {' to '}
              {presentation.expectedSenderName}
            </h2>

            <p className="sender-request-meta">
              {presentation.channel}
              {' / '}
              {presentation.requestType}
            </p>

            <div className="sender-payment-details">
              <span className="sender-amount">
                {presentation.amount}
              </span>

              <span>
                {presentation.destination}
              </span>
            </div>

            <p className="sender-request-description">
              {presentation.description}
            </p>

            <p className="sender-secondary-text">
              These request details are locked
              and cannot be edited during review.
            </p>
          </Card>

          {/* 9. Responding device and countdown */}

          <div className="sender-review-grid">
            <Card
              padding="md"
              className="sender-review-card sender-device-card"
            >
              <div className="sender-card-heading">
                <Smartphone
                  size={20}
                  aria-hidden="true"
                />

                <h2>Response Device</h2>
              </div>

              <p className="sender-device-name">
                {presentation.deviceName}
              </p>

              <p className="sender-secondary-text">
                {presentation.deviceRequirement}
              </p>
            </Card>

            <Card
              padding="md"
              className="sender-review-card sender-countdown-card"
            >
              <div className="sender-card-heading">
                <Clock3
                  size={18}
                  aria-hidden="true"
                />

                <h2>Time Remaining</h2>
              </div>

              <p className="sender-countdown">
                {state === 'expired'
                  ? '00:00'
                  : presentation.timeRemaining}
              </p>

              <p className="sender-secondary-text">
                Expires: {presentation.expiresAt}
              </p>
            </Card>
          </div>

          {/* 10. Sender-specific guidance */}

          {state === 'ready' &&
            !decisionRecorded && (
              <div className="sender-guidance">
                <ShieldCheck
                  size={22}
                  aria-hidden="true"
                />

                <div>
                  <h2>
                    Confirm only if you made
                    this request and all
                    details are correct.
                  </h2>

                  <p>
                    Confirm signs direct
                    authorisation; success
                    appears only after
                    backend acceptance.
                  </p>
                </div>
              </div>
            )}

          {/* 11. Restricted review guidance */}

          {state === 'ready' &&
            !presentation.canRespond && (
              <p
                className="sender-restriction"
                role="status"
              >
                {presentation.restrictionReason ??
                  'Response eligibility is not established.'}
              </p>
            )}

          {/* 12. Primary response actions */}

          {state === 'ready' &&
            !decisionRecorded && (
              <div className="sender-review-actions">
                <Button
                  variant="danger"
                  className="sender-action-button"
                  disabled={!canRespond}
                  onClick={() =>
                    openDialog('reject')
                  }
                >
                  Reject
                </Button>

                <Button
                  className="sender-action-button"
                  disabled={!canRespond}
                  onClick={() =>
                    openDialog('confirm')
                  }
                >
                  Confirm
                </Button>
              </div>
            )}

          {/* 13. Authoritative lifecycle states */}

          {visibleState && (
            <Card
              className="sender-review-card sender-state-card"
              padding="md"
            >
              <div
                className="sender-state-information"
                role="status"
              >
                <h2>{visibleState.title}</h2>

                <p>
                  {visibleState.description}
                </p>

                {presentation.restrictionReason && (
                  <p>
                    {presentation.restrictionReason}
                  </p>
                )}

                {state === 'accepted' &&
                  acceptedDecision && (
                    <p>
                      Response:{' '}
                      {acceptedDecision ===
                        'CONFIRMED'
                        ? 'Confirmed'
                        : 'Rejected'}
                    </p>
                  )}
              </div>

              {state === 'processing' && (
                <Button
                  variant="secondary"
                  disabled
                  loading
                  loadingText="Processing"
                >
                  Processing
                </Button>
              )}

              {state === 'accepted' && (
                <Button
                  variant="secondary"
                  disabled={
                    !acceptedDecision ||
                    (!preview && !onViewResponse)
                  }
                  onClick={viewResponse}
                >
                  View Response
                </Button>
              )}

              {state === 'uncertain' && (
                <Button
                  variant="secondary"
                  disabled={!onCheckStatus}
                  onClick={onCheckStatus}
                >
                  Check Status
                </Button>
              )}

              {state === 'failed' && (
                <Button
                  variant="secondary"
                  disabled={!onRetry}
                  onClick={onRetry}
                >
                  Recheck eligibility
                </Button>
              )}
            </Card>
          )}

          {/* 14. Local preview decision result */}

          {decisionRecorded && (
            <Card
              className="sender-review-card sender-local-result"
              padding="md"
            >
              <div
                className="sender-state-information"
                role="status"
              >
                <h2>Preview response recorded</h2>

                <p>
                  {localDecision === 'CONFIRMED'
                    ? 'Example confirmation selected.'
                    : 'Example rejection selected.'}
                </p>

                <p>
                  No signed response was
                  submitted or accepted by
                  the backend.
                </p>
              </div>

              <div className="sender-local-actions">
                <Button
                  variant="secondary"
                  onClick={() =>
                    setResponseDetailsOpen(true)
                  }
                >
                  View Response
                </Button>

                <Link
                  className="sender-review-back"
                  to={ROUTES.INBOX}
                >
                  Return to Inbox
                </Link>
              </div>
            </Card>
          )}

          {/* 15. Confirm and Reject popups */}

          {activeDialog !== null &&
            (canRespond || state === 'processing') && (
              <div className="sender-dialog-host">
                <ConfirmationDialog
                  open
                  title={
                    dialogIsReject
                      ? 'Reject this request?'
                      : 'Confirm this request?'
                  }
                  description={
                    dialogIsReject
                      ? 'You are rejecting the locked request. Once accepted, your signed response cannot be changed.'
                      : 'You are directly authorising the locked request. Confirm only if you made the original request and all details are correct. Once accepted, your signed response cannot be changed.'
                  }
                  confirmLabel={
                    dialogIsReject
                      ? 'Reject Request'
                      : 'Confirm Request'
                  }
                  cancelLabel="Cancel"
                  variant={
                    dialogIsReject
                      ? 'danger'
                      : 'primary'
                  }
                  loading={state === 'processing'}
                  onCancel={closeDialog}
                  onConfirm={
                    confirmDecision
                  }
                />
              </div>
            )}

          {/* 16. Read-only response preview */}

          {responseDetailsOpen &&
            preview && (
              <div className="sender-dialog-host">
                <Dialog
                  open
                  title="Response Details"
                  onClose={() =>
                    setResponseDetailsOpen(false)
                  }
                  actions={
                    <Button
                      variant="secondary"
                      onClick={() =>
                        setResponseDetailsOpen(false)
                      }
                    >
                      Close
                    </Button>
                  }
                >
                  <div className="sender-response-details">
                    <p>
                      Request:{' '}
                      {presentation.requestId}
                    </p>

                    <p>
                      Response:{' '}
                      {(localDecision ??
                        acceptedDecision) ===
                        'CONFIRMED'
                        ? 'Confirmed'
                        : (localDecision ??
                            acceptedDecision) ===
                            'REJECTED'
                          ? 'Rejected'
                          : 'Unavailable'}
                    </p>

                    <p>
                      Example information only.
                      No genuine verification
                      evidence was generated
                      by this preview.
                    </p>
                  </div>
                </Dialog>
              </div>
            )}
        </>
      )}

      {/* 17. Independent preview notice */}

      {preview && (
        <p className="sender-preview-note">
          <CircleAlert
            size={16}
            aria-hidden="true"
          />

          Development preview only.
          No real decision will be signed
          or submitted.
        </p>
      )}
    </section>
  )
}