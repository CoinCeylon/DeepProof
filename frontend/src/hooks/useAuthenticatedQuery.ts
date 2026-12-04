import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useState,
} from 'react'

import { useAuth } from './useAuth'

import {
  toFeatureError,
} from '../utils/featureErrors'

import type { ApiErrorInfo } from '../types/api'

export type QueryState<T> =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'success'; data: T }
  | { status: 'error'; error: ApiErrorInfo }

interface QuerySnapshot<T> {
  sessionVersion: number
  sessionSignal: AbortSignal
  query: QueryFunction<T>
  revision: number
  state: QueryState<T>
}

type QueryFunction<T> = (
  signal: AbortSignal,
) => Promise<T>

export function useAuthenticatedQuery<T>(
  query: QueryFunction<T>,
  enabled = true,
) {
  const {
    isAuthenticated,
    sessionVersion,
    sessionSignal,
  } = useAuth()

  const [revision, setRevision] = useState(0)

  const [snapshot, setSnapshot] =
    useState<QuerySnapshot<T> | null>(null)

  const refresh = useCallback(() => {
    setRevision(value => value + 1)
  }, [])

  const active =
    enabled &&
    isAuthenticated &&
    !sessionSignal.aborted

  // Invalidate cached results when the query becomes inactive.
  // Cleanup also prevents reuse after query identity changes.

  useLayoutEffect(() => {
    return () => {
      setSnapshot(null)
    }
  }, [
    active,
    query,
    sessionVersion,
    sessionSignal,
  ])

  useEffect(() => {
    if (!active) {
      return
    }

    const controller = new AbortController()

    const signal = AbortSignal.any([
      controller.signal,
      sessionSignal,
    ])

    function publish(state: QueryState<T>) {
      if (!signal.aborted) {
        setSnapshot({
          sessionVersion,
          sessionSignal,
          query,
          revision,
          state,
        })
      }
    }

    async function execute() {
      try {
        signal.throwIfAborted()

        const data = await query(signal)

        signal.throwIfAborted()

        publish({
          status: 'success',
          data,
        })
      } catch (error) {
        if (signal.aborted) {
          return
        }

        publish({
          status: 'error',
          error: toFeatureError(error),
        })
      }
    }

    void execute()

    return () => {
      controller.abort()
    }
  }, [
    active,
    query,
    revision,
    sessionVersion,
    sessionSignal,
  ])

  let state: QueryState<T> = { status: 'idle' }

  if (active) {
    state =
      snapshot !== null &&
      snapshot.sessionVersion === sessionVersion &&
      snapshot.sessionSignal === sessionSignal &&
      snapshot.query === query &&
      snapshot.revision === revision
        ? snapshot.state
        : { status: 'loading' }
  }

  return {
    state,
    refresh,
  }
}
