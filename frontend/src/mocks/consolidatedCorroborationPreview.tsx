import { useEffect, useRef, useState } from 'react'
import { useNavigate, useLocation } from 'react-router'
import { Button } from '../components/ui/Button'
import { InboxPage } from '../pages/InboxPage'

import {
  CorroborationInbox,
  CorroborationReview,
} from '../components/corroboration/CorroborationScreens'

import type {
  CorroborationRequest,
  CorroborationResponse,
  SubmissionState,
} from '../components/corroboration/CorroborationScreens'

import '../index.css'
import '../styles/requestFeatures.css'

const initialTime = Date.parse('2026-12-05T10:15:00Z')

const request: CorroborationRequest = {
  requestId: 'req_preview_1042',
  reference: 'DP-1042',
  requester: 'Taylor Reed',
  expectedSender: 'Priya Shah',
  requestType: 'Bank Transfer',
  channel: 'Email',
  amount: 'USD 4,850',
  recipient: 'Northbridge Supplies',
  account: 'Ending 4821',
  description: 'Invoice NB-208',
  policyVersion: '1',
  expiresAt: '2026-12-05T10:19:30Z',
  eligible: true,
  status: 'pending',
}

export function CorroborationPreview({ unified = false }: { unified?: boolean } = {}) {
  const navigate = useNavigate()
  const pendingTimer = useRef<number | null>(null)

  useEffect(() => {
    return () => {
      if (pendingTimer.current !== null) {
        window.clearTimeout(pendingTimer.current)
        pendingTimer.current = null
      }
    }
  }, [])

  const [now, setNow] = useState(initialTime)
  const [localReviewing, setReviewing] = useState(false)
  const location = useLocation()
  const reviewing = unified
    ? location.pathname.startsWith('/inbox/corroboration/')
    : localReviewing
  const [state, setState] =
    useState<SubmissionState>('idle')

  const [acceptedResponse, setAcceptedResponse] =
    useState<CorroborationResponse | undefined>()

  const [scenario, setScenario] =
    useState<'accepted' | 'rejected' | 'uncertain'>(
      'accepted',
    )

  const [previewRevision, setPreviewRevision] = useState(0)
  const [statusNotice, setStatusNotice] = useState('')

  const currentRequest: CorroborationRequest = {
    ...request,
    status: state === 'accepted'
      ? 'completed'
      : state === 'processing' || state === 'uncertain'
        ? 'unavailable'
        : 'pending',
    eligible: state !== 'rejected',
  }

  function submit(response: CorroborationResponse) {
    if (state !== 'idle' || pendingTimer.current !== null) {
      return
    }

    setStatusNotice('')
    setState('processing')

    pendingTimer.current = window.setTimeout(() => {
      pendingTimer.current = null
      if (scenario === 'accepted') {
        setAcceptedResponse(response)
      }

      setState(scenario)
    }, 900)
  }

  function reset() {
    setState('idle')
    setAcceptedResponse(undefined)
    setScenario('accepted')
    setNow(initialTime)
    setReviewing(false)
    setPreviewRevision(value => value + 1)
    setStatusNotice('')
    navigate('/inbox')
  }

  return (
    <>






      {reviewing ? (
        <CorroborationReview
          request={currentRequest}
          now={now}
          memberName="Morgan Ellis"
          deviceName="Morgan's phone"
          state={state}
          {...(acceptedResponse !== undefined
            ? { acceptedResponse }
            : {})}
          onBack={() => {
            setReviewing(false)
            navigate('/inbox')
          }}
          onSubmit={submit}
          onCheckStatus={() => {
            if (state === 'accepted') {
              setStatusNotice(
                acceptedResponse === 'SUPPORTS_REQUEST'
                  ? 'Demo record DP-1042: Supporting response accepted. Read-only evidence; not direct authorisation.'
                  : 'Demo record DP-1042: Concern response accepted. Read-only evidence; not a direct sender rejection.',
              )
            } else if (state === 'rejected') {
              setStatusNotice(
                'Demo only: eligibility has not been re-established. Submission remains disabled.',
              )
            } else {
              setStatusNotice(
                'Demo only: submission status remains uncertain. Do not retry until the backend confirms the original result.',
              )
            }
          }}
        />
      ) : (
        <InboxPage
          key={previewRevision}
          preview
          embeddedPreview
          initialCategory={unified ? 'direct' : 'corroboration'}
          onReviewDirect={record => {
            navigate(`/inbox/direct/${encodeURIComponent(record.id)}`)
          }}
          records={[
            {
              id: 'ch_87654321-4321-4321-8321-cba987654321',
              requester: 'Alex',
              title: 'Money Transfer',
              summary: 'LKR 4,850.00',
              category: 'direct',
              status: 'Pending',
              timeRemaining: '08:45',
            },
            {
              id: 'ch_demo_direct_02',
              requester: 'Jamie Reed',
              title: 'Payment Request',
              summary: 'Development preview response',
              category: 'direct',
              status: 'Completed',
              response: 'Confirmed',
            },
          ]}
          renderCorroboration={onBack => (
            <CorroborationInbox
              embedded
              requests={[currentRequest]}
              now={now}
              onReview={() => {
                setReviewing(true)
                navigate('/inbox/corroboration/req_preview_1042')
              }}
              onDirectRequests={onBack}
            />
          )}
        />
      )}

      {statusNotice && (
        <aside
          className="dp-corroboration-notice dp-corroboration-status-notice"
          role="status"
        >
          <p>{statusNotice}</p>
        </aside>
      )}

      <section
        className="dp-corroboration-preview-controls"
        aria-label="Development preview controls"
      >
        <strong>DEMO PREVIEW — No live submissions</strong>

        <span>
          {new Date(now).toISOString().slice(11, 16)} UTC
        </span>

        {[1, 5, 10].map((minutes) => (
          <Button
            key={minutes}
            variant="secondary"
            disabled={state === 'processing'}
            onClick={() =>
              setNow((value) => value + minutes * 60000)
            }
          >
            +{minutes} min
          </Button>
        ))}

        <label>
          Simulated result{' '}
          <select id="corroboration-simulated-result" name="corroboration-simulated-result"
            value={scenario}
            disabled={state === 'processing'}
            onChange={(event) => {
              const value = event.target.value

              if (
                value === 'accepted' ||
                value === 'rejected' ||
                value === 'uncertain'
              ) {
                setScenario(value)
              }
            }}
          >
            <option value="accepted">Accepted</option>
            <option value="rejected">Not accepted</option>
            <option value="uncertain">Uncertain</option>
          </select>
        </label>

        <Button
          variant="secondary"
          disabled={state === 'processing'}
          onClick={reset}
        >
          Reset Demo
        </Button>
      </section>
    </>
  )
}
