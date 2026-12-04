import {
  useEffect,
  useState,
} from 'react'

import {
  formatCountdown,
  getRemainingSeconds,
} from '../utils/time'

import type {
  ServerClockSnapshot,
} from '../utils/time'

interface CountdownReading {
  expiresAt: string
  snapshot: ServerClockSnapshot
  seconds: number
}

export function useServerCountdown(
  expiresAt: string | null,
  snapshot: ServerClockSnapshot | null,
) {
  const [reading, setReading] =
    useState<CountdownReading | null>(null)

  useEffect(() => {
    if (expiresAt === null || snapshot === null) {
      return
    }

    const expiry = expiresAt
    const clock = snapshot

    function tick() {
      setReading({
        expiresAt: expiry,
        snapshot: clock,
        seconds: getRemainingSeconds(expiry, clock),
      })
    }

    tick()

    const interval = window.setInterval(tick, 250)

    document.addEventListener(
      'visibilitychange',
      tick,
    )

    return () => {
      window.clearInterval(interval)

      document.removeEventListener(
        'visibilitychange',
        tick,
      )
    }
  }, [expiresAt, snapshot])

  const remainingSeconds =
    reading !== null &&
    reading.expiresAt === expiresAt &&
    reading.snapshot === snapshot
      ? reading.seconds
      : null

  return {
    remainingSeconds,

    formatted:
      remainingSeconds === null
        ? '--:--'
        : formatCountdown(remainingSeconds),

    reachedZero: remainingSeconds === 0,
  }
}
