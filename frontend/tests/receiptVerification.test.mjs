import assert from 'node:assert/strict'
import { test } from 'node:test'
import { loadModule } from './loadModule.mjs'

const {
  RECEIPT_CHECKS,
  createUnavailableReceiptChecks,
  isReceiptCheckState,
  getReceiptCheckLabel,
  getReceiptCheckRows,
  summariseReceiptChecks,
} = await loadModule(
  '/src/components/receipts/receiptVerification.ts',
)

const expectedKeys = [
  'signatureValid',
  'requestBindingValid',
  'validWhenSigned',
  'trustedNow',
  'cardanoCommitmentValid',
  'historicalAcceptanceValid',
  'outcomeConsistencyValid',
]

function passedChecks() {
  return Object.fromEntries(
    expectedKeys.map(key => [key, 'passed']),
  )
}

test('preserves all seven receipt check identifiers', () => {
  assert.deepEqual(
    RECEIPT_CHECKS.map(check => check.key),
    expectedKeys,
  )
})

test('receipt check identifiers are unique', () => {
  assert.equal(
    new Set(RECEIPT_CHECKS.map(check => check.key)).size,
    7,
  )
})

test('all initial verification checks are unavailable', () => {
  const result = createUnavailableReceiptChecks()

  assert.deepEqual(Object.keys(result), expectedKeys)

  assert.ok(
    Object.values(result).every(
      state => state === 'unavailable',
    ),
  )
})

test('unavailable defaults do not share mutable objects', () => {
  const first = createUnavailableReceiptChecks()
  const second = createUnavailableReceiptChecks()

  first.signatureValid = 'passed'

  assert.equal(second.signatureValid, 'unavailable')
})

for (const state of [
  'passed',
  'failed',
  'unavailable',
  'not-applicable',
]) {
  test(`recognises explicit state ${state}`, () => {
    assert.equal(isReceiptCheckState(state), true)
  })
}

for (const state of [
  true,
  false,
  null,
  undefined,
  '',
  'verified',
  'Passed',
  1,
  {},
]) {
  test(`refuses unsupported state ${String(state)}`, () => {
    assert.equal(isReceiptCheckState(state), false)
  })
}

test('labels preserve all four state distinctions', () => {
  assert.equal(getReceiptCheckLabel('passed'), 'Passed')
  assert.equal(getReceiptCheckLabel('failed'), 'Failed')

  assert.equal(
    getReceiptCheckLabel('unavailable'),
    'Unavailable',
  )

  assert.equal(
    getReceiptCheckLabel('not-applicable'),
    'Not applicable',
  )
})

test('seven check rows retain stable ordering', () => {
  const rows = getReceiptCheckRows(passedChecks())

  assert.deepEqual(
    rows.map(row => row.key),
    expectedKeys,
  )
})

test('missing check is presented as unavailable', () => {
  const results = passedChecks()

  delete results.signatureValid

  assert.equal(
    getReceiptCheckRows(results)[0].state,
    'unavailable',
  )

  assert.equal(
    summariseReceiptChecks(results),
    'incomplete',
  )
})

test('unsupported check values remain unavailable', () => {
  const results = passedChecks()

  results.signatureValid = true

  assert.equal(
    getReceiptCheckRows(results)[0].state,
    'unavailable',
  )

  assert.equal(
    summariseReceiptChecks(results),
    'incomplete',
  )
})

test('all explicitly passed checks produce a check summary', () => {
  assert.equal(
    summariseReceiptChecks(passedChecks()),
    'checks-passed',
  )
})

test('unavailable checks do not imply verification success', () => {
  assert.equal(
    summariseReceiptChecks(
      createUnavailableReceiptChecks(),
    ),
    'incomplete',
  )
})

for (const key of expectedKeys) {
  test(`preserves explicit failure for ${key}`, () => {
    const results = {
      ...passedChecks(),
      [key]: 'failed',
    }

    assert.equal(
      summariseReceiptChecks(results),
      'checks-failed',
    )
  })

  test(`unavailable ${key} prevents all-passed summary`, () => {
    const results = {
      ...passedChecks(),
      [key]: 'unavailable',
    }

    assert.equal(
      summariseReceiptChecks(results),
      'incomplete',
    )
  })
}

test('not-applicable is not silently converted into passed', () => {
  const results = {
    ...passedChecks(),
    cardanoCommitmentValid: 'not-applicable',
  }

  assert.equal(
    summariseReceiptChecks(results),
    'incomplete',
  )
})

test('explicit failure remains visible alongside unavailable checks', () => {
  const results = {
    ...createUnavailableReceiptChecks(),
    signatureValid: 'failed',
  }

  assert.equal(
    summariseReceiptChecks(results),
    'checks-failed',
  )
})

test('current device trust does not overwrite historical trust', () => {
  const results = {
    ...passedChecks(),
    trustedNow: 'failed',
  }

  const rows = getReceiptCheckRows(results)

  assert.equal(
    rows.find(row => row.key === 'validWhenSigned').state,
    'passed',
  )

  assert.equal(
    rows.find(row => row.key === 'trustedNow').state,
    'failed',
  )
})

test('Cardano commitment and historical acceptance are independent', () => {
  const results = {
    ...passedChecks(),
    cardanoCommitmentValid: 'passed',
    historicalAcceptanceValid: 'failed',
  }

  const rows = getReceiptCheckRows(results)

  assert.equal(
    rows.find(
      row => row.key === 'cardanoCommitmentValid',
    ).state,
    'passed',
  )

  assert.equal(
    rows.find(
      row => row.key === 'historicalAcceptanceValid',
    ).state,
    'failed',
  )
})