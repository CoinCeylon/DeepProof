import './foundationTheme.css'
import {
  useEffect,
  useId,
  useRef,
  useState,
} from 'react'

import {
  UserRound,
  ArrowLeftRight,
  LogOut,
  RefreshCw,
  TriangleAlert,
} from 'lucide-react'

import { useAuth } from '../../hooks/useAuth'

import {
  ApiError,
} from '../../services/apiClient'

import type {
  ApiClient,
} from '../../services/apiClient'

import {
  createFoundationService,
} from '../../services/foundationApi'

import type {
  AuthIdentity,
  SessionSelection,
} from '../../types/auth'

import type {
  IdentityChoice,
} from '../../types/foundation'

import './foundation.css'

interface DemoIdentitySwitcherProps {
  refreshKey?: number
}

type ChoicesState =
  | { kind: 'loading' }
  | { kind: 'ready'; choices: IdentityChoice[] }
  | { kind: 'error'; message: string }

interface IdentityChoicesProps {
  client: ApiClient
  identity: AuthIdentity | null
  sessionSignal: AbortSignal
  locked: boolean
  onSelect: (selection: SessionSelection) => void
  onSignOut: () => void
  onRefresh: () => void
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.info.message
  }

  return 'Unable to complete the demo identity operation.'
}

function isAbortError(error: unknown): boolean {
  return (
    error instanceof DOMException &&
    error.name === 'AbortError'
  )
}

/**
 * Loads identity choices within the current
 * shared authentication scope.
 */
function IdentityChoices({
  client,
  identity,
  sessionSignal,
  locked,
  onSelect,
  onSignOut,
  onRefresh,
}: IdentityChoicesProps) {
  const selectId = useId()

  const [state, setState] =
    useState<ChoicesState>({
      kind: 'loading',
    })

  const [selectedDevice, setSelectedDevice] =
    useState('')

  useEffect(() => {
    const controller = new AbortController()

    const signal = AbortSignal.any([
      controller.signal,
      sessionSignal,
    ])

    const service = createFoundationService(client)

    void service.getIdentities(signal)
      .then(result => {
        if (!signal.aborted) {
          setState({
            kind: 'ready',
            choices: result.identities,
          })
        }
      })
      .catch((error: unknown) => {
        if (
          !signal.aborted &&
          !isAbortError(error)
        ) {
          setState({
            kind: 'error',
            message: errorMessage(error),
          })
        }
      })

    return () => {
      controller.abort()
    }
  }, [client, sessionSignal])

  const choices =
    state.kind === 'ready'
      ? state.choices
      : []

  const currentChoice = choices.find(
    choice =>
      choice.userId === identity?.userId &&
      choice.deviceId === identity?.deviceId,
  )

  const selectedChoice =
    choices.find(
      choice =>
        choice.deviceId === selectedDevice,
    ) ??
    currentChoice ??
    choices[0]

  function submitSelection() {
    if (!selectedChoice || locked) {
      return
    }

    onSelect({
      userId: selectedChoice.userId,
      deviceId: selectedChoice.deviceId,
    })
  }

  return (
    <>
      <div>
        <h2>
          <UserRound
            className="dp-inline-icon"
            aria-hidden="true"
          />
          Current identity
        </h2>

        <p>
          {identity
            ? currentChoice
              ? `${currentChoice.fullName} - ${currentChoice.deviceName}`
              : 'Authenticated demo session'
            : 'Select a user and registered device.'}
        </p>
      </div>

      {state.kind === 'loading' && (
        <p role="status">
          Loading registered demo identities...
        </p>
      )}

      {state.kind === 'error' && (
        <p className="dp-alert dp-error" role="alert">
          {state.message}
        </p>
      )}

      <label htmlFor={selectId}>
        User and device
      </label>

      <div className="dp-actions">
        <select
          id={selectId}
          value={selectedChoice?.deviceId ?? ''}
          onChange={event =>
            setSelectedDevice(event.target.value)
          }
          disabled={
            locked ||
            state.kind !== 'ready' ||
            choices.length === 0
          }
        >
          {choices.length === 0 && (
            <option value="">
              No available identities
            </option>
          )}

          {choices.map(choice => (
            <option
              key={choice.deviceId}
              value={choice.deviceId}
            >
              {choice.fullName} - {choice.deviceName}
            </option>
          ))}
        </select>

        <button
          type="button"
          disabled={
            locked ||
            state.kind !== 'ready' ||
            !selectedChoice
          }
          onClick={submitSelection}
        >
          <ArrowLeftRight
            className="dp-inline-icon"
            aria-hidden="true"
          />

          {identity
            ? 'Switch identity'
            : 'Start session'}
        </button>

        {identity && (
          <button
            type="button"
            className="dp-secondary"
            disabled={locked}
            onClick={onSignOut}
          >
            <LogOut
              className="dp-inline-icon"
              aria-hidden="true"
            />

            Log out
          </button>
        )}

        <button
          type="button"
          className="dp-secondary"
          disabled={locked}
          onClick={onRefresh}
        >
          <RefreshCw
            className="dp-inline-icon"
            aria-hidden="true"
          />

          Refresh identities
        </button>
      </div>
    </>
  )
}

/**
 * Person 1 identity switcher.
 *
 * The shared AuthProvider exclusively owns
 * tokens, session changes and sign-out.
 */
export function DemoIdentitySwitcher({
  refreshKey = 0,
}: DemoIdentitySwitcherProps) {
  const {
    identity,
    status,
    sessionVersion,
    sessionSignal,
    apiClient,
    selectIdentity,
    signOut,
  } = useAuth()

  const [revision, setRevision] = useState(0)

  const [busy, setBusy] = useState(false)

  const [error, setError] = useState('')

  const operationLock = useRef(false)

  const transitioning =
    status === 'switching' ||
    status === 'signing-out'

  const locked = busy || transitioning

  async function performOperation(
    operation: () => Promise<void>,
  ) {
    if (operationLock.current) {
      return
    }

    operationLock.current = true

    setBusy(true)
    setError('')

    try {
      await operation()
    } catch (failure) {
      if (!isAbortError(failure)) {
        setError(errorMessage(failure))
      }
    } finally {
      operationLock.current = false

      setBusy(false)

      setRevision(previous => previous + 1)
    }
  }

  function handleSelection(
    selection: SessionSelection,
  ) {
    if (locked) {
      return
    }

    void performOperation(
      () => selectIdentity(selection),
    )
  }

  function handleSignOut() {
    if (locked) {
      return
    }

    void performOperation(signOut)
  }

  function refresh() {
    setError('')

    setRevision(previous => previous + 1)
  }

  return (
    <section
      className="dp-foundation"
      aria-label="Demo identity controls"
    >
      <div className="dp-card dp-session">
        {error && (
          <p
            className="dp-alert dp-error"
            role="alert"
          >
            <TriangleAlert
              className="dp-inline-icon"
              aria-hidden="true"
            />

            {error}
          </p>
        )}

        {transitioning ? (
          <p role="status">
            {status === 'switching'
              ? 'Switching demo identity...'
              : 'Signing out...'}
          </p>
        ) : (
          <IdentityChoices
            key={`${sessionVersion}:${refreshKey}:${revision}`}
            client={apiClient}
            identity={identity}
            sessionSignal={sessionSignal}
            locked={locked}
            onSelect={handleSelection}
            onSignOut={handleSignOut}
            onRefresh={refresh}
          />
        )}

        <small>
          Simulated identity selection, not
          production authentication or proof
          of device possession.
        </small>
      </div>
    </section>
  )
}
