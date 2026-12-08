import test from 'node:test'
import assert from 'node:assert/strict'
import { loadModule } from './loadModule.mjs'

const {
  remainingSeconds,
  formatRemaining,
  canSubmitCorroboration,
} = await loadModule(
  '/src/components/corroboration/corroborationUtils.ts',
)

const expiresAt = '2026-12-05T10:19:30Z'
const expiry = Date.parse(expiresAt)
const now = Date.parse('2026-12-05T10:15:00Z')

const request = {
  eligible: true,
  status: 'pending',
  expiresAt,
}

test('Calculates the initial remaining time', () => {
  assert.equal(remainingSeconds(expiresAt, now), 270)
})

test('Rounds partial remaining seconds upward', () => {
  assert.equal(remainingSeconds(expiresAt, expiry - 1), 1)
})

test('Returns zero at exact expiry', () => {
  assert.equal(remainingSeconds(expiresAt, expiry), 0)
})

test('Clamps expired requests to zero', () => {
  assert.equal(remainingSeconds(expiresAt, expiry + 1000), 0)
})

for (const value of ['', 'invalid']) {
  test(`Rejects unusable expiry ${JSON.stringify(value)}`, () => {
    assert.equal(remainingSeconds(value, now), 0)
  })
}

for (const value of [NaN, Infinity, -Infinity]) {
  test(`Rejects nonfinite current time ${value}`, () => {
    assert.equal(remainingSeconds(expiresAt, value), 0)
  })
}

for (const [input, expected] of [
  [270, '04:30'],
  [305, '05:05'],
  [60, '01:00'],
  [59, '00:59'],
  [1, '00:01'],
  [0, '00:00'],
  [-1, '00:00'],
  [59.9, '00:59'],
  [NaN, '00:00'],
  [Infinity, '00:00'],
  [-Infinity, '00:00'],
]) {
  test(`Formats remaining time ${input}`, () => {
    assert.equal(formatRemaining(input), expected)
  })
}

test('Permits eligible pending idle submission', () => {
  assert.equal(
    canSubmitCorroboration(request, now, 'idle'),
    true,
  )
})

test('Permits submission immediately before expiry', () => {
  assert.equal(
    canSubmitCorroboration(request, expiry - 1, 'idle'),
    true,
  )
})

test('Refuses ineligible submission', () => {
  assert.equal(
    canSubmitCorroboration(
      { ...request, eligible: false },
      now,
      'idle',
    ),
    false,
  )
})

for (const status of ['completed', 'unavailable']) {
  test(`Refuses submission for ${status} request`, () => {
    assert.equal(
      canSubmitCorroboration(
        { ...request, status },
        now,
        'idle',
      ),
      false,
    )
  })
}

for (const state of [
  'processing',
  'accepted',
  'rejected',
  'uncertain',
]) {
  test(`Refuses submission in ${state} state`, () => {
    assert.equal(
      canSubmitCorroboration(request, now, state),
      false,
    )
  })
}

test('Refuses submission at exact expiry', () => {
  assert.equal(
    canSubmitCorroboration(request, expiry, 'idle'),
    false,
  )
})

test('Refuses submission after expiry', () => {
  assert.equal(
    canSubmitCorroboration(request, expiry + 1, 'idle'),
    false,
  )
})

test('Refuses submission with unusable expiry', () => {
  assert.equal(
    canSubmitCorroboration(
      { ...request, expiresAt: 'invalid' },
      now,
      'idle',
    ),
    false,
  )
})

test('Refuses submission with unavailable current time', () => {
  assert.equal(
    canSubmitCorroboration(request, NaN, 'idle'),
    false,
  )
})

for (const invalidExpiry of [
  '2026-12-05',
  '2026-12-05T10:19:30',
  '2026-12-05T10:19:30+00:00',
  '2026-12-05T10:19:30.000Z',
  '2026-02-30T10:19:30Z',
  '2026-12-05T24:00:00Z',
  ' 2026-12-05T10:19:30Z',
]) {
  test(`Fails closed for noncanonical expiry ${invalidExpiry}`, () => {
    assert.equal(remainingSeconds(invalidExpiry, now), 0)
    assert.equal(
      canSubmitCorroboration(
        { ...request, expiresAt: invalidExpiry },
        now,
        'idle',
      ),
      false,
    )
  })
}
