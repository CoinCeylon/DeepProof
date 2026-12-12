import {
  useState,
} from 'react'

import {
  ChevronDown,
  ChevronUp,
  UserRound,
} from 'lucide-react'

import { useAuth } from '../../hooks/useAuth'

import {
  DemoIdentitySwitcher,
} from './DemoIdentitySwitcher'

import { GlobalDemoClock } from './GlobalDemoClock'

import './globalDemoControls.css'

/**
 * Demonstration-only global session controls.
 *
 * Authentication remains exclusively owned
 * by the shared AuthProvider.
 */
interface GlobalDemoControlsProps {
  identityRevision: number
  onClockChanged: (now: string) => void
  onClockUncertain: () => void
}

export function GlobalDemoControls({
  identityRevision,
  onClockChanged,
  onClockUncertain,
}: GlobalDemoControlsProps) {
  const {
    identity,
    isAuthenticated,
    sessionSignal,
  } = useAuth()

  const [expanded, setExpanded] =
    useState(false)

  const [opened, setOpened] = useState(false)

  if (
    !isAuthenticated ||
    !identity ||
    identity.simulated !== true ||
    sessionSignal.aborted
  ) {
    return null
  }

  return (
    <section
      className="dp-global-demo"
      aria-label="Global demonstration controls"
    >
      <button
        type="button"
        className="dp-global-demo-toggle"
        aria-expanded={expanded}
        aria-controls="dp-global-demo-content"
        onClick={() => {
          setOpened(true)
          setExpanded(previous => !previous)
        }}
      >
        <UserRound
          size={18}
          aria-hidden="true"
        />

        <span>Demo session controls</span>

        <span className="dp-global-demo-label">
          Simulated
        </span>

        {expanded ? (
          <ChevronUp
            size={18}
            aria-hidden="true"
          />
        ) : (
          <ChevronDown
            size={18}
            aria-hidden="true"
          />
        )}
      </button>

      <div
        id="dp-global-demo-content"
        hidden={!expanded}
      >
        {opened && (
          <>
            <DemoIdentitySwitcher refreshKey={identityRevision} />

            <GlobalDemoClock
              onClockChanged={onClockChanged}
              onClockUncertain={onClockUncertain}
            />
          </>
        )}
      </div>
    </section>
  )
}
