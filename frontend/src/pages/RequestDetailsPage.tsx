import { formatUtcForDisplay } from '../utils/time'
import { useRequestDirectory } from '../hooks/useRequestDirectory'
import { useRequestEvidence } from '../hooks/useRequestEvidence'
import { getDirectResponseLabel } from '../utils/resultPresentation'
import { RequestResultActions } from '../components/requests/RequestResultActions'
import type { VerificationEvidence } from '../types/verificationPresentation'
import { RequestResultGuidance } from '../components/requests/RequestResultGuidance'
import { RequestResultBanner } from '../components/requests/RequestResultBanner'
import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'
import { useAuth } from '../hooks/useAuth'
import { useRequestService } from '../hooks/useRequestService'
import { useAuthenticatedMutation } from '../hooks/useAuthenticatedMutation'
import type { RequestAction } from '../components/requests/RequestActionDialog'
import { RequestActions } from '../components/requests/RequestActions'
import { useServerCountdown } from '../hooks/useServerCountdown'

import { MobileRequestSummary } from '../components/requests/MobileRequestSummary'
import { MobileVerificationSummary } from '../components/requests/MobileVerificationSummary'
import { ArrowLeft, RefreshCw } from 'lucide-react'
import { Link, useParams, useNavigate } from 'react-router'

import { useRequestDetails } from '../hooks/useRequestDetails'
import { LockedRequestDetails } from '../components/requests/LockedRequestDetails'
import { RequestCountdown } from '../components/requests/RequestCountdown'
import { VerificationPanels } from '../components/requests/VerificationPanels'
import { RequestTechnicalDetails } from '../components/requests/RequestTechnicalDetails'
import { DetailList } from '../components/ui/DetailList'

import type { RequestDetailsResponse, WaitingStatusResponse } from '../types/request'
import type { ServerClockSnapshot } from '../utils/time'

import '../styles/requestDetails.css'

// Retain unresolved submissions across component remounts.
type RequestActionGuard = {
  action: RequestAction
  phase: 'pending' | 'unresolved' | 'refused'
  refusedAtMs?: number
}

class SessionRequestActionGuards {
  private readonly entries =
    new Map<string, RequestActionGuard>()

  private readonly listeners =
    new Set<() => void>()

  get(key: string) {
    return this.entries.get(key)
  }

  has(key: string) {
    return this.entries.has(key)
  }

  set(key: string, guard: RequestActionGuard) {
    this.entries.set(key, guard)
    this.notify()
  }

  delete(key: string) {
    const removed = this.entries.delete(key)

    if (removed) {
      this.notify()
    }

    return removed
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener)

    return () => {
      this.listeners.delete(listener)
    }
  }

  private notify() {
    for (const listener of [...this.listeners]) {
      listener()
    }
  }
}

const sessionActionGuards = new WeakMap<
  AbortSignal,
  SessionRequestActionGuards
>()

function getSessionActionGuards(signal: AbortSignal) {
  let guards = sessionActionGuards.get(signal)

  if (!guards) {
    guards = new SessionRequestActionGuards()
    sessionActionGuards.set(signal, guards)
  }

  return guards
}

interface RequestDetailsContentProps {
  details: RequestDetailsResponse
  waitingStatus: WaitingStatusResponse
  clock: ServerClockSnapshot
  queryStartedAtMs?: number
  refresh: () => void
  requesterName?: string
  senderName?: string
  circleName?: string
  previewActions?: boolean
  onConnectedAction?: (action: RequestAction) => void
  connectedActionsEnabled?: boolean
  connectedActionMessage?: string
  connectedActionPending?: boolean
  previewEvidence?: VerificationEvidence
  connectedEvidence?: VerificationEvidence
  evidenceLoading?: boolean
  evidenceUnavailable?: boolean
  receiptAccess?: NonNullable<Parameters<typeof RequestResultActions>[0]['receiptAccess']>
}

