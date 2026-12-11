import test from 'node:test'
import assert from 'node:assert/strict'
import { loadModule } from './loadModule.mjs'

const {
  parseUtcTimestamp,
  createServerClockSnapshot,
  estimateServerTime,
  getRemainingSeconds,
  formatCountdown,
  formatUtcForDisplay,
} = await loadModule('/src/utils/time.ts')

const serverTime = '2026-11-27T10:00:00Z'
const expiresAt = '2026-11-27T10:10:00Z'

test('Accepts a valid UTC timestamp', () => {
  assert.equal(
    parseUtcTimestamp(serverTime),
    Date.parse(serverTime),
  )
})

test('Accepts a valid leap-year date', () => {
  assert.equal(
    parseUtcTimestamp('2028-02-29T10:00:00Z'),
    Date.parse('2028-02-29T10:00:00Z'),
  )
})

for (const value of [
  '',
  '2026-02-29T10:00:00Z',
  '2026-02-30T10:00:00Z',
  '2026-13-01T10:00:00Z',
  '2026-11-27T24:00:00Z',
  '2026-11-27T10:60:00Z',
  '2026-11-27T10:00:60Z',
  '2026-11-27T10:00:00',
  '2026-11-27T10:00:00.000Z',
  '2026-11-27T10:00:00+00:00',
  '0000-01-01T00:00:00Z',
]) {
  test(`Rejects invalid timestamp ${value}`, () => {
    assert.throws(() => parseUtcTimestamp(value))
  })
}

test('Creates a server clock snapshot', () => {
  assert.deepEqual(
    createServerClockSnapshot(serverTime, 1000),
    {
      serverTimeMs: Date.parse(serverTime),
      observedAtMs: 1000,
    },
  )
})

test('Estimates elapsed server time', () => {
  const snapshot = createServerClockSnapshot(serverTime, 1000)

  assert.equal(
    estimateServerTime(snapshot, 6000),
    Date.parse(serverTime) + 5000,
  )
})

test('Does not apply negative elapsed time', () => {
  const snapshot = createServerClockSnapshot(serverTime, 1000)

  assert.equal(
    estimateServerTime(snapshot, 500),
    Date.parse(serverTime),
  )
})

test('Calculates initial countdown', () => {
  const snapshot = createServerClockSnapshot(serverTime, 1000)

  assert.equal(getRemainingSeconds(expiresAt, snapshot, 1000), 600)
})

test('Calculates countdown after five minutes', () => {
  const snapshot = createServerClockSnapshot(serverTime, 1000)

  assert.equal(getRemainingSeconds(expiresAt, snapshot, 301000), 300)
})

test('Countdown reaches zero at expiry', () => {
  const snapshot = createServerClockSnapshot(serverTime, 1000)

  assert.equal(getRemainingSeconds(expiresAt, snapshot, 601000), 0)
})

test('Countdown never becomes negative', () => {
  const snapshot = createServerClockSnapshot(serverTime, 1000)

  assert.equal(getRemainingSeconds(expiresAt, snapshot, 701000), 0)
})

test('Rounds partial remaining seconds upward', () => {
  const snapshot = createServerClockSnapshot(serverTime, 1000)

  assert.equal(getRemainingSeconds(expiresAt, snapshot, 600500), 1)
})

test('Formats countdown values', () => {
  assert.equal(formatCountdown(600), '10:00')
  assert.equal(formatCountdown(305), '05:05')
  assert.equal(formatCountdown(59), '00:59')
  assert.equal(formatCountdown(0), '00:00')
  assert.equal(formatCountdown(-1), '00:00')
})

test('Rejects nonfinite countdowns', () => {
  assert.throws(() => formatCountdown(NaN))
  assert.throws(() => formatCountdown(Infinity))
})

test('Formats valid timestamps for display', () => {
  assert.equal(typeof formatUtcForDisplay(serverTime), 'string')
})

test('Formats cancellation timestamps in explicit UTC with seconds', () => {
  const value = '2026-12-10T16:35:29Z'

  const expected = new Intl.DateTimeFormat('en-GB', {
    dateStyle: 'medium',
    timeStyle: 'medium',
    timeZone: 'UTC',
  }).format(new Date(value))

  const actual = formatUtcForDisplay(value, 'en-GB', 'UTC')

  assert.equal(actual, expected)
  assert.match(actual, /16:35:29/)
  assert.notEqual(actual, value)
})

test('Preserves existing default timestamp display behaviour', () => {
  const value = '2026-12-10T16:35:29Z'

  const expected = new Intl.DateTimeFormat('en-GB', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))

  assert.equal(formatUtcForDisplay(value), expected)
})

test('Explicit UTC formatting preserves the correct calendar date', () => {
  const value = '2026-12-10T23:59:59Z'
  const actual = formatUtcForDisplay(value, 'en-GB', 'UTC')

  assert.match(actual, /10 Dec 2026/)
  assert.match(actual, /23:59:59/)
})

test('Explicit UTC formatting rejects invalid timestamps', () => {
  assert.throws(() =>
    formatUtcForDisplay('invalid', 'en-GB', 'UTC')
  )
})
