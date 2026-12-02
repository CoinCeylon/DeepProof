import './foundationTheme.css'
import {
  useEffect,
  useRef,
  useState,
} from 'react'

import {
  RefreshCw,
  ShieldAlert,
  Clock,
  FastForward,
  TriangleAlert,
} from 'lucide-react'

import { useAuth } from '../../hooks/useAuth'

import { ApiError } from '../../services/apiClient'

import {
  createFoundationService,
} from '../../services/foundationApi'

import type {
  AuthIdentity,
} from '../../types/auth'

import type {
  AdvanceMinutes,
  CircleDevice,
  CircleView,
} from '../../types/foundation'

import {
  CircleManagement,
} from './CircleManagement'

import type {
  CircleTab,
} from './CircleManagement'

import {
  DemoIdentitySwitcher,
} from './DemoIdentitySwitcher'

import './foundation.css'

interface FoundationPanelProps {
  showSessionControls?: boolean
  showClockControls?: boolean
  onClockChanged?: (now: string) => void
  onOpenRules?: () => void
}

interface SessionPanelProps {
  identity: AuthIdentity
  showClockControls: boolean
  onIdentitiesChanged: () => void
  onClockChanged?: ((now: string) => void) | undefined
  onOpenRules?: (() => void) | undefined
}

interface FoundationSnapshot {
  circle: CircleView
  now: string
}

type LoadState =
  | { kind: 'loading' }
  | { kind: 'ready'; snapshot: FoundationSnapshot }
  | { kind: 'error'; message: string }

function explain(error: unknown): string {
  if (error instanceof ApiError) {
    return error.info.message
  }

  return 'Unable to complete the foundation operation.'
}

function formatDate(value: string): string {
  return value
    .replace('T', ' ')
    .replace('Z', ' UTC')
}

function isAbortError(error: unknown): boolean {
  return (
    error instanceof DOMException &&
    error.name === 'AbortError'
  )
}

/**
 * Protected foundation content.
 *
 * The parent replaces this component whenever
 * the shared authentication session changes.
 */
