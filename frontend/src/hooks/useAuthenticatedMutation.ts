import {
  useCallback,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'

import { useAuth } from './useAuth'

import {
  isAbortError,
  isMutationOutcomeUncertain,
  toFeatureError,
} from '../utils/featureErrors'

import type { ApiErrorInfo } from '../types/api'

export type MutationState<T> =
  | { status: 'idle' }
  | { status: 'pending' }
  | { status: 'success'; data: T }
  | {
      status: 'error'
      error: ApiErrorInfo
      outcomeUncertain: boolean
    }

export type MutationResult<T> =
  | { status: 'success'; data: T }
  | {
      status: 'error'
      error: ApiErrorInfo
      outcomeUncertain: boolean
    }
  | { status: 'ignored' }
  | { status: 'aborted' }

type MutationFunction<TInput, TOutput> = (
  input: TInput,
  signal: AbortSignal,
) => Promise<TOutput>

interface MutationSnapshot<T> {
  scope: AbortController
  sessionVersion: number
  sessionSignal: AbortSignal
  state: MutationState<T>
}

export function useAuthenticatedMutation<TInput, TOutput>(
  mutation: MutationFunction<TInput, TOutput>,
) {
  const {
    isAuthenticated,
    sessionVersion,
    sessionSignal,
  } = useAuth()

  const mutationRef = useRef(mutation)

  useLayoutEffect(() => {
    mutationRef.current = mutation
  }, [mutation])

  const scopeRef = useRef<AbortController | null>(null)

  const pendingRef = useRef<AbortController | null>(null)

  const uncertainRef = useRef(false)

  const [snapshot, setSnapshot] =
    useState<MutationSnapshot<TOutput> | null>(null)

  useLayoutEffect(() => {
    const scope = new AbortController()

    scopeRef.current = scope
    pendingRef.current = null
    uncertainRef.current = false

    return () => {
      scope.abort()

      if (scopeRef.current === scope) {
        pendingRef.current?.abort()
        pendingRef.current = null
        scopeRef.current = null
      }
    }
  }, [
    isAuthenticated,
    sessionVersion,
    sessionSignal,
  ])

  const execute = useCallback(
    async (
      input: TInput,
    ): Promise<MutationResult<TOutput>> => {
      const currentScope = scopeRef.current

      if (
        !isAuthenticated ||
        sessionSignal.aborted ||
        currentScope === null ||
        currentScope.signal.aborted ||
        pendingRef.current !== null ||
        uncertainRef.current
      ) {
        return { status: 'ignored' }
      }

      const scope: AbortController = currentScope

      const controller = new AbortController()

      pendingRef.current = controller

      const signal = AbortSignal.any([
        controller.signal,
        scope.signal,
        sessionSignal,
      ])

      function publish(state: MutationState<TOutput>) {
        if (
          !signal.aborted &&
          scopeRef.current === scope
        ) {
          setSnapshot({
            scope,
            sessionVersion,
            sessionSignal,
            state,
          })
        }
      }

      publish({ status: 'pending' })

      try {
        signal.throwIfAborted()

        const data = await mutationRef.current(
          input,
          signal,
        )

        signal.throwIfAborted()

        publish({
          status: 'success',
          data,
        })

        return {
          status: 'success',
          data,
        }
      } catch (error) {
        if (
          signal.aborted ||
          scopeRef.current !== scope
        ) {
          return { status: 'aborted' }
        }

        const normalised = toFeatureError(error)

        const outcomeUncertain =
          isAbortError(error) ||
          isMutationOutcomeUncertain(normalised)

        uncertainRef.current = outcomeUncertain

        const result = {
          status: 'error' as const,
          error: normalised,
          outcomeUncertain,
        }

        publish(result)

        return result
      } finally {
        if (pendingRef.current === controller) {
          pendingRef.current = null
        }
      }
    },
    [
  isAuthenticated,
  sessionVersion,
  sessionSignal,
],
  )

  const reset = useCallback(() => {
    if (
      pendingRef.current !== null ||
      uncertainRef.current
    ) {
      return false
    }

    setSnapshot(null)

    return true
  }, [])

  // Call only after authoritative backend reconciliation
  // establishes that another submission is appropriate.

  const acknowledgeReconciliation = useCallback(() => {
    if (pendingRef.current !== null) {
      return false
    }

    uncertainRef.current = false
    setSnapshot(null)

    return true
  }, [])

  const state: MutationState<TOutput> =
  isAuthenticated &&
  !sessionSignal.aborted &&
  snapshot !== null &&
  snapshot.sessionVersion === sessionVersion &&
  snapshot.sessionSignal === sessionSignal &&
  !snapshot.scope.signal.aborted
    ? snapshot.state
    : { status: 'idle' }

  return {
    state,
    execute,
    reset,
    acknowledgeReconciliation,
  }
}