export function RequestDetailsContent({
  details,
  waitingStatus,
  clock,
  refresh,
  requesterName,
  senderName,
  circleName,
  previewActions = false,
  onConnectedAction,
  connectedActionsEnabled = false,
  connectedActionMessage,
  connectedActionPending = false,
  previewEvidence,
  connectedEvidence,
  evidenceLoading = false,
  evidenceUnavailable = false,
  receiptAccess,
}: RequestDetailsContentProps) {
  const request = details.request

  const detailsCancellation = details.cancellation
  const statusCancellation = waitingStatus.cancellation

  const cancelled =
    request.status === 'cancelled' &&
    details.challenge.state === 'cancelled' &&
    waitingStatus.requestStatus === 'cancelled' &&
    waitingStatus.challengeState === 'cancelled' &&
    waitingStatus.isFinal === true &&
    waitingStatus.outcome === null &&
    waitingStatus.reasonCode === 'REQUEST_CANCELLED'

  const cancellation =
    cancelled &&
    detailsCancellation &&
    statusCancellation &&
    waitingStatus.requestId === request.requestId &&
    waitingStatus.policyVersion === request.policyVersion &&
    details.challenge.expiresAt === waitingStatus.expiresAt &&
    detailsCancellation.requestId === request.requestId &&
    statusCancellation.requestId === request.requestId &&
    detailsCancellation.cancelledBy === request.requesterId &&
    statusCancellation.cancelledBy === request.requesterId &&
    detailsCancellation.cancelledAt ===
      statusCancellation.cancelledAt &&
    detailsCancellation.cancellationPolicyDecisionId ===
      statusCancellation.cancellationPolicyDecisionId
      ? detailsCancellation
      : undefined

  const evidence =
    import.meta.env.DEV && previewActions
      ? previewEvidence
      : connectedEvidence?.simulated === false
        ? {
            ...connectedEvidence,
            directResponse:
              getDirectResponseLabel(waitingStatus),
          }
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
          disabled={connectedActionPending}
        >
          <RefreshCw size={16} />
          <span>Refresh</span>
        </button>
      </header>

      {evidenceLoading && (
        <p className="dp-verification-note" role="status">
          Retrieving verification evidence...
        </p>
      )}

      {evidenceUnavailable && (
        <p className="dp-verification-note" role="status">
          Verification evidence is currently unavailable.
          Refresh to try again.
        </p>
      )}

      {pending ? (
        <RequestCountdown
          issuedAt={details.challenge.issuedAt}
          expiresAt={waitingStatus.expiresAt}
          clock={clock}
        />
      ) : (
        <RequestResultBanner status={waitingStatus} />
      )}

      {cancelled && (
        <section
          className="dp-request-detail-panel"
          aria-label="Cancellation details"
        >
          <div className="dp-request-panel-heading">
            <h2>Cancellation Details</h2>
          </div>

          {cancellation ? (
            <DetailList items={[
              {
                key: 'cancelledAt',
                label: 'Cancelled at (UTC)',
                value: formatUtcForDisplay(cancellation.cancelledAt, 'en-GB', 'UTC'),
              },
              {
                key: 'cancelledBy',
                label: 'Cancelled by',
                value:
                  requesterName?.trim() ||
                  cancellation.cancelledBy,
              },
            ]} />
          ) : (
            <p className="dp-verification-note">
              Historical cancellation details are unavailable.
            </p>
          )}
        </section>
      )}

      <div className="dp-details-mobile">
        <MobileRequestSummary
          request={request}
          {...(requesterName !== undefined ? { requesterName } : {})}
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
          {...(requesterName !== undefined ? { requesterName } : {})}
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
            (
              (import.meta.env.DEV && previewActions) ||
              (
                connectedActionsEnabled &&
                waitingStatus.canRequestEarlyCorroboration === true
              )
            ) &&
            !waitingStatus.corroborationAvailable &&
            waitingStatus.earlyCorroborationRequestedAt === null
          }
          canCancel={
            (import.meta.env.DEV && previewActions) ||
            (
              connectedActionsEnabled &&
              waitingStatus.canCancel === true
            )
          }
          onAction={(action) => {
            if (onConnectedAction) {
              onConnectedAction(action)
              return
            }

            if (!(import.meta.env.DEV && previewActions)) {
              return
            }

            setPreviewMessage(
              action === 'cancel'
                ? 'Preview only: cancellation confirmed. No request was cancelled.'
                : 'Preview only: corroboration requested. No request was sent.'
            )
          }}
        />
      )}

      {connectedActionMessage && (
        <p className="dp-action-preview-message" role="status">
          {connectedActionMessage}
        </p>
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
        {...(receiptAccess ? { receiptAccess } : {})}
        onPreviewReceipt={() => {
          setPreviewMessage(
            'Preview only: receipt navigation will be connected during receipt integration.'
          )
        }}
      />

      <p className="dp-verification-note">
        Verification does not guarantee the safety of an external transaction.
      </p>
    </div>
  )
}


