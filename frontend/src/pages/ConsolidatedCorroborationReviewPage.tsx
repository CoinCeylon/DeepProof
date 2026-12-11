import {
  submitControlledCorroboration,
  recoverControlledCorroboration,
} from '../services/corroborationController'

import {
  getCorroborationAttempt,
} from '../services/corroborationAttemptGuard'

import type {
  CorroborationResponse,
} from '../components/corroboration/CorroborationScreens'

import type {
  CorroborationControllerResult,
} from '../services/corroborationController'

import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import {
  CorroborationReview,
} from '../components/corroboration/CorroborationScreens'

import {
  CredentialStatusCard,
} from '../components/verification/CredentialStatusCard'

import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { PageHeader } from '../components/ui/PageHeader'

import { useAuth } from '../hooks/useAuth'
import { useRequestDirectory } from '../hooks/useRequestDirectory'
import { formatRequestReference } from '../utils/requestPresentation'
import { formatUtcForDisplay } from '../utils/time'
import { CheckCircle2, LoaderCircle, RefreshCw } from 'lucide-react'
import { useCorroborationReview } from '../hooks/useCorroborationQueries'
import { useCredentialStatus } from '../hooks/useCredentialStatus'

import {
  toCorroborationInboxRequest,
} from './ConsolidatedInboxPage'

import { ROUTES } from '../routes/paths'

export function ConsolidatedCorroborationReviewPage() {
  const navigate = useNavigate()
  const { requestId } = useParams<{ requestId: string }>()

  const {
    identity,
    sessionVersion,
    sessionSignal,
    isAuthenticated,
    apiClient,
  } = useAuth()

  const review = useCorroborationReview(requestId)
  const credential = useCredentialStatus()
  const directory = useRequestDirectory()

  const [now, setNow] = useState(Date.now)

  useEffect(() => {
    const timer = window.setInterval(
      () => setNow(Date.now()),
      1000,
    )

    return () => window.clearInterval(timer)
  }, [])

  function back() {
    navigate(ROUTES.INBOX)
  }

  function refresh() {
    if (sessionSignal.aborted || busy) return
    directory.refresh()
    review.refresh()
    credential.refresh()
  }

  const account =
    identity?.simulated === false &&
    isAuthenticated &&
    !sessionSignal.aborted
      ? identity
      : null

  const authorised =
    account !== null &&
    account.membershipStatus === 'ACTIVE' &&
    account.deviceStatus === 'ACTIVE' &&
    account.circleTrustStatus === 'TRUSTED' &&
    account.verificationAccessGranted === true

  const scope =
    authorised &&
    account?.userId &&
    account.deviceId &&
    account.memberId &&
    account.circleId &&
    requestId &&
    /^req_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?![\s\S])/.test(requestId)
      ? {
          requestId,
          userId: account.userId,
          deviceId: account.deviceId,
          memberId: account.memberId,
          circleId: account.circleId,
        }
      : null

  const scopeKey = scope
    ? JSON.stringify([sessionVersion, scope])
    : ''

  const current = useRef({
    scopeKey,
    sessionSignal,
    scope,
    review: review.state,
    credential,
  })

  useLayoutEffect(() => {
    current.current = {
      scopeKey,
      sessionSignal,
      scope,
      review: review.state,
      credential,
    }
  })

  const mounted = useRef(false)

  useLayoutEffect(() => {
    mounted.current = true

    return () => {
      mounted.current = false
    }
  }, [])

  const [operation, setOperation] = useState<{
    signal: AbortSignal
    key: string
    status: 'processing' | 'rejected' | 'uncertain'
  } | null>(null)

  const [, setRevision] = useState(0)

  // Poll only local operation state. No automatic network retry.
  useEffect(() => {
    const timer = window.setInterval(
      () => setRevision(value => value + 1),
      500,
    )

    return () => window.clearInterval(timer)
  }, [])

  const operationActive =
    operation?.signal === sessionSignal &&
    operation.key === scopeKey

  const stored = scope && !sessionSignal.aborted
    ? getCorroborationAttempt(sessionSignal, scope.requestId)
    : undefined

  const storedScope =
    stored?.status === 'accepted'
      ? stored.scope
      : stored?.attempt.expectation

  const scopeMatches =
    scope !== null &&
    storedScope !== undefined &&
    scope.requestId === storedScope.requestId &&
    scope.userId === storedScope.userId &&
    scope.deviceId === storedScope.deviceId &&
    scope.memberId === storedScope.memberId &&
    scope.circleId === storedScope.circleId

  const accepted =
    scopeMatches && stored?.status === 'accepted'
      ? stored.acceptance
      : null

  const busy =
    operationActive && operation.status === 'processing'

  const uncertain =
    !accepted &&
    !busy &&
    (
      stored !== undefined ||
      (operationActive && operation.status === 'uncertain')
    )

  function assertCurrentScope() {
    sessionSignal.throwIfAborted()

    if (
      !scope ||
      !mounted.current ||
      current.current.scopeKey !== scopeKey ||
      current.current.sessionSignal !== sessionSignal
    ) {
      throw new Error('Corroboration context changed.')
    }
  }

  function publishResult(result: CorroborationControllerResult) {
    try {
      assertCurrentScope()
    } catch {
      return
    }

    setRevision(value => value + 1)

    setOperation(
      result.status === 'accepted'
        ? null
        : {
            signal: sessionSignal,
            key: scopeKey,
            status:
              result.status === 'not-submitted'
                ? 'rejected'
                : 'uncertain',
          },
    )
  }

  async function submitResponse(response: CorroborationResponse) {
    if (!scope || busy || stored || uncertain) return

    const initial = review.state

    if (
      initial.status !== 'success' ||
      initial.data.requestId !== scope.requestId
    ) return

    const data = initial.data

    function assertSubmissionCurrent() {
      assertCurrentScope()

      const latest = current.current
      const query = latest.review
      const status = latest.credential

      if (
        query.status !== 'success' ||
        query.data.requestId !== data.requestId ||
        query.data.requesterId !== data.requesterId ||
        query.data.expectedSenderId !== data.expectedSenderId ||
        query.data.policyVersion !== data.policyVersion ||
        query.data.expiresAt !== data.expiresAt ||
        query.data.eligible !== true ||
        data.requesterId === scope?.userId ||
        data.expectedSenderId === scope?.userId ||
        !Number.isFinite(Date.parse(data.expiresAt)) ||
        Date.parse(data.expiresAt) <= Date.now() ||
        status.phase !== 'ready' ||
        status.data?.ready !== true ||
        status.data.status !== 'READY' ||
        status.data.expiresAt === null ||
        !(Date.parse(status.data.expiresAt) > Date.now())
      ) {
        throw new Error('Submission readiness changed.')
      }
    }

    try {
      assertSubmissionCurrent()
    } catch {
      return
    }

    setOperation({
      signal: sessionSignal,
      key: scopeKey,
      status: 'processing',
    })

    const result = await submitControlledCorroboration(
      apiClient,
      {
        ...scope,
        requesterId: data.requesterId,
        expectedSenderId: data.expectedSenderId,
        policyVersion: data.policyVersion,
        expiresAt: data.expiresAt,
        response,
      },
      {
        signal: sessionSignal,
        assertCurrent: assertCurrentScope,
        assertSubmissionCurrent,
      },
    )

    publishResult(result)
  }

  async function checkStatus() {
    if (!scope || busy) return

    try {
      assertCurrentScope()
    } catch {
      return
    }

    if (!stored) {
      if (uncertain) return

      setOperation(null)
      refresh()
      return
    }

    if (!scopeMatches) return

    setOperation({
      signal: sessionSignal,
      key: scopeKey,
      status: 'processing',
    })

    const result = await recoverControlledCorroboration(
      apiClient,
      scope,
      {
        signal: sessionSignal,
        assertCurrent: assertCurrentScope,
      },
    )

    publishResult(result)
  }

  // Keep accepted and unresolved evidence accessible even when
  // the pending opportunity disappears or its deadline passes.
  if (scope && (accepted || busy || uncertain)) {
    return (
      <section className="dp-feature-page dp-corroboration-page">
        <PageHeader
          title="Corroborator Review"
          description="Supporting evidence, not direct authorisation."
        />

        {accepted ? (
          <Card role="status">
            <h2 className="dp-corroboration-positive">
              <CheckCircle2 size={20} aria-hidden="true" />
              Response Accepted
            </h2>
            <dl className="dp-corroboration-details">
              <div>
                <dt>Response</dt>
                <dd>
                  {accepted.response === 'SUPPORTS_REQUEST'
                    ? 'Supports Request'
                    : 'Raises Concern'}
                </dd>
              </div>
              <div>
                <dt>Midnight Proof</dt>
                <dd>Verified</dd>
              </div>
              <div>
                <dt>Policy Version</dt>
                <dd>{accepted.evidence.signedPayload.policyVersion}</dd>
              </div>
              <div>
                <dt>Accepted At</dt>
                <dd>{formatUtcForDisplay(accepted.evidence.acceptedAt)}</dd>
              </div>
              <div>
                <dt>Request Reference</dt>
                <dd title={accepted.requestId}>{formatRequestReference(accepted.requestId)}</dd>
              </div>
              <div>
                <dt>Policy Decision Reference</dt>
                <dd>{accepted.evidence.policyDecisionId}</dd>
              </div>
            </dl>
            <p>Your accepted response is read-only and cannot be changed.</p>
          </Card>
        ) : busy ? (
          <Card role="status">
            <h2 className="dp-corroboration-processing">
              <LoaderCircle size={20} aria-hidden="true" />
              Processing Response
            </h2>
            <p>
              Checking, generating, verifying or recovering
              the authoritative corroboration response.
            </p>
          </Card>
        ) : (
          <Card role="alert">
            <h2>Submission Status Uncertain</h2>
            <p>
              Acceptance has not been established.
              Do not submit a replacement response.
            </p>
            <Button
              variant="secondary"
              disabled={!scopeMatches}
              onClick={() => void checkStatus()}
            >
              Check Status
            </Button>
          </Card>
        )}

        <Button variant="secondary" onClick={back}>
          Back to Inbox
        </Button>
      </section>
    )
  }

  if (
    !authorised ||
    review.state.status !== 'success' ||
    review.state.data.requestId !== requestId
  ) {
    const loading =
      authorised && review.state.status === 'loading'

    return (
      <section className="dp-feature-page dp-corroboration-page">
        <PageHeader
          title="Corroborator Review"
          description="Review supporting verification evidence."
        />

        <Card>
          <h2>
            {loading
              ? 'Loading request information'
              : 'Request information unavailable'}
          </h2>

          <p role={loading ? 'status' : 'alert'}>
            {loading
              ? 'Retrieving authorised request details.'
              : 'Authorised corroborator review data could not be established.'}
          </p>

          <Button
            variant="secondary"
            disabled={!authorised || loading || !requestId}
            onClick={refresh}
          >
            Refresh Request
          </Button>

          <Button variant="secondary" onClick={back}>
            Back to Inbox
          </Button>
        </Card>
      </section>
    )
  }

  const data = review.state.data

  if (
    !account ||
    !account.userId ||
    !account.deviceId ||
    !account.circleId ||
    !account.memberId ||
    data.requesterId === account.userId ||
    data.expectedSenderId === account.userId ||
    Date.parse(data.expiresAt) <= now
  ) {
    return (
      <section className="dp-feature-page dp-corroboration-page">
        <PageHeader title="Corroborator Review" />

        <Card>
          <h2>Request no longer available</h2>
          <p role="alert">
            This request cannot currently accept your response.
          </p>

          <Button variant="secondary" onClick={back}>
            Back to Inbox
          </Button>
        </Card>
      </section>
    )
  }

  const credentialReady =
    credential.phase === 'ready' &&
    credential.data?.ready === true &&
    credential.data.status === 'READY' &&
    credential.data.expiresAt !== null &&
    Date.parse(credential.data.expiresAt) > now

  const credentialLabel =
    credential.phase === 'loading'
      ? 'Checking credential'
      : credentialReady
        ? 'Ready'
        : credential.phase === 'error'
          ? 'Credential status unavailable'
          : credential.data?.status === 'READY'
            ? 'Credential readiness not established'
            : credential.data?.status
                .toLowerCase()
                .replaceAll('_', ' ') ??
              'Credential readiness not established'

  const request = toCorroborationInboxRequest(
    data,
    userId => directory.resolveMemberName(account.circleId!, userId),
  )

  return (
    <>
      <CorroborationReview
        key={JSON.stringify([
          sessionVersion,
          account.userId,
          account.deviceId,
          account.circleId,
          requestId,
        ])}
        request={request}
        now={now}
        memberName={directory.resolveMemberName(account.circleId, account.userId)}
        deviceName={directory.resolveCurrentDeviceName(account.deviceId)}
        state={
          operationActive && operation.status === 'rejected'
            ? 'rejected'
            : 'idle'
        }
        credentialReady={credentialReady}
        credentialStatusLabel={credentialLabel}
        submissionEnabled={
          scope !== null &&
          credentialReady &&
          data.eligible === true &&
          stored === undefined &&
          !busy &&
          !uncertain
        }
        onBack={back}
        onSubmit={response => void submitResponse(response)}
        onCheckStatus={() => void checkStatus()}
      />

      <CredentialStatusCard
        label={credentialLabel}
        description={
          credentialReady
            ? 'The backend reports a ready corroboration credential. Request-specific proof readiness must still be checked before submission.'
            : 'Credential readiness has not been established.'
        }
        tone={
          credentialReady
            ? 'positive'
            : credential.phase === 'loading'
              ? 'pending'
              : 'restricted'
        }
      />

      <div className="dp-corroboration-refresh">
        <Button
          variant="secondary"
          leadingIcon={<RefreshCw size={16} />}
          onClick={refresh}
          loading={credential.phase === 'loading'}
          loadingText="Refreshing eligibility..."
          disabled={sessionSignal.aborted || busy}
        >
          Refresh Eligibility and Credential Status
        </Button>
      </div>
    </>
  )
}
