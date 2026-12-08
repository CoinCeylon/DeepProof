import {
  useEffect,
  useRef,
  useState,
} from 'react'

import {
  Clock,
  FastForward,
  RefreshCw,
} from 'lucide-react'

import { useAuth } from '../../hooks/useAuth'

import { ApiError } from '../../services/apiClient'

import {
  createFoundationService,
} from '../../services/foundationApi'

import type {
  AdvanceMinutes,
} from '../../types/foundation'

import type {
  AuthIdentity,
} from '../../types/auth'

interface ClockSnapshot {
  now: string
  canAdvanceTime: boolean
}

type ClockState =
  | { kind: 'loading' }
  | { kind: 'ready'; snapshot: ClockSnapshot }
  | { kind: 'error'; message: string }

interface ClockProps {
  onClockChanged?: ((now: string) => void) | undefined
  onClockUncertain?: (() => void) | undefined
}

interface SessionClockProps extends ClockProps {
  identity: AuthIdentity
}

function explain(error: unknown): string {
  if (error instanceof ApiError) {
    return error.info.message
  }

  return 'Unable to complete the demo clock operation.'
}

function SessionClock({
  identity,
  onClockChanged,
  onClockUncertain,
}: SessionClockProps) {
  const {
    apiClient,
    sessionSignal,
  } = useAuth()

  const [state, setState] = useState<ClockState>({
    kind: 'loading',
  })

  const [revision, setRevision] = useState(0)

  const [busy, setBusy] = useState(false)

  const [error, setError] = useState('')

  const [message, setMessage] = useState('')

  const mutationRef =
    useRef<AbortController | null>(null)

  useEffect(() => {
    return () => {
      mutationRef.current?.abort()
      mutationRef.current = null
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()

    const signal = AbortSignal.any([
      controller.signal,
      sessionSignal,
    ])

    const service =
      createFoundationService(apiClient)

    async function load() {
      try {
        const [circle, time] = await Promise.all([
          service.getCircle(identity, signal),
          service.getTime(signal),
        ])

        if (!signal.aborted) {
          setState({
            kind: 'ready',
            snapshot: {
              now: time.now,
              canAdvanceTime: circle.canAdvanceTime,
            },
          })
        }
      } catch (failure) {
        if (!signal.aborted) {
          setState({
            kind: 'error',
            message: explain(failure),
          })
        }
      }
    }

    void load()

    return () => {
      controller.abort()
    }
  }, [
    apiClient,
    identity,
    sessionSignal,
    revision,
  ])

  function reload() {
    setState({ kind: 'loading' })
    setRevision(previous => previous + 1)
  }

  function refresh() {
    if (busy || mutationRef.current) {
      return
    }

    setError('')
    setMessage('')
    reload()
  }

  async function advance(minutes: AdvanceMinutes) {
    if (
      busy ||
      mutationRef.current ||
      sessionSignal.aborted ||
      state.kind !== 'ready' ||
      !state.snapshot.canAdvanceTime
    ) {
      return
    }

    const controller = new AbortController()

    mutationRef.current = controller

    const signal = AbortSignal.any([
      controller.signal,
      sessionSignal,
    ])

    setBusy(true)
    setError('')
    setMessage('')

    try {
      const service =
        createFoundationService(apiClient)

      const result = await service.advanceTime(
        minutes,
        signal,
      )

      signal.throwIfAborted()

      setMessage(
        `Demo clock advanced by ${minutes} minute(s).`,
      )

      reload()

      onClockChanged?.(result.now)

    } catch (failure) {
      if (!signal.aborted) {
        setError(explain(failure))

        // Do not repeat an uncertain mutation.
        // Reload authoritative records instead.
        reload()
        onClockUncertain?.()
      }
    } finally {
      if (mutationRef.current === controller) {
        mutationRef.current = null
      }

      if (!signal.aborted) {
        setBusy(false)
      }
    }
  }

  return (
    <section
      className="dp-global-clock"
      aria-label="Global demonstration clock"
    >
      <div className="dp-global-clock-heading">
        <h2>
          <Clock size={18} aria-hidden="true" />
          Prototype clock
        </h2>

        <button
          type="button"
          className="dp-global-clock-button"
          disabled={
            busy || state.kind === 'loading'
          }
          onClick={refresh}
          aria-label="Refresh demo clock"
        >
          <RefreshCw size={16} aria-hidden="true" />
        </button>
      </div>

      {error && (
        <p role="alert">{error}</p>
      )}

      {message && (
        <p role="status">{message}</p>
      )}

      {state.kind === 'loading' && (
        <p role="status">
          Loading demo clock...
        </p>
      )}

      {state.kind === 'error' && (
        <p role="alert">{state.message}</p>
      )}

      {state.kind === 'ready' && (
        <>
          <time dateTime={state.snapshot.now}>
            {state.snapshot.now
              .replace('T', ' ')
              .replace('Z', ' UTC')}
          </time>

          <p className="dp-global-clock-note">
            Simulated application time.
          </p>

          {state.snapshot.canAdvanceTime ? (
            <div className="dp-global-clock-actions">
              {([1, 5, 10] as const).map(minutes => (
                <button
                  key={minutes}
                  type="button"
                  className="dp-global-clock-button"
                  disabled={busy}
                  onClick={() => void advance(minutes)}
                >
                  <FastForward
                    size={16}
                    aria-hidden="true"
                  />
                  Skip {minutes} min
                </button>
              ))}
            </div>
          ) : (
            <p className="dp-global-clock-note">
              Only the circle administrator can
              advance simulated time.
            </p>
          )}
        </>
      )}
    </section>
  )
}

export function GlobalDemoClock({
  onClockChanged,
  onClockUncertain,
}: ClockProps) {
  const {
    identity,
    isAuthenticated,
    sessionSignal,
    sessionVersion,
  } = useAuth()

  if (
    !isAuthenticated ||
    !identity ||
    identity.simulated !== true ||
    sessionSignal.aborted
  ) {
    return null
  }

  return (
    <SessionClock
      key={sessionVersion}
      identity={identity}
      onClockChanged={onClockChanged}
      onClockUncertain={onClockUncertain}
    />
  )
}
