import {
  hasSubmissionGuard,
  acquireSubmissionGuard,
} from '../utils/submissionGuard'

import { getDecisionStatus, type DecisionStatus } from '../services/decisionStatusService'
import { ApiError } from '../services/apiClient'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useAuth } from './useAuth'
import { createDecisionService } from '../services/decisionService'
import type {
  DirectDecision,
  DirectReview,
  DecisionResponse,
} from '../types/decision'

interface ReviewState {
  key: string
  review: DirectReview | null
  loading: boolean
  error: string | null
  errorCode: string | null
  submitting: boolean
  result: DecisionResponse | null
  blocked: boolean
  status: DecisionStatus | null
}

function initialState(key: string): ReviewState {
  return {
    key,
    review: null,
    loading: true,
    error: null,
    errorCode: null,
    submitting: false,
    result: null,
    blocked: false,
    status: null,
  }
}

export function useDirectDecision(challengeId: string) {
  const {
    apiClient,
    identity,
    sessionVersion,
    sessionSignal,
  } = useAuth()

  const service = useMemo(
    () => createDecisionService(apiClient),
    [apiClient],
  )

  const [revision, setRevision] = useState(0)

  const key = JSON.stringify([
    sessionVersion,
    identity?.userId,
    identity?.deviceId,
    challengeId,
    revision,
  ])

  const [stored, setStored] = useState<ReviewState>(
    () => initialState(key),
  )

  const state = stored.key === key
    ? stored
    : initialState(key)

  const activeRequest = useRef<{
    key: string
    controller: AbortController
    submitting: boolean
  } | null>(null)

  const reload = useCallback(() => {
    activeRequest.current?.controller.abort()
    setRevision(value => value + 1)
  }, [])

  useEffect(() => {
    const controller = new AbortController()

    const operation = {
      key,
      controller,
      submitting: false,
    }

    activeRequest.current = operation

    const signal = AbortSignal.any([
      controller.signal,
      sessionSignal,
    ])

    async function load() {
      if (signal.aborted) return

      try {
        if (!challengeId || !identity) {
          throw new Error(
            'An authenticated identity and challenge are required.',
          )
        }

        const guarded = hasSubmissionGuard(identity.userId, challengeId)
        const status = await getDecisionStatus(apiClient, challengeId, signal)
        if (status.state !== 'PENDING' || guarded) {
          if (!signal.aborted) setStored({ ...initialState(key), loading: false, blocked: true, status })
          return
        }
        const review = await service.getReview(
          challengeId,
          signal,
        )

        if (review.requestId !== status.requestId) throw new Error("Request binding mismatch")
        if (!signal.aborted) {
          setStored({
            ...initialState(key),
            review,
            loading: false,
            blocked: hasSubmissionGuard(
              identity.userId,
              challengeId,
            ),
          })
        }
      } catch (failure: unknown) {
        if (!signal.aborted) {
          setStored({
            ...initialState(key),
            loading: false,
            errorCode: failure instanceof ApiError ? failure.info.code : null,
            error: failure instanceof Error
              ? failure.message
              : 'Unable to retrieve request.',
          })
        }
      }
    }

    void Promise.resolve().then(load)

    return () => {
      controller.abort()

      if (activeRequest.current === operation) {
        activeRequest.current = null
      }
    }
  }, [
    challengeId,
    identity,
    apiClient,
    service,
    sessionSignal,
    key,
  ])

  const { review, result, blocked, loading, submitting } = state

  const canRespond = Boolean(
    identity &&
    identity.deviceId &&
    !sessionSignal.aborted &&
    review &&
    review.isExpectedSender &&
    review.requestDetails.expectedSenderId === identity.userId &&
    review.challengeState === 'issued' &&
    review.requestStatus === 'delivered' &&
    !result &&
    !blocked &&
    !loading &&
    !submitting,
  )

  async function submit(decision: DirectDecision) {
    const operation = activeRequest.current

    if (!canRespond || !review || !identity || !identity.deviceId ||
        !operation || operation.key !== key ||
        operation.submitting) {
      return
    }

    const signal = AbortSignal.any([
      operation.controller.signal,
      sessionSignal,
    ])

    if (signal.aborted) return

    if (!acquireSubmissionGuard(
      identity.userId,
      challengeId,
    )) {
      setStored(previous =>
        previous.key === key
          ? {
              ...previous,
              blocked: true,
              error: 'Submission status requires verification.',
              errorCode: null,
            }
          : previous,
      )
      return
    }

    operation.submitting = true

    function update(patch: Partial<ReviewState>) {
      if (!signal.aborted) {
        setStored(previous =>
          previous.key === key
            ? { ...previous, ...patch }
            : previous,
        )
      }
    }

    update({
      submitting: true,
      error: null,
    errorCode: null,
    })

    try {
      const accepted = await service.submit(
        review,
        decision,
        identity.deviceId,
        signal,
      )

      update({ result: accepted })
    } catch (failure: unknown) {
      update({
        blocked: true,
        errorCode: failure instanceof ApiError ? failure.info.code : null,
            error: failure instanceof Error
          ? failure.message
          : 'Decision acceptance could not be confirmed.',
      })
      try {
        const status = await getDecisionStatus(
          apiClient,
          challengeId,
          signal,
        )

        if (status.requestId !== review.requestId) {
          return
        }

        update({
          status,
          blocked: true,
          errorCode: null,
        })
      } catch {
        // Keep the submission guard when reconciliation fails.
      }
    } finally {
      // Keep this operation locked after a submission attempt.
      update({ submitting: false })
    }
  }

  return {
    status: state.status,
    review: state.review,
    loading: state.loading,
    error: state.error,
    errorCode: state.errorCode,
    submitting: state.submitting,
    result: state.result,
    blocked: state.blocked,
    canRespond,
    submit,
    reload,
  }
}
