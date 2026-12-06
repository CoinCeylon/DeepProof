import { RequestResultActions } from '../components/requests/RequestResultActions'
import type { VerificationEvidence } from '../types/verificationPresentation'
import { RequestResultGuidance } from '../components/requests/RequestResultGuidance'
import { RequestResultBanner } from '../components/requests/RequestResultBanner'
import { useState } from 'react'
import { RequestActions } from '../components/requests/RequestActions'
import { useServerCountdown } from '../hooks/useServerCountdown'

import { MobileRequestSummary } from '../components/requests/MobileRequestSummary'
import { MobileVerificationSummary } from '../components/requests/MobileVerificationSummary'
import { ArrowLeft, RefreshCw } from 'lucide-react'
import { Link, useParams } from 'react-router'

import { useRequestDetails } from '../hooks/useRequestDetails'
import { LockedRequestDetails } from '../components/requests/LockedRequestDetails'
import { RequestCountdown } from '../components/requests/RequestCountdown'
import { VerificationPanels } from '../components/requests/VerificationPanels'
import { RequestTechnicalDetails } from '../components/requests/RequestTechnicalDetails'

import type { RequestDetailsResponse, WaitingStatusResponse } from '../types/request'
import type { ServerClockSnapshot } from '../utils/time'

import '../styles/requestDetails.css'

interface RequestDetailsContentProps {
  details: RequestDetailsResponse
  waitingStatus: WaitingStatusResponse
  clock: ServerClockSnapshot
  refresh: () => void
  senderName?: string
  circleName?: string
  previewActions?: boolean
  previewEvidence?: VerificationEvidence
  onPreviewReceipt?: () => void
}

export function RequestDetailsContent({
  details,
  waitingStatus,
  clock,
  refresh,
  senderName,
  circleName,
  previewActions = false,
  previewEvidence,
  onPreviewReceipt,
}: RequestDetailsContentProps) {
  const request = details.request

  const evidence =
    import.meta.env.DEV && previewActions
      ? previewEvidence
      : undefined

  const evidenceProps =
    evidence !== undefined ? { evidence } : {}

  const [previewMessage, setPreviewMessage] =
    useState<string | null>(null)

  const countdown = useServerCountdown(
    waitingStatus.expiresAt,
    clock,
  )

  const pending =
    !waitingStatus.isFinal &&
    waitingStatus.challengeState === 'issued' &&
    (
      waitingStatus.requestStatus === 'created' ||
      waitingStatus.requestStatus === 'delivered'
    )

return (
    <div className="dp-request-details-page">
      <Link to="/requests" className="dp-details-back">
        <ArrowLeft size={16} />
        Back to My Requests
      </Link>

      <header className="dp-details-header">
        <div>
          <h1>Request Details</h1>
          <p>Applicable policy: Version {waitingStatus.policyVersion}</p>
        </div>

        <button
          type="button"
          className="dp-details-refresh" aria-label="Refresh request status"
          onClick={refresh}
        >
          <RefreshCw size={16} />
          <span>Refresh</span>
        </button>
      </header>

      {pending ? (
        <RequestCountdown
          issuedAt={details.challenge.issuedAt}
          expiresAt={waitingStatus.expiresAt}
          clock={clock}
        />
      ) : (
        <RequestResultBanner status={waitingStatus} />
      )}

      <div className="dp-details-mobile">
        <MobileRequestSummary
          request={request}
          {...(senderName !== undefined ? { senderName } : {})}
          {...(circleName !== undefined ? { circleName } : {})}
        />

        <MobileVerificationSummary {...evidenceProps}
          details={details}
          status={waitingStatus}
        />
      </div>
      <div className="dp-details-grid">
        <LockedRequestDetails
          request={request}
          {...(senderName !== undefined ? { senderName } : {})}
          {...(circleName !== undefined ? { circleName } : {})}
        />

        <div className="dp-details-side">
          <VerificationPanels status={waitingStatus} {...evidenceProps} />

          <RequestTechnicalDetails
            {...evidenceProps}
            details={details}
            status={waitingStatus}
            section="checks"
          />
        </div>
      </div>

      <div className="dp-desktop-technical">
        <RequestTechnicalDetails
          {...evidenceProps}
          details={details}
          status={waitingStatus}
          section="technical"
        />
      </div>

      {pending && !countdown.reachedZero && (
        <RequestActions
          requestId={request.requestId}
          expiresAt={waitingStatus.expiresAt}
          canRequestCorroboration={
            import.meta.env.DEV &&
            previewActions &&
            !waitingStatus.corroborationAvailable
          }
          canCancel={
            import.meta.env.DEV && previewActions
          }
          onAction={(action) => {
            setPreviewMessage(
              action === 'cancel'
                ? 'Preview only: cancellation confirmed. No request was cancelled.'
                : 'Preview only: corroboration requested. No request was sent.'
            )
          }}
        />
      )}

      {previewMessage && (
        <p className="dp-action-preview-message" role="status">
          {previewMessage}
        </p>
      )}

      <RequestResultGuidance status={waitingStatus} />

      <RequestResultActions
        status={waitingStatus}
        {...evidenceProps}
        onPreviewReceipt={() => {
          if (
            import.meta.env.DEV &&
            previewActions &&
            onPreviewReceipt
          ) {
            onPreviewReceipt()
            return
          }

          setPreviewMessage(
            'No connected demonstration receipt is available.'
          )
        }}
      />

      <p className="dp-verification-note">
        Verification does not guarantee the safety of an external transaction.
      </p>
    </div>
  )
}

export function RequestDetailsPage() {
  const { requestId } = useParams()
  const { state, refresh } = useRequestDetails(requestId)

  if (state.status === 'success') {
  return (
      <RequestDetailsContent
        {...state.data}
        refresh={refresh}
      />
    )
  }

return (
    <div className="dp-request-details-page">
      <Link to="/requests" className="dp-details-back">
        <ArrowLeft size={16} />
        Back to My Requests
      </Link>

      <h1>Request Details</h1>

      {state.status === 'error' ? (
        <section className="dp-request-detail-panel" role="alert">
          <p>Unable to retrieve request details.</p>
          <button type="button" onClick={refresh}>
            Try Again
          </button>
        </section>
      ) : (
        <p role="status">Loading request details...</p>
      )}
    </div>
  )
}
