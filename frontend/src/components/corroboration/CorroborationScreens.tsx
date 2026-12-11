import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  ShieldCheck,
  Clock,
  AlertTriangle,
  CheckCircle2,
  LockKeyhole,
  Users,
} from 'lucide-react'

import { Button } from '../ui/Button'
import { Card } from '../ui/Card'
import { PageHeader } from '../ui/PageHeader'
import { DataTable } from '../ui/DataTable'
import { ConfirmationDialog } from '../ui/ConfirmationDialog'

import {
  remainingSeconds,
  parseCorroborationExpiry,
  formatRemaining,
  canSubmitCorroboration,
} from './corroborationUtils'

import '../../styles/corroboration.css'

export type CorroborationResponse =
  | 'SUPPORTS_REQUEST'
  | 'RAISES_CONCERN'

export type SubmissionState =
  | 'idle'
  | 'processing'
  | 'accepted'
  | 'rejected'
  | 'uncertain'

export interface CorroborationRequest {
  readonly requestId: string
  readonly reference: string
  readonly requester: string
  readonly expectedSender: string
  readonly requestType: string
  readonly channel: string
  readonly amount: string
  readonly recipient: string
  readonly account: string
  readonly description: string
  readonly policyVersion: string
  readonly expiresAt: string
  readonly eligible: boolean
  readonly status: 'pending' | 'completed' | 'unavailable'
}

interface InboxProps {
  readonly requests: readonly CorroborationRequest[]
  readonly now: number
  readonly onReview: (requestId: string) => void
  readonly onDirectRequests: () => void
  readonly unavailableReason?: string
  readonly embedded?: boolean
}

export function CorroborationInbox({
  requests,
  now,
  onReview,
  onDirectRequests,
  unavailableReason,
  embedded = false,
}: InboxProps) {
  const [filter, setFilter] = useState('pending')

  const filtered = requests.filter((request) => {
    if (embedded) return request.status === 'pending'
    if (filter === 'all') return true
    return request.status === filter
  })

  return (
    <div className="dp-feature-page dp-corroboration-page">
      {!embedded && (
        <>
      <PageHeader
        title="Inbox"
        description="Review verification requests from your trusted circle."
      />

      <div className="dp-corroboration-tabs">
        <Button
          variant="secondary"
          onClick={onDirectRequests}
        >
          Direct Requests
        </Button>

        <Button
          variant="primary"
          aria-current="page"
        >
          Corroboration
        </Button>
      </div>
        </>
      )}

      <Card>
        <div className="dp-corroboration-section-heading">
          <div>
            <h2>Corroboration Requests</h2>
            <p>
              Provide supporting evidence for requests
              from your trusted circle.
            </p>
          </div>

          {!embedded && (
          <label className="dp-corroboration-filter">
            Status
            <select id="corroboration-status-filter" name="corroboration-status-filter"
              value={filter}
              onChange={(event) =>
                setFilter(event.target.value)
              }
            >
              <option value="pending">Pending</option>
              <option value="completed">Completed</option>
              <option value="unavailable">Unavailable</option>
              <option value="all">All</option>
            </select>
          </label>
          )}
        </div>

        <DataTable
          caption="Corroboration requests"
          rows={filtered}
          getRowKey={(request) => request.requestId}
          emptyMessage={unavailableReason ?? "No matching corroboration requests."}
          columns={[
            {
              key: 'requester',
              header: 'Requester',
              render: (request) => request.requester,
            },
            {
              key: 'request',
              header: 'Request',
              render: (request) => (
                <div>
                  <strong>{request.requestType}</strong>
                  <div className="dp-corroboration-muted">
                    {request.reference}
                  </div>
                </div>
              ),
            },
            {
              key: 'remaining',
              header: 'Time Remaining',
              render: (request) =>
                request.status === 'pending'
                  ? formatRemaining(
                      remainingSeconds(request.expiresAt, now),
                    )
                  : '—',
            },
            {
              key: 'action',
              header: 'Action',
              render: (request) => (
                <Button
                  variant="secondary"
                  disabled={
                    request.status !== 'completed' &&
                    !canSubmitCorroboration(
                      request,
                      now,
                      'idle',
                    )
                  }
                  onClick={() => onReview(request.requestId)}
                >
                  {request.status === 'completed'
                    ? 'View Response'
                    : 'Review'}
                </Button>
              ),
            },
          ]}
        />
      </Card>

      <aside className="dp-corroboration-notice">
        <ShieldCheck size={22} aria-hidden="true" />
        <div>
          <strong>Corroboration eligibility</strong>
          <p>
            An active membership, valid credential and
            circle-trusted device are required.
            Eligibility is determined and rechecked
            by the backend.
          </p>
        </div>
      </aside>
    </div>
  )
}