function SessionPanel({
  identity,
  showClockControls,
  onIdentitiesChanged,
  onClockChanged,
  onOpenRules,
}: SessionPanelProps) {
  const {
    apiClient,
    sessionSignal,
    refreshIdentity,
    signOut,
  } = useAuth()

  const [state, setState] = useState<LoadState>({
    kind: 'loading',
  })

  const [revision, setRevision] = useState(0)

  const [tab, setTab] =
    useState<CircleTab>('members')

  const [confirmation, setConfirmation] =
    useState<CircleDevice | null>(null)

  const [busy, setBusy] = useState(false)

  const [error, setError] = useState('')

  const [message, setMessage] = useState('')

  const [showResetHelp, setShowResetHelp] =
    useState(false)

  const mutationRef =
    useRef<AbortController | null>(null)

  // Abort unfinished component operations
  // when this session panel is removed.
  useEffect(() => {
    return () => {
      mutationRef.current?.abort()
      mutationRef.current = null
    }
  }, [])

  // Retrieve authoritative circle and clock records.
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
              circle,
              now: time.now,
            },
          })
        }
      } catch (failure) {
        if (
          signal.aborted ||
          isAbortError(failure)
        ) {
          return
        }

        setState({
          kind: 'error',
          message: explain(failure),
        })

        if (
          failure instanceof ApiError &&
          failure.info.status === 403
        ) {
          try {
            await refreshIdentity()
          } catch {
            // The shared provider handles
            // invalid authentication.
          }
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
    refreshIdentity,
    revision,
  ])

  const snapshot =
    state.kind === 'ready'
      ? state.snapshot
      : null

  const locked =
    busy || state.kind === 'loading'

  function reloadRecords() {
    setConfirmation(null)

    setState({
      kind: 'loading',
    })

    setRevision(previous => previous + 1)
  }

  function refresh() {
    if (locked) {
      return
    }

    setError('')
    setMessage('')

    onIdentitiesChanged()
    reloadRecords()
  }

  /**
   * Prevent duplicate local mutations and
   * reject responses from obsolete sessions.
   */
  async function runMutation(
    operation: (
      signal: AbortSignal,
    ) => Promise<void>,
  ) {
    if (
      mutationRef.current ||
      sessionSignal.aborted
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
      await operation(signal)
    } catch (failure) {
      if (
        !signal.aborted &&
        !isAbortError(failure)
      ) {
        setError(explain(failure))

        // A failed response does not guarantee
        // that the backend mutation failed.
        // Refresh instead of repeating it.
        reloadRecords()
        onIdentitiesChanged()

        try {
          await refreshIdentity()
        } catch {
          // Authentication is owned
          // by the shared provider.
        }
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

  function advanceTime(
    minutes: AdvanceMinutes,
  ) {
    if (
      locked ||
      !snapshot?.circle.canAdvanceTime
    ) {
      return
    }

    void runMutation(async signal => {
      const service =
        createFoundationService(apiClient)

      const result =
        await service.advanceTime(
          minutes,
          signal,
        )

      signal.throwIfAborted()

      setMessage(
        `Demo clock advanced by ${minutes} minute(s).`,
      )

      reloadRecords()

      onClockChanged?.(result.now)
    })
  }

  function requestCompromise(
    device: CircleDevice,
  ) {
    if (
      locked ||
      !snapshot ||
      device.ownerId !== identity.userId ||
      !['ACTIVE', 'SUSPENDED'].includes(
        device.status,
      )
    ) {
      return
    }

    setError('')
    setMessage('')
    setConfirmation(device)
  }

  function reportCompromised() {
    if (
      locked ||
      !snapshot ||
      !confirmation
    ) {
      return
    }

    const device = snapshot.circle.devices.find(
      item =>
        item.deviceId === confirmation.deviceId,
    )

    if (
      !device ||
      device.ownerId !== identity.userId ||
      !['ACTIVE', 'SUSPENDED'].includes(
        device.status,
      )
    ) {
      setConfirmation(null)
      setError('Device is no longer eligible.')
      return
    }

    void runMutation(async signal => {
      const service =
        createFoundationService(apiClient)

      const result =
        await service.reportCompromised(
          device.deviceId,
          identity,
          signal,
        )

      signal.throwIfAborted()

      setConfirmation(null)
      onIdentitiesChanged()

      if (result.sessionInvalidated) {
        // Hide protected records immediately.
        setState({ kind: 'loading' })

        // The backend has confirmed that
        // this session is no longer trusted.
        // Clear it through the shared provider.
        await signOut()
        return
      }

      setMessage(
        result.changed
          ? 'Device reported as compromised. Historical evidence remains subject to historical trust checks.'
          : 'This device was already reported.',
      )

      reloadRecords()
    })
  }

  const mumTablet = snapshot?.circle.devices.find(
    device =>
      device.deviceId === 'device_mum_02' &&
      device.ownerId === 'mum',
  )

  const canReportMumTablet =
    identity.userId === 'mum' &&
    mumTablet !== undefined &&
    ['ACTIVE', 'SUSPENDED'].includes(
      mumTablet.status,
    )

  return (
    <>
      <header className="dp-heading">
        <div>
          <p className="dp-eyebrow">
            TRUSTED CIRCLE
          </p>

          <h1>Circle Management</h1>

          <p>
            View your trusted circle and
            registered devices.
          </p>
        </div>

        <button
          type="button"
          className="dp-secondary"
          disabled={locked}
          onClick={refresh}
        >
          <RefreshCw
            className="dp-inline-icon"
            aria-hidden="true"
          />

          Refresh
        </button>
      </header>

      {error && (
        <p className="dp-alert dp-error" role="alert">
          {error}
        </p>
      )}

      {message && (
        <p className="dp-alert" role="status">
          {message}
        </p>
      )}

      {state.kind === 'loading' && (
        <p role="status">
          Loading authoritative records...
        </p>
      )}

      {state.kind === 'error' && (
        <p className="dp-alert dp-error" role="alert">
          <TriangleAlert
            className="dp-inline-icon"
            aria-hidden="true"
          />

          {state.message}
        </p>
      )}

      {snapshot && (
        <>
          {showClockControls && (
            <section className="dp-card dp-time">
              <div>
                <h2>
                  <Clock
                    className="dp-inline-icon"
                    aria-hidden="true"
                  />

                  Prototype clock
                </h2>

                <p>
                  {formatDate(snapshot.now)}
                </p>

                <small>
                  Simulated application time
                  (UTC).
                </small>
              </div>

              <div className="dp-actions">
                {snapshot.circle.canAdvanceTime ? (
                  <>
                    {([1, 5, 10] as const).map(
                      minutes => (
                        <button
                          key={minutes}
                          type="button"
                          disabled={locked}
                          onClick={() =>
                            advanceTime(minutes)
                          }
                        >
                          <FastForward
                            className="dp-inline-icon"
                            aria-hidden="true"
                          />

                          Skip {minutes} min
                        </button>
                      ),
                    )}

                    <button
                      type="button"
                      className="dp-secondary"
                      disabled={locked}
                      aria-expanded={showResetHelp}
                      onClick={() =>
                        setShowResetHelp(
                          previous => !previous,
                        )
                      }
                    >
                      Reset clock
                    </button>
                  </>
                ) : (
                  <span className="dp-muted">
                    Only circle admin can
                    advance time.
                  </span>
                )}
              </div>

              {snapshot.circle.canAdvanceTime &&
                showResetHelp && (
                  <div className="dp-reset-help">
                    <strong>
                      Safe offline demo reset
                    </strong>

                    <p>
                      Stop all demo backend
                      processes before resetting
                      the local demonstration
                      database.
                    </p>

                    <code>
                      python -m app.demo_reset --confirm
                    </code>

                    <p>
                      Run this only in the
                      configured demo environment.
                      The reset creates a backup
                      and preserves simulated
                      signing keys by default.
                      Existing blockchain records
                      are not deleted.
                    </p>
                  </div>
                )}
            </section>
          )}

          {showClockControls && (
            <section className="dp-card">
              <h2>
                <ShieldAlert
                  className="dp-inline-icon"
                  aria-hidden="true"
                />

                Demo device controls
              </h2>

              <p className="dp-muted">
                Simulate a compromised
                registered device.
              </p>

              {canReportMumTablet && mumTablet ? (
                <button
                  type="button"
                  className="dp-report-button"
                  disabled={locked}
                  onClick={() =>
                    requestCompromise(mumTablet)
                  }
                >
                  Compromise Mum's tablet
                </button>
              ) : (
                <p className="dp-muted">
                  {mumTablet?.status === 'COMPROMISED'
                    ? "Mum's tablet has already been reported."
                    : "Select Mum's trusted identity to report her tablet."}
                </p>
              )}
            </section>
          )}

          {confirmation && (
            <section
              className="dp-card"
              aria-label="Confirm device compromise"
              ref={element => {
                element?.scrollIntoView?.({
                  behavior: 'auto',
                  block: 'center',
                })
              }}
            >
              <h2>
                Report this device
                as compromised?
              </h2>

              <p>
                <strong>
                  {confirmation.deviceName}
                </strong>
                {' - '}
                {confirmation.ownerName}
              </p>

              <p>
                This device will no longer be
                trusted for future verification
                responses. Previously recorded
                evidence remains subject to
                historical trust checks.
              </p>

              {confirmation.deviceId ===
                identity.deviceId && (
                  <p className="dp-error">
                    Reporting your current device
                    will invalidate your session.
                    You will need another trusted
                    device.
                  </p>
                )}

              <div className="dp-actions">
                <button
                  type="button"
                  className="dp-secondary"
                  disabled={busy}
                  onClick={() =>
                    setConfirmation(null)
                  }
                >
                  Cancel
                </button>

                <button
                  type="button"
                  className="dp-danger"
                  disabled={busy}
                  onClick={reportCompromised}
                >
                  {busy
                    ? 'Reporting...'
                    : 'Confirm report'}
                </button>
              </div>
            </section>
          )}

          <CircleManagement
            view={snapshot.circle}
            tab={tab}
            onTabChange={setTab}
            locked={locked}
            onReportDevice={requestCompromise}
            {...(
              onOpenRules
                ? { onOpenRules }
                : {}
            )}
          />
        </>
      )}
    </>
  )
}

/**
 * Shared foundation entry point.
 *
 * The AuthProvider remains the sole owner
 * of authentication and session state.
 */
export function FoundationPanel({
  showSessionControls = true,
  showClockControls = true,
  onClockChanged,
  onOpenRules,
}: FoundationPanelProps) {
  const {
    identity,
    isAuthenticated,
    sessionVersion,
  } = useAuth()

  const [identityRevision, setIdentityRevision] =
    useState(0)

  function refreshIdentities() {
    setIdentityRevision(
      previous => previous + 1,
    )
  }

  return (
    <>
      {showSessionControls && (
        <DemoIdentitySwitcher
          refreshKey={identityRevision}
        />
      )}

      <section
        className="dp-foundation"
        aria-label="DeepProof circle and devices"
      >
        {isAuthenticated && identity ? (
          <SessionPanel
            key={sessionVersion}
            identity={identity}
            showClockControls={showClockControls}
            onIdentitiesChanged={refreshIdentities}
            onClockChanged={onClockChanged}
            onOpenRules={onOpenRules}
          />
        ) : (
          <section className="dp-card">
            <h1>Circle Management</h1>

            <p>
              Select a trusted demo identity
              to access circle and device
              records.
            </p>
          </section>
        )}
      </section>
    </>
  )
}
