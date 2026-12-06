import { parseUtcTimestamp } from '../../utils/time'

import type {
  CorroborationRequest,
  SubmissionState,
} from './CorroborationScreens'

export function parseCorroborationExpiry(
  expiresAt: string,
): number {
  try {
    return parseUtcTimestamp(expiresAt)
  } catch {
    return Number.NaN
  }
}

export function remainingSeconds(
  expiresAt: string,
  now: number,
): number {
  const expiry = parseCorroborationExpiry(expiresAt)

  if (!Number.isFinite(expiry) || !Number.isFinite(now)) {
    return 0
  }

  return Math.max(0, Math.ceil((expiry - now) / 1000))
}

export function formatRemaining(seconds: number): string {
  const safe = Number.isFinite(seconds)
    ? Math.max(0, Math.floor(seconds))
    : 0

  const minutes = Math.floor(safe / 60)
  const remainder = safe % 60

  return `${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`
}

export function canSubmitCorroboration(
  request: CorroborationRequest,
  now: number,
  state: SubmissionState,
): boolean {
  return (
    request.eligible &&
    request.status === 'pending' &&
    remainingSeconds(request.expiresAt, now) > 0 &&
    state === 'idle'
  )
}