interface ReviewProps {
  readonly request: CorroborationRequest
  readonly now: number
  readonly memberName: string
  readonly deviceName: string
  readonly state: SubmissionState
  readonly acceptedResponse?: CorroborationResponse
  readonly credentialReady?: boolean
  readonly credentialStatusLabel?: string
  readonly submissionEnabled?: boolean
  readonly submissionRestriction?: string
  readonly onBack: () => void
  readonly onSubmit: (response: CorroborationResponse) => void
  readonly onCheckStatus: () => void
}

export function CorroborationReview({
  request,
  now,
  memberName,
  deviceName,
  state,
  acceptedResponse,
  credentialReady,
  credentialStatusLabel,
  submissionEnabled = true,
  submissionRestriction,
  onBack,
  onSubmit,
  onCheckStatus,
}: ReviewProps) {
  const [confirmation, setConfirmation] =
    useState<CorroborationResponse | null>(null)

  const submissionGuard = useRef(false)

  const contextKey = JSON.stringify([
    request.requestId,
    request.reference,
    request.requester,
    request.expectedSender,
    request.requestType,
    request.channel,
    request.amount,
    request.recipient,
    request.account,
    request.description,
    request.policyVersion,
    request.expiresAt,
    memberName,
    deviceName,
    credentialReady,
    credentialStatusLabel,
    submissionEnabled,
  ])

  const allowed =
    submissionEnabled &&
    credentialReady !== false &&
    canSubmitCorroboration(
      request,
      now,
      state,
    )

  const [previousContext, setPreviousContext] =
    useState(contextKey)

  const [previousAllowed, setPreviousAllowed] =
    useState(allowed)

  const contextChanged = previousContext !== contextKey

  // Permanently invalidate stale confirmation selections.
  if (contextChanged || previousAllowed !== allowed) {
    setPreviousContext(contextKey)
    setPreviousAllowed(allowed)
    setConfirmation(null)
  }

  const expiry = parseCorroborationExpiry(request.expiresAt)
  const seconds = remainingSeconds(request.expiresAt, now)

  const [previousState, setPreviousState] = useState(state)
  const [submitted, setSubmitted] = useState(false)

  // The parent must explicitly permit another attempt.
  // Reopening a confirmation cannot release the guard.
  if (previousState !== state) {
    setPreviousState(state)

    if (state === 'idle') {
      setSubmitted(false)
    }
  }

  useEffect(() => {
    if (state === 'idle' && !submitted) {
      submissionGuard.current = false
    }
  }, [state, submitted])

  const supporting = confirmation === 'SUPPORTS_REQUEST'

  function openConfirmation(
    response: CorroborationResponse,
  ) {
    if (!allowed || submitted || submissionGuard.current) return

    setConfirmation(response)
  }

  function confirmSubmission() {
    if (
      !allowed ||
      contextChanged ||
      submitted ||
      confirmation === null ||
      submissionGuard.current
    ) {
      return
    }

    submissionGuard.current = true
    setSubmitted(true)
    const response = confirmation

    setConfirmation(null)
    onSubmit(response)
  }

  return (
    <div className="dp-feature-page dp-corroboration-page">
      <Button
        variant="secondary"
        leadingIcon={<ArrowLeft size={16} />}
        onClick={onBack}
      >
        Back to Inbox
      </Button>

      <PageHeader
        title="Review Request"
        description="Review the locked request details before responding."
        actions={
          <span className="dp-corroboration-policy">
            Policy Version {request.policyVersion}
          </span>
        }
      />

      <aside className="dp-corroboration-notice">
        <Users size={22} aria-hidden="true" />
        <div>
          <strong>Your role: Corroborator</strong>
          <p>
            {memberName}, you are providing supporting
            context, not authorising this request.
          </p>
        </div>
      </aside>

      <Card>
        <div className="dp-corroboration-section-heading">
          <h2>
            <LockKeyhole size={19} aria-hidden="true" />
            Locked Request Details
          </h2>
          <span className="dp-corroboration-policy">
            {request.reference}
          </span>
        </div>

        <dl className="dp-corroboration-details">
          {[
            ['Requester', request.requester],
            ['Expected Sender', request.expectedSender],
            ['Communication Channel', request.channel],
            ['Request Type', request.requestType],
            ['Amount', request.amount],
            ['Recipient', request.recipient],
            ['Account Reference', request.account],
            ['Description', request.description],
          ].map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <div className="dp-corroboration-grid">
        <Card>
          <h2>
            <ShieldCheck size={20} aria-hidden="true" />
            Eligibility
          </h2>

          {request.eligible ? (
            <>
              <p className="dp-corroboration-positive">
                <CheckCircle2 size={18} aria-hidden="true" />
                <span>Active membership</span>
              </p>
              {credentialReady === undefined ? (
                <p className="dp-corroboration-positive">
                  <CheckCircle2 size={18} aria-hidden="true" />
                  <span>Valid credential</span>
                </p>
              ) : credentialReady ? (
                <p className="dp-corroboration-positive">
                  <CheckCircle2 size={18} aria-hidden="true" />
                  <span>Valid credential</span>
                </p>
              ) : (
                <p role="status">
                  <span>
                    {credentialStatusLabel ??
                      'Credential readiness not established'}
                  </span>
                </p>
              )}
              <p className="dp-corroboration-positive">
                <CheckCircle2 size={18} aria-hidden="true" />
                <span>Circle-trusted device: {deviceName}</span>
              </p>
            </>
          ) : (
            <p role="alert">
              Eligibility has not been established.
            </p>
          )}

          <p className="dp-corroboration-muted">
            Eligibility is rechecked by the backend
            during submission.
          </p>
        </Card>

        <Card>
          <h2>
            <Clock size={20} aria-hidden="true" />
            Time Remaining
          </h2>

          <strong className="dp-corroboration-countdown">
            {formatRemaining(seconds)}
          </strong>

          <p className="dp-corroboration-muted">
            {Number.isFinite(expiry)
              ? `Expires at ${new Date(expiry).toISOString().slice(11, 19)} UTC`
              : 'Expiry time unavailable'}
          </p>

          <p className="dp-corroboration-muted">
            {state === 'accepted'
              ? 'Response recorded.'
              : seconds === 0
                ? 'Submission window expired.'
                : 'Respond before the request expires.'}
          </p>
        </Card>
      </div>

      <aside className="dp-corroboration-warning">
        <AlertTriangle size={22} aria-hidden="true" />
        <p>
          Corroboration is not direct authorisation.
          Only the expected sender's explicit signed
          response can authorise the request.
        </p>
      </aside>

      {state === 'processing' && (
        <Card role="status">
          <h2>Processing Response</h2>
          <p>
            Generating and verifying the Midnight proof,
            checking eligibility and recording the response.
          </p>
        </Card>
      )}

      {state === 'accepted' && (
        <Card role="status">
          <h2 className="dp-corroboration-positive">
            <CheckCircle2 size={20} aria-hidden="true" />
            Response Accepted
          </h2>
          <p>
            {acceptedResponse === 'SUPPORTS_REQUEST'
              ? 'Supporting response recorded.'
              : acceptedResponse === 'RAISES_CONCERN'
                ? 'Concern response recorded.'
                : 'Accepted response details unavailable.'}
          </p>
          <p>
            Your accepted response is read-only and
            cannot be changed.
          </p>
          <Button
            variant="secondary"
            onClick={onCheckStatus}
          >
            View Accepted Response
          </Button>
        </Card>
      )}

      {state === 'rejected' && (
        <Card role="alert">
          <h2>Response Not Accepted</h2>
          <p>
            Recheck eligibility and retry only when
            the backend confirms submission is permitted.
          </p>
          <Button
            variant="secondary"
            onClick={onCheckStatus}
          >
            Recheck Eligibility
          </Button>
        </Card>
      )}

      {state === 'uncertain' && (
        <Card role="alert">
          <h2>Submission Status Uncertain</h2>
          <p>
            Check the authoritative submission status
            before attempting another submission.
          </p>
          <Button
            variant="secondary"
            onClick={onCheckStatus}
          >
            Check Status
          </Button>
        </Card>
      )}

      {submissionRestriction && (
        <aside className="dp-corroboration-notice" role="status">
          <p>{submissionRestriction}</p>
        </aside>
      )}

      {state !== 'accepted' && (
        <div className="dp-corroboration-actions">
          <Button
            variant="secondary"
            disabled={!allowed || submitted}
            onClick={() =>
              openConfirmation('RAISES_CONCERN')
            }
          >
            Raises Concern
          </Button>

          <Button
            variant="primary"
            disabled={!allowed || submitted}
            onClick={() =>
              openConfirmation('SUPPORTS_REQUEST')
            }
          >
            Supports Request
          </Button>
        </div>
      )}

      <ConfirmationDialog
        open={
          confirmation !== null &&
          allowed &&
          !submitted &&
          !contextChanged
        }
        title={
          supporting
            ? 'Submit supporting response?'
            : 'Submit concern?'
        }
        description={
          supporting
            ? 'You are providing supporting evidence, not direct authorisation. A Midnight proof is generated and verified during submission. Once accepted, your signed response cannot be changed.'
            : 'You are raising a concern, not rejecting on behalf of the sender. An accepted blocking concern prevents a positive corroboration outcome. A Midnight proof is generated and verified during submission. Once accepted, your signed response cannot be changed.'
        }
        confirmLabel="Submit Response"
        cancelLabel="Cancel"
        loading={state === 'processing'}
        onConfirm={confirmSubmission}
        onCancel={() => setConfirmation(null)}
      />
    </div>
  )
}