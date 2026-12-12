import { useEffect, useRef, useState } from 'react'

import { useAuth } from '../../hooks/useAuth'
import {
  acquireCreationGuard,
  clearCreationGuard,
  hasPendingCreation,
} from '../../utils/requestCreationGuard'
import { createRequestService } from '../../services/requestService'
import { CreateRequestDrawer } from './CreateRequestDrawer'
import { RequestSubmissionConfirmation } from './RequestSubmissionConfirmation'

import { Button, Card } from '../ui'

import type { RequestCreationOptions } from './RequestCreationWorkflow'
import type { CreateRequestInput } from '../../types/request'

interface Props {
  onClose: () => void
  onCreated: (requestId: string) => void
  onUncertain: () => void
}

type OptionsState =
  | { status: 'loading' }
  | { status: 'error' }
  | {
      status: 'success'
      options: RequestCreationOptions
    }

export function ConnectedRequestCreation({
  onClose,
  onCreated,
  onUncertain,
}: Props) {
  const auth = useAuth()

  return (
    <CreationSession
      key={auth.sessionVersion}
      onClose={onClose}
      onCreated={onCreated}
      onUncertain={onUncertain}
    />
  )
}

function CreationSession({
  onClose,
  onCreated,
  onUncertain,
}: Props) {

  const {
    identity,
    apiClient,
    sessionSignal,
    isAuthenticated,
  } = useAuth()

  const [state, setState] = useState<OptionsState>({
    status: 'loading',
  })

  const [attempt, setAttempt] = useState(0)

  const [review, setReview] =
    useState<CreateRequestInput | null>(null)

  const [submission, setSubmission] = useState<
    'idle' | 'submitting' | 'uncertain' | 'accepted'
  >('idle')

  const submissionLock = useRef(false)
  const submissionController = useRef<AbortController | null>(null)

  useEffect(() => {
    return () => {
      submissionController.current?.abort()
    }
  }, [])

  const userId = identity?.userId
  const circleId =
    identity && identity.simulated === false
      ? identity.circleId
      : undefined

  const authorised =
    isAuthenticated &&
    identity !== null &&
    identity.simulated === false &&
    Boolean(userId) &&
    Boolean(circleId) &&
    !sessionSignal.aborted

  useEffect(() => {
    if (!authorised || !userId || !circleId) {
      return
    }

    const controller = new AbortController()

    const cancel = () => controller.abort()

    sessionSignal.addEventListener(
      'abort',
      cancel,
      { once: true },
    )

    if (sessionSignal.aborted) {
      controller.abort()
    }

    const service = createRequestService(apiClient)

    void service.getCreationOptions(
      userId,
      circleId,
      controller.signal,
    ).then(options => {
      if (!controller.signal.aborted) {
        setState({
          status: 'success',
          options,
        })
      }
    }).catch(() => {
      if (!controller.signal.aborted) {
        setState({ status: 'error' })
      }
    })

    return () => {
      controller.abort()

      sessionSignal.removeEventListener(
        'abort',
        cancel,
      )
    }
  }, [
    authorised,
    userId,
    circleId,
    apiClient,
    sessionSignal,
    attempt,
  ])

  async function submitRequest() {
    if (
      submissionLock.current ||
      submission !== 'idle' ||
      !authorised ||
      !review ||
      !userId ||
      !circleId ||
      state.status !== 'success' ||
      sessionSignal.aborted
    ) {
      return
    }

    const options = state.options

    if (
      review.circleId !== circleId ||
      options.config.requesterId !== userId ||
      review.expectedSenderId === userId ||
      !options.sendersByCircle[circleId]?.some(
        sender => sender.value === review.expectedSenderId,
      )
    ) {
      return
    }

    if (!acquireCreationGuard(userId, circleId)) {
      submissionLock.current = true
      setSubmission('uncertain')
      return
    }

    submissionLock.current = true
    setSubmission('submitting')

    const controller = new AbortController()
    submissionController.current = controller

    const cancel = () => controller.abort()

    sessionSignal.addEventListener(
      'abort',
      cancel,
      { once: true },
    )

    if (sessionSignal.aborted) {
      controller.abort()
    }

    try {
      const result = await createRequestService(
        apiClient,
      ).createRequest(
        { ...review },
        controller.signal,
      )

      if (
        controller.signal.aborted ||
        sessionSignal.aborted
      ) {
        return
      }

      clearCreationGuard(userId, circleId)

      setSubmission('accepted')
      onCreated(result.requestId)

    } catch {
      if (
        controller.signal.aborted ||
        sessionSignal.aborted
      ) {
        return
      }

      // A failed response does not prove that the
      // server failed to create the request.
      // Never automatically retry a creation POST.
      setSubmission('uncertain')

    } finally {
      sessionSignal.removeEventListener(
        'abort',
        cancel,
      )

      submissionController.current = null
    }
  }

  if (!authorised) {
    return (
      <Card>
        <p role="alert">
          Request creation requires an authorised account.
        </p>

        <Button onClick={onClose}>
          Close
        </Button>
      </Card>
    )
  }

  if (
    userId &&
    circleId &&
    submission === 'idle' &&
    hasPendingCreation(userId, circleId)
  ) {
    return (
      <Card>
        <h2>Previous submission requires review</h2>

        <p role="alert">
          A previous submission could not be confirmed,
          or submission protection is unavailable.
          Check My Requests before creating another request.
        </p>

        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            gap: '12px',
            marginTop: '16px',
          }}
        >
          <Button onClick={onUncertain}>
            Check My Requests
          </Button>

          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        </div>

        <p>
          If you have reviewed your requests and confirmed
          that another submission is appropriate, you may
          reset the local submission protection.
        </p>

        <Button
          variant="secondary"
          onClick={() => {
            if (window.confirm(
              'Have you checked My Requests and confirmed that another submission is appropriate?'
            )) {
              if (clearCreationGuard(userId, circleId)) {
                setReview(null)
                setState({ status: 'loading' })
                setAttempt(previous => previous + 1)
              }
            }
          }}
        >
          Reset Submission Protection
        </Button>
      </Card>
    )
  }

  if (state.status === 'loading') {
    return (
      <Card>
        <p role="status">
          Loading your trusted circle and eligible senders...
        </p>

        <Button onClick={onClose}>
          Cancel
        </Button>
      </Card>
    )
  }

  if (state.status === 'error') {
    return (
      <Card>
        <p role="alert">
          Request creation options could not be loaded.
          Please try again.
        </p>

        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            gap: '12px',
            marginTop: '16px',
          }}
        >
          <Button
            onClick={() => {
              setState({ status: 'loading' })
              setAttempt(previous => previous + 1)
            }}
          >
            Retry
          </Button>

          <Button
            variant="secondary"
            onClick={onClose}
          >
            Close
          </Button>
        </div>
      </Card>
    )
  }

  const options = state.options

  if (
    options.config.requesterId !== userId ||
    options.circles[0]?.value !== circleId
  ) {
    return (
      <Card>
        <p role="alert">
          Your account context has changed.
          Please reopen request creation.
        </p>

        <Button onClick={onClose}>
          Close
        </Button>
      </Card>
    )
  }

  const hasEligibleSenders =
    Object.values(options.sendersByCircle)
      .some(senders => senders.length > 0)

  return (
    <>
      {!hasEligibleSenders && (
        <Card>
          <p role="status">
            No eligible senders are currently available
            in your trusted circle.
          </p>
        </Card>
      )}

      <CreateRequestDrawer
        open={review === null && submission === 'idle'}
        onClose={onClose}
        circles={options.circles}
        sendersByCircle={options.sendersByCircle}
        config={options.config}
        onReview={setReview}
      />

      {(submission === 'idle' ||
        submission === 'submitting') && (
        <RequestSubmissionConfirmation
          input={review}
          circleLabel={
            options.circles.find(
              circle => circle.value === review?.circleId,
            )?.label ?? ''
          }
          senderLabel={
            options.sendersByCircle[circleId ?? '']?.find(
              sender => sender.value === review?.expectedSenderId,
            )?.label ?? ''
          }
          onBack={() => {
            if (!submissionLock.current) {
              setReview(null)
            }
          }}
          onConfirm={() => {
            void submitRequest()
          }}
          previewOnly={false}
          submitting={submission === 'submitting'}
        />
      )}

      {submission === 'uncertain' && (
        <Card>
          <h2>Submission status could not be confirmed</h2>

          <p role="alert">
            Your request may already have been created.
            Check My Requests before attempting another
            submission.
          </p>

          <Button onClick={onUncertain}>
            Check My Requests
          </Button>
        </Card>
      )}

      {submission === 'accepted' && (
        <Card>
          <p role="status">
            Request successfully created.
          </p>
        </Card>
      )}
    </>
  )
}