function ConnectedRequestDetailsContent(
  props: RequestDetailsContentProps,
) {
  const { details, waitingStatus, refresh } = props
  const navigate = useNavigate()
  const { identity, sessionSignal } = useAuth()
  const service = useRequestService()

  const requestId = details.request.requestId

  const guardKey = JSON.stringify([
    identity?.userId,
    identity?.deviceId,
    identity?.simulated === false ? identity.circleId : null,
    requestId,
  ])

  const guards = getSessionActionGuards(sessionSignal)

  const getGuardSnapshot = useCallback(
    () => guards.get(guardKey),
    [guards, guardKey],
  )

  const activeGuard = useSyncExternalStore(
    guards.subscribe,
    getGuardSnapshot,
    getGuardSnapshot,
  )

  const countdown = useServerCountdown(
    waitingStatus.expiresAt,
    props.clock,
  )

  const mutation = useAuthenticatedMutation(
    async (action: RequestAction, signal: AbortSignal) => {
      if (action === 'cancel') {
        const result = await service.cancelRequest(requestId, signal)

        if (result.cancelledBy !== details.request.requesterId) {
          throw new Error('Cancellation identity mismatch.')
        }

        return { action, result } as const
      }

      const result = await service.requestEarlyCorroboration(
        requestId,
        signal,
      )

      return { action, result } as const
    },
  )

  const eligible =
    identity?.simulated === false &&
    Boolean(identity.deviceId) &&
    identity.userId === details.request.requesterId &&
    identity.circleId === details.request.circleId &&
    !sessionSignal.aborted &&
    waitingStatus.requestId === requestId &&
    details.request.status === 'delivered' &&
    waitingStatus.requestStatus === 'delivered' &&
    details.challenge.state === 'issued' &&
    waitingStatus.challengeState === 'issued' &&
    !waitingStatus.isFinal &&
    countdown.remainingSeconds !== null &&
    countdown.remainingSeconds > 0

  // A fresh pending status alone cannot prove that an
  // earlier uncertain submission will not still commit.
  const reconciliationScopeMatches =
    waitingStatus.requestId === requestId &&
    details.request.policyVersion === waitingStatus.policyVersion &&
    details.request.status === waitingStatus.requestStatus &&
    details.challenge.state === waitingStatus.challengeState &&
    identity?.simulated === false &&
    Boolean(identity.deviceId) &&
    identity.userId === details.request.requesterId &&
    identity.circleId === details.request.circleId &&
    !sessionSignal.aborted

  const cancellationReconciled =
    waitingStatus.requestStatus === 'cancelled' &&
    waitingStatus.challengeState === 'cancelled' &&
    waitingStatus.isFinal &&
    waitingStatus.outcome === null &&
    waitingStatus.reasonCode === 'REQUEST_CANCELLED' &&
    waitingStatus.canCancel !== true &&
    waitingStatus.canRequestEarlyCorroboration !== true

  const earlyCorroborationReconciled =
    waitingStatus.requestStatus === 'delivered' &&
    waitingStatus.challengeState === 'issued' &&
    !waitingStatus.isFinal &&
    waitingStatus.outcome === 'UNVERIFIED' &&
    waitingStatus.reasonCode === 'AWAITING_RESPONSES' &&
    waitingStatus.corroborationAvailable === true &&
    waitingStatus.canRequestEarlyCorroboration !== true &&
    waitingStatus.earlyCorroborationRequestedAt !== null &&
    Number.isFinite(
      Date.parse(waitingStatus.earlyCorroborationRequestedAt),
    ) &&
    Date.parse(waitingStatus.earlyCorroborationRequestedAt) >=
      Date.parse(details.challenge.issuedAt) &&
    Date.parse(waitingStatus.earlyCorroborationRequestedAt) <
      Date.parse(waitingStatus.expiresAt) &&
    Date.parse(waitingStatus.earlyCorroborationRequestedAt) <=
      Date.parse(waitingStatus.serverTime)

  const otherTerminalState =
    waitingStatus.isFinal &&
    waitingStatus.requestStatus !== 'cancelled' &&
    waitingStatus.challengeState !== 'cancelled' &&
    waitingStatus.challengeState !== 'issued' &&
    waitingStatus.outcome !== null &&
    waitingStatus.reasonCode !== 'REQUEST_CANCELLED' &&
    waitingStatus.canCancel !== true &&
    waitingStatus.canRequestEarlyCorroboration !== true

  // A definitive refusal establishes that the previous
  // action was rejected. A later successful status query
  // is still required before another action is permitted.
  const definitiveRefusalReconciled =
    activeGuard?.phase === 'refused' &&
    activeGuard.refusedAtMs !== undefined &&
    Number.isFinite(activeGuard.refusedAtMs) &&
    props.queryStartedAtMs !== undefined &&
    Number.isFinite(props.queryStartedAtMs) &&
    props.queryStartedAtMs > activeGuard.refusedAtMs &&
    props.queryStartedAtMs <= props.clock.observedAtMs &&
    reconciliationScopeMatches &&
    (
      (
        waitingStatus.requestStatus === 'delivered' &&
        waitingStatus.challengeState === 'issued' &&
        !waitingStatus.isFinal &&
        waitingStatus.outcome === 'UNVERIFIED' &&
        waitingStatus.reasonCode === 'AWAITING_RESPONSES'
      ) ||
      cancellationReconciled ||
      otherTerminalState
    )

  const actionReconciled =
    activeGuard !== undefined &&
    activeGuard.phase !== 'pending' &&
    reconciliationScopeMatches &&
    (
      definitiveRefusalReconciled ||
      cancellationReconciled ||
      (
        activeGuard.action === 'corroborate' &&
        earlyCorroborationReconciled
      ) ||
      otherTerminalState
    )

  const acknowledgeReconciliation =
    mutation.acknowledgeReconciliation

  useEffect(() => {
    if (
      actionReconciled &&
      guards.get(guardKey) === activeGuard &&
      acknowledgeReconciliation()
    ) {
      guards.delete(guardKey)
    }
  }, [
    actionReconciled,
    activeGuard,
    guards,
    guardKey,
    acknowledgeReconciliation,
  ])

  const actionsEnabled =
    eligible &&
    activeGuard === undefined &&
    mutation.state.status === 'idle'

  function executeAction(action: RequestAction) {
    if (
      !actionsEnabled ||
      sessionSignal.aborted ||
      guards.has(guardKey)
    ) return

    // Never infer permission from lifecycle state alone.
    // The backend must explicitly permit the selected action.
    if (
      action === 'cancel' &&
      waitingStatus.canCancel !== true
    ) {
      return
    }

    if (
      action === 'corroborate' &&
      (
        waitingStatus.canRequestEarlyCorroboration !== true ||
        waitingStatus.corroborationAvailable ||
        waitingStatus.earlyCorroborationRequestedAt !== null
      )
    ) {
      return
    }

    const submission: RequestActionGuard = {
      action,
      phase: 'pending',
    }

    guards.set(guardKey, submission)

    void mutation.execute(action).then((result) => {
      if (
        sessionSignal.aborted ||
        guards.get(guardKey) !== submission
      ) return

      if (
        result.status === 'error' &&
        !result.outcomeUncertain
      ) {
        // Retain protection until a new authoritative
        // status snapshot has been retrieved.
        guards.set(guardKey, {
          action,
          phase: 'refused',
          refusedAtMs: performance.now(),
        })
      } else {
        // Success, interruption, or uncertainty must be
        // reconciled against authoritative request state.
        guards.set(guardKey, {
          action,
          phase: 'unresolved',
        })
      }


      if (
        result.status === 'success' ||
        result.status === 'error'
      ) {
        refresh()
      }
    }).catch(() => {
      if (
        !sessionSignal.aborted &&
        guards.get(guardKey) === submission
      ) {
        guards.set(guardKey, {
          action,
          phase: 'unresolved',
        })
      }
    })
  }

  const actionMessage =
    mutation.state.status === 'pending'
      ? 'Submitting request action...'
      : mutation.state.status === 'success'
        ? 'Action accepted by the backend. Retrieving the updated request status...'
        : mutation.state.status === 'error'
          ? mutation.state.outcomeUncertain
            ? 'Action acceptance could not be confirmed. Checking the authoritative request status...'
            : 'The backend refused this action. Retrieving the updated request status...'
          : activeGuard !== undefined && !actionReconciled
            ? 'A previous submission is awaiting reconciliation. Refresh to check its status. Further actions are temporarily unavailable.'
            : undefined

  const revision = JSON.stringify([
    requestId,
    details.request.requestHash,
    waitingStatus.requestStatus,
    waitingStatus.challengeState,
    waitingStatus.isFinal,
    waitingStatus.outcome,
    waitingStatus.reasonCode,
    waitingStatus.policyVersion,
    waitingStatus.corroborationCount,
    waitingStatus.supportingCount,
    waitingStatus.concernCount,
  ])

  const query = useRequestEvidence(
    requestId,
    waitingStatus.requestId === requestId,
    revision,
  )

  return (
    <RequestDetailsContent
      {...props}
      {...(
        identity?.simulated === false &&
        identity.userId === details.request.requesterId &&
        identity.circleId === details.request.circleId &&
        !sessionSignal.aborted &&
        waitingStatus.requestId === requestId &&
        waitingStatus.isFinal === true &&
        query.state.status === 'success' &&
        query.evidence?.simulated === false &&
        query.evidence.receiptAvailability === 'Available'
          ? {
              receiptAccess: {
                requestId,
                availability: 'available',
                onViewReceipt: () => {
                  if (!sessionSignal.aborted) {
                    navigate('/receipts?requestId=' + encodeURIComponent(requestId))
                  }
                },
              },
            }
          : {}
      )}
      onConnectedAction={executeAction}
      connectedActionsEnabled={actionsEnabled}
      connectedActionPending={mutation.state.status === 'pending' || activeGuard?.phase === 'pending'}
      {...(
        actionMessage !== undefined
          ? { connectedActionMessage: actionMessage }
          : {}
      )}
      {...(
        query.evidence !== undefined
          ? { connectedEvidence: query.evidence }
          : {}
      )}
      evidenceLoading={
        query.state.status === 'loading'
      }
      evidenceUnavailable={
        query.state.status === 'error'
      }
      refresh={() => {
        refresh()
        query.refresh()
      }}
    />
  )
}

export function RequestDetailsPage() {
  const { requestId } = useParams()
  const { sessionVersion } = useAuth()
  const { state, refresh } = useRequestDetails(requestId)
  const directory = useRequestDirectory()

  if (state.status === 'success') {
  return (
      <ConnectedRequestDetailsContent
        key={`${sessionVersion}:${state.data.details.request.requestId}`}
        {...state.data}
        requesterName={directory.resolveMemberName(
          state.data.details.request.circleId,
          state.data.details.request.requesterId,
        )}
        senderName={directory.resolveMemberName(
          state.data.details.request.circleId,
          state.data.details.request.expectedSenderId,
        )}
        circleName={directory.resolveCircleName(
          state.data.details.request.circleId,
        )}
        refresh={() => {
          directory.refresh()
          refresh()
        }}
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
