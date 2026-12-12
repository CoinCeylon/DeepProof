export function parseUtcTimestamp(value: string): number {
  if (
    !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(value) ||
    value.startsWith('0000-')
  ) {
    throw new Error('Invalid UTC timestamp.')
  }

  const milliseconds = Date.parse(value)

  if (!Number.isFinite(milliseconds)) {
    throw new Error('Invalid UTC timestamp.')
  }

  const normalised = new Date(milliseconds)
    .toISOString()
    .replace('.000Z', 'Z')

  if (normalised !== value) {
    throw new Error('Invalid calendar timestamp.')
  }

  return milliseconds
}

export interface ServerClockSnapshot {
  readonly serverTimeMs: number
  readonly observedAtMs: number
}

export function createServerClockSnapshot(
  serverTime: string,
  observedAtMs: number = performance.now(),
): ServerClockSnapshot {
  return {
    serverTimeMs: parseUtcTimestamp(serverTime),
    observedAtMs,
  }
}

export function estimateServerTime(
  snapshot: ServerClockSnapshot,
  currentTimeMs: number = performance.now(),
): number {
  return snapshot.serverTimeMs +
    Math.max(0, currentTimeMs - snapshot.observedAtMs)
}

export function getRemainingSeconds(
  expiresAt: string,
  snapshot: ServerClockSnapshot,
  currentTimeMs: number = performance.now(),
): number {
  const expiry = parseUtcTimestamp(expiresAt)

  return Math.max(
    0,
    Math.ceil(
      (expiry - estimateServerTime(
        snapshot,
        currentTimeMs,
      )) / 1000,
    ),
  )
}

export function formatCountdown(seconds: number): string {
  if (!Number.isFinite(seconds)) {
    throw new Error('Invalid countdown.')
  }

  const remaining = Math.max(0, Math.floor(seconds))

  const minutes = Math.floor(remaining / 60)

  const remainder = remaining % 60

  return `${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`
}

export function formatUtcForDisplay(
  value: string,
  locale = 'en-GB',
  timeZone?: string,
): string {
  return new Intl.DateTimeFormat(locale, {
    dateStyle: 'medium',
    timeStyle: timeZone === 'UTC' ? 'medium' : 'short',
    ...(timeZone === undefined ? {} : { timeZone }),
  }).format(parseUtcTimestamp(value))
}
