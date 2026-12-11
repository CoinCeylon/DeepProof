import { useEffect as useReceiptNavigationEffect } from 'react'
import {
  resolveRegistrationProvenance,
} from '../components/receipts/receiptRegistrationProvenance'

import {
  presentIndependentCardanoVerification,
} from '../components/receipts/receiptCardanoPresentation'

import {
  presentReceiptMidnightEvidence,
} from '../components/receipts/receiptMidnightPresentation'

import {
  evidenceCheckState,
  hasEstablishedEmptyEvidence,
} from '../components/receipts/receiptEvidenceApplicability'

import {
  summariseApplicableReceiptChecks,
} from '../components/receipts/applicableReceiptChecks'

import {
  useCallback,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react'

import { useLocation, useNavigate } from 'react-router'

import {
  MyReceipts,
  ReceiptPageHeading,
  ReceiptTabs,
  VerifyReceipt,
} from '../components/receipts/ReceiptScreens'

import type {
  ReceiptListItem,
  VerifyReceiptProps,
} from '../components/receipts/ReceiptScreens'

import type {
  ReceiptOriginalOutcome,
  ReceiptResultPresentation,
} from '../components/receipts/ReceiptVerificationResult'

import type {
  ReceiptCheckState,
} from '../components/receipts/receiptVerification'

import {
  validateReceiptJson,
} from '../components/receipts/receiptInput'

import { useAuth } from '../hooks/useAuth'
import { useAuthenticatedQuery } from '../hooks/useAuthenticatedQuery'

import {
  createReceiptQueryService,
} from '../services/receiptQuery'

import type {
  ReceiptHistoryItem,
} from '../services/receiptQuery'

import {
  createReceiptVerificationApi,
  decodePortableReceiptEnvelope,
} from '../services/receiptVerificationApi'

import type {
  PortableReceiptEnvelope,
  ReceiptVerificationReport,
} from '../services/receiptVerificationApi'

import { ROUTES } from '../routes/paths'

import '../styles/consolidatedReceipts.css'

const PAGE_SIZE = 20

function originalOutcome(
  outcome: unknown,
): ReceiptOriginalOutcome {
  switch (outcome) {
    case 'DIRECTLY_AUTHORISED':
      return 'directly-authorised'
    case 'REJECTED':
      return 'rejected'
    case 'CORROBORATED_NOT_AUTHORISED':
      return 'not-directly-authorised'
    case 'UNVERIFIED':
      return 'unverified'
    default:
      return 'unavailable'
  }
}

function checkState(
  value: boolean | null,
): ReceiptCheckState {
  return value === true
    ? 'passed'
    : value === false
      ? 'failed'
      : 'unavailable'
}

function presentation(
  envelope: PortableReceiptEnvelope,
  report: ReceiptVerificationReport,
  authenticatedStored: PortableReceiptEnvelope | null = null,
): ReceiptResultPresentation {
  const receipt = envelope.receipt
  const cardano = report.cardanoVerification

  const establishedEmptyEvidence =
    hasEstablishedEmptyEvidence(
      {
        outcome: receipt.outcome,
        evidence: receipt.evidence,
      },
      report,
    )

  return {
    requestId: String(receipt.requestId),

    // Use only the authoritative backend aggregate.
    // Current trust and the original outcome remain independent.
    validity:
      report.overallReceiptValid === true
        ? 'valid'
        : report.overallReceiptValid === false
          ? 'invalid'
          : 'unavailable',
    applicableChecksSummary:
      summariseApplicableReceiptChecks(
        {
          outcome: receipt.outcome,
          evidence: receipt.evidence,
        },
        report,
      ),

    originalOutcome: originalOutcome(receipt.outcome),

    currentTrust:
      report.trustedNow === true
        ? 'trusted'
        : report.trustedNow === false
          ? 'not-trusted'
          : report.trustedNow === null &&
              establishedEmptyEvidence
            ? 'not-applicable'
            : 'unavailable',

    checks: {
      signatureValid:
        evidenceCheckState(report.signatureValid, establishedEmptyEvidence),
      requestBindingValid:
        checkState(report.requestBindingValid),
      validWhenSigned:
        evidenceCheckState(report.validWhenSigned, establishedEmptyEvidence),
      trustedNow:
        evidenceCheckState(report.trustedNow, establishedEmptyEvidence),
      cardanoCommitmentValid:
        checkState(report.cardanoCommitmentValid),
      historicalAcceptanceValid:
        evidenceCheckState(report.historicalAcceptanceValid, establishedEmptyEvidence),
      outcomeConsistencyValid:
        checkState(report.outcomeConsistencyValid),
    },

    metadata: {
      ...presentReceiptMidnightEvidence(
        {
          outcome: receipt.outcome,
          evidence: receipt.evidence,
        },
        report,
      ),
      receiptId: String(receipt.receiptId),
      receiptVersion: String(receipt.version),
      policyVersion: Number(receipt.policyVersion),
      network: cardano.network,
      metadataLabel: String(cardano.metadataLabel),
      saltIncluded: true,
      ...presentIndependentCardanoVerification(report),
      ...resolveRegistrationProvenance(
        envelope,
        authenticatedStored,
      ),

      ...(cardano.computedCommitment === null
        ? {}
        : { commitment: cardano.computedCommitment }),

      ...(cardano.txHash === null
        ? {}
        : { transactionHash: cardano.txHash }),
    },
  }
}

function ConnectedReceipts() {
  const location = useLocation()
  const navigate = useNavigate()

  const {
    identity,
    isAuthenticated,
    apiClient,
    sessionSignal,
  } = useAuth()

  const active =
    location.pathname.replace(/\/+$/, '') ===
      ROUTES.VERIFY_RECEIPT
      ? 'verify'
      : 'list'

  const enabled =
    isAuthenticated &&
    identity?.simulated === false &&
    !sessionSignal.aborted

  const queryService = useMemo(
    () => createReceiptQueryService(apiClient),
    [apiClient],
  )

  const verificationApi = useMemo(
    () => createReceiptVerificationApi(apiClient),
    [apiClient],
  )

  const [offset, setOffset] = useState(0)
  const [initialJson, setInitialJson] = useState('')
  const [message, setMessage] = useState('')
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState(false)

  const [details, setDetails] = useState<{
    item: ReceiptHistoryItem
    envelope: PortableReceiptEnvelope | null
  } | null>(null)

  const operation = useRef<AbortController | null>(null)
  const [directRetry, setDirectRetry] = useState(0)
  const requestedReceipt = new URLSearchParams(location.search).get('requestId')

  useLayoutEffect(() => {
    return () => {
      operation.current?.abort()
      operation.current = null
    }
  }, [sessionSignal])

  const loadHistory = useCallback(
    (signal: AbortSignal) =>
      queryService.getHistory(
        PAGE_SIZE,
        offset,
        signal,
      ),
    [queryService, offset],
  )

  const { state, refresh } = useAuthenticatedQuery(
    loadHistory,
    enabled && active === 'list' && !requestedReceipt,
  )

  const history =
    state.status === 'success'
      ? state.data.receipts
      : []

  const receipts: ReceiptListItem[] = history.map(item => ({
    // An empty presentation identifier is used only when
    // the authoritative receipt ID is absent.
    // The request ID remains the actual row identity.
    receiptId: item.receiptId ?? '',
    requestId: item.requestId,
    receiptAvailable: item.receiptAvailable,
    dateLabel: formatReceiptTimestamp(item.finalisedAt),
    originalOutcome: originalOutcome(item.outcome),
    registration: item.cardanoStatus,
  }))

  useReceiptNavigationEffect(() => {
    if (!enabled || active !== 'list' || !requestedReceipt) {
      return
    }

    operation.current?.abort()

    const controller = new AbortController()
    operation.current = controller

    const signal = AbortSignal.any([
      controller.signal,
      sessionSignal,
    ])

    setDetails(null)
    setActionError('')
    setMessage('')
    setBusy(true)

    void verificationApi
      .getStoredReceiptByRequest(requestedReceipt, signal)
      .then(result => {
        if (!signal.aborted && operation.current === controller) {
          setDetails(result)
        }
      })
      .catch(() => {
        if (!signal.aborted && operation.current === controller) {
          setActionError('Unable to retrieve this receipt.')
        }
      })
      .finally(() => {
        if (operation.current === controller) {
          operation.current = null
          setBusy(false)
        }
      })

    return () => {
      controller.abort()

      if (operation.current === controller) {
        operation.current = null
      }
    }
  }, [
    enabled,
    active,
    requestedReceipt,
    sessionSignal,
    verificationApi,
    directRetry,
  ])

  function cancelAction() {
    operation.current?.abort()
    operation.current = null
    setBusy(false)
    setDetails(null)
    setMessage('')
    setActionError('')
  }

  function changeTab(next: 'list' | 'verify') {
    cancelAction()
    setInitialJson('')

    navigate(
      next === 'list'
        ? ROUTES.RECEIPTS
        : ROUTES.VERIFY_RECEIPT,
    )
  }

  async function receiptAction(
    row: ReceiptListItem,
    action: 'view' | 'download' | 'verify',
  ) {
    if (!enabled || operation.current !== null) {
      return
    }

    const item = history.find(
      entry => entry.requestId === row.requestId,
    )

    if (!item) {
      return
    }

    setMessage('')
    setActionError('')
    setDetails(null)

    if (!item.receiptAvailable) {
      if (action === 'view') {
        setDetails({ item, envelope: null })
      }

      return
    }

    const controller = new AbortController()
    operation.current = controller

    const signal = AbortSignal.any([
      controller.signal,
      sessionSignal,
    ])

    setBusy(true)

    try {
      const envelope =
        await verificationApi.getStoredReceipt(
          item,
          signal,
        )

      signal.throwIfAborted()

      if (action === 'view') {
        setDetails({ item, envelope })
      } else if (action === 'verify') {
        setInitialJson(
          JSON.stringify(envelope, null, 2),
        )

        navigate(ROUTES.VERIFY_RECEIPT)
      } else {
        const blob = new Blob(
          [JSON.stringify(envelope, null, 2)],
          { type: 'application/json' },
        )

        const url = URL.createObjectURL(blob)

        try {
          signal.throwIfAborted()

          const link = document.createElement('a')
          link.href = url
          link.download = `${item.receiptId}.json`

          document.body.appendChild(link)

          try {
            link.click()
          } finally {
            link.remove()
          }

          setMessage('Receipt downloaded successfully.')
        } finally {
          URL.revokeObjectURL(url)
        }
      }
    } catch {
      if (!signal.aborted) {
        setActionError(
          action === 'download'
            ? 'Unable to download this receipt.'
            : 'Unable to retrieve this receipt.',
        )
      }
    } finally {
      if (operation.current === controller) {
        operation.current = null
        setBusy(false)
      }
    }
  }

  const verifyReceipt: VerifyReceiptProps['verifyReceipt'] =
    async (input, operationSignal) => {
      if (!enabled) {
        throw new Error(
          'An authenticated account is required.',
        )
      }

      const signal = AbortSignal.any([
        operationSignal,
        sessionSignal,
      ])

      signal.throwIfAborted()

      validateReceiptJson(input.originalJson)

      const envelope = decodePortableReceiptEnvelope(
        JSON.parse(input.originalJson),
      )

      const metadata = input.supplementalMetadata

      const supplied = {
        salt: envelope.salt,
        network: String(envelope.cardano.network),
        metadataLabel: String(
          envelope.cardano.metadataLabel,
        ),
        transactionHash:
          envelope.cardano.txHash === null
            ? ''
            : String(envelope.cardano.txHash),
      }

      for (const key of [
        'salt',
        'network',
        'metadataLabel',
        'transactionHash',
      ] as const) {
        if (
          metadata[key] !== undefined &&
          metadata[key] !== supplied[key]
        ) {
          throw new Error(
            'Supplemental information conflicts with the portable receipt.',
          )
        }
      }

      const report =
        await verificationApi.verifyReceipt(
          envelope,
          signal,
        )

      signal.throwIfAborted()

      // Registration-service state is separate from
      // independent cryptographic verification.
      //
      // Only an authoritative history item may be used
      // with the existing authenticated retrieval API.
      // Never construct a history item from uploaded JSON.

      let authenticatedStored: PortableReceiptEnvelope | null =
        null

      try {
        // Fetch fresh authenticated history within this
        // verification operation. Do not depend on the
        // My Receipts route having been opened previously.
        //
        // Bound supplementary lookups to avoid an
        // unbounded sequence of network requests.

        const lookupPageSize = PAGE_SIZE
        const maxLookupPages = 5

        for (
          let page = 0;
          page < maxLookupPages;
          page++
        ) {
          signal.throwIfAborted()

          const currentHistory =
            await queryService.getHistory(
              lookupPageSize,
              page * lookupPageSize,
              signal,
            )

          signal.throwIfAborted()

          const matchingHistoryItem =
            currentHistory.receipts.find(
              item =>
                item.receiptAvailable &&
                item.requestId ===
                  envelope.receipt.requestId &&
                item.receiptId ===
                  envelope.receipt.receiptId,
            )

          if (matchingHistoryItem !== undefined) {
            authenticatedStored =
              await verificationApi.getStoredReceipt(
                matchingHistoryItem,
                signal,
              )

            signal.throwIfAborted()
            break
          }

          if (
            currentHistory.receipts.length <
            lookupPageSize
          ) {
            break
          }
        }
      } catch {
        // An aborted operation must not publish a result
        // into another account or verification session.
        signal.throwIfAborted()

        // Supplementary registration retrieval failure
        // does not invalidate independent verification.
        authenticatedStored = null
      }

      signal.throwIfAborted()

      return presentation(
        envelope,
        report,
        authenticatedStored,
      )
    }

  if (!enabled) {
    return (
      <section className="consolidated-receipts-page">
        <ReceiptPageHeading />
        <ReceiptTabs
        active={active}
        onChange={changeTab}
      />
        <p role="alert">
          Receipt access requires an authenticated account.
        </p>
      </section>
    )
  }

  return (
    <section className="consolidated-receipts-page">
      <ReceiptPageHeading />

      <ReceiptTabs
        active={active}
        onChange={changeTab}
      />

      {active === 'list' ? (
        <>
          {requestedReceipt ? (
            <div className="dp-receipt-history-controls">
              <button
                type="button"
                onClick={() => {
                  cancelAction()
                  navigate(-1)
                }}
              >
                Back
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => setDirectRetry(value => value + 1)}
              >
                Refresh Status
              </button>
            </div>
          ) : (
          <div className="dp-receipt-history-controls" role="group" aria-label="Receipt history controls">
            <button
              type="button"
              disabled={busy || state.status === 'loading'}
              onClick={() => {
                cancelAction()
                refresh()
              }}
            >
              Refresh Status
            </button>


          </div>

          )}

          {busy && (
            <p role="status">Retrieving receipt...</p>
          )}

          {message && <p role="status">{message}</p>}

          {actionError && (
            <p role="alert">{actionError}</p>
          )}

          {!requestedReceipt && (
          <MyReceipts
            embedded
            receipts={receipts}
            loading={state.status === 'loading'}
            {...(
              state.status === 'error'
                ? { error: 'Unable to retrieve receipt history.' }
                : {}
            )}
            simulated={false}
            onView={row => {
              void receiptAction(row, 'view')
            }}
            onDownload={row =>
              receiptAction(row, 'download')
            }
            onVerify={row => {
              void receiptAction(row, 'verify')
            }}
          />


          )}

          {!requestedReceipt && (offset > 0 ||
            (state.status === 'success' &&
              history.length === PAGE_SIZE &&
              offset < 1000000)) && (
            <nav
              className="dp-receipt-history-controls dp-receipt-pagination"
              aria-label="Receipt history pagination"
            >
            <button
              type="button"
              disabled={
                busy ||
                offset === 0 ||
                state.status === 'loading'
              }
              onClick={() => {
                cancelAction()
                setOffset(value =>
                  Math.max(0, value - PAGE_SIZE),
                )
              }}
            >
              Previous
            </button>

            <span className="dp-receipt-page-indicator" aria-live="polite">Page {offset / PAGE_SIZE + 1}</span>

            <button
              type="button"
              disabled={
                busy ||
                state.status !== 'success' ||
                history.length < PAGE_SIZE ||
                offset >= 1000000
              }
              onClick={() => {
                cancelAction()
                setOffset(value => value + PAGE_SIZE)
              }}
            >
              Next
            </button>
            </nav>
          )}
          {details && (!requestedReceipt || details.item.requestId === requestedReceipt) && (
            <section className="dp-receipt-stored-details" aria-label="Stored receipt details">
              <h2>Receipt Details</h2>

              <dl>
                <dt>Request ID</dt>
                <dd>{details.item.requestId}</dd>

                <dt>Receipt ID</dt>
                <dd>
                  {details.item.receiptId ?? 'Unavailable'}
                </dd>

                <dt>Original outcome</dt>
                <dd>{formatStoredReceiptOutcome(details.item.outcome)}</dd>

                <dt>Reason</dt>
                <dd>{details.item.reasonCode}</dd>

                <dt>Policy version</dt>
                <dd>{details.item.policyVersion}</dd>

                <dt>Finalised at</dt>
                <dd><time dateTime={details.item.finalisedAt}>{formatReceiptTimestamp(details.item.finalisedAt)}</time></dd>

                <dt>Receipt availability</dt>
                <dd>
                  {details.envelope
                    ? 'Available'
                    : 'Unavailable'}
                </dd>

                <dt>Cardano registration</dt>
                <dd>
                  <span
                    className="dp-receipt-registration-status"
                    data-registration={
                      details.envelope
                        ? String(details.envelope.cardano.status)
                        : details.item.cardanoStatus
                    }
                  >
                    {formatStoredRegistration(
                      details.envelope
                        ? String(details.envelope.cardano.status)
                        : details.item.cardanoStatus,
                    )}
                  </span>
                </dd>
              </dl>

              {details.envelope && (
                <details className="dp-receipt-portable-json">
                  <summary>Portable receipt JSON</summary>
                  <pre>
                    {JSON.stringify(
                      details.envelope,
                      null,
                      2,
                    )}
                  </pre>
                </details>
              )}

              <button
                type="button"
                className="dp-receipt-details-close"
                onClick={() => {
                  if (requestedReceipt) {
                    cancelAction()
                    navigate(-1)
                  } else {
                    setDetails(null)
                  }
                }}
              >
                {requestedReceipt ? 'Back' : 'Close'}
              </button>
            </section>
          )}
        </>
      ) : (
        <VerifyReceipt
          embedded
          simulated={false}
          initialJson={initialJson}
          verifyReceipt={verifyReceipt}
        />
      )}
    </section>
  )
}

function formatReceiptTimestamp(value: string): string {
  const date = new Date(value)

  if (!Number.isFinite(date.getTime())) {
    return value.trim() || 'Unavailable'
  }

  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
    timeZone: 'UTC',
  }).format(date) + ' UTC'
}

function formatStoredReceiptOutcome(value: string): string {
  switch (value) {
    case 'DIRECTLY_AUTHORISED':
      return 'Directly Authorised'
    case 'REJECTED':
      return 'Rejected'
    case 'CORROBORATED_NOT_AUTHORISED':
      return 'Not Directly Authorised'
    case 'UNVERIFIED':
      return 'Unverified'
    default:
      return 'Unavailable'
  }
}

function formatStoredRegistration(value: string): string {
  switch (value) {
    case 'CONFIRMED':
      return 'Confirmed'
    case 'PENDING':
      return 'Pending'
    case 'FAILED':
      return 'Failed'
    case 'UNAVAILABLE':
      return 'Unavailable'
    default:
      return 'Unavailable'
  }
}

export function ConsolidatedReceiptsPage() {
  const { sessionVersion } = useAuth()

  return (
    <ConnectedReceipts key={sessionVersion} />
  )
}
