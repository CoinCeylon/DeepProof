import { Clock3 } from 'lucide-react'

import { useServerCountdown } from '../../hooks/useServerCountdown'
import type { ServerClockSnapshot } from '../../utils/time'

interface RequestCountdownProps {
  issuedAt: string
  expiresAt: string
  clock: ServerClockSnapshot
}

export function RequestCountdown({
  issuedAt,
  expiresAt,
  clock,
}: RequestCountdownProps) {
  const countdown = useServerCountdown(expiresAt, clock)

  const duration =
    (Date.parse(expiresAt) - Date.parse(issuedAt)) / 1000

  const progress =
    duration > 0 && countdown.remainingSeconds !== null
      ? Math.max(0, Math.min(
          100,
          countdown.remainingSeconds / duration * 100,
        ))
      : 0

  return (
    <section className="dp-request-detail-panel dp-request-countdown">
      <div className="dp-countdown-content">
        <div className="dp-countdown-icon">
          <Clock3 size={24} aria-hidden="true" />
        </div>

        <div className="dp-countdown-description">
          <h2>
            {countdown.reachedZero
              ? 'Awaiting status update'
              : 'Awaiting Verification'}
          </h2>
          <p>Time remaining to respond</p>
        </div>

        <div
          className="dp-countdown-value"
          role="timer"
          aria-label="Time remaining"
        >
          {countdown.formatted}
        </div>
      </div>

      <div className="dp-countdown-progress" aria-hidden="true">
        <div style={{ width: `${progress}%` }} />
      </div>

      {countdown.reachedZero && (
        <p className="dp-verification-note">
          Refresh to retrieve the authoritative status.
        </p>
      )}
    </section>
  )
}
