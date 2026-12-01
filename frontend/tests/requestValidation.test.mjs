import test from 'node:test'
import assert from 'node:assert/strict'
import { loadModule } from './loadModule.mjs'

const { validateRequestForm } = await loadModule(
  '/src/utils/requestValidation.ts',
)

const config = {
  requesterId: 'alex',
  supportedCurrencies: ['USD', 'LKR'],
  requestTypes: {
    BANK_TRANSFER: {
      requiresAmount: true,
      requiresRecipient: true,
      requiresDestination: true,
    },
    DOCUMENT_ACCESS: {
      requiresAmount: false,
      requiresRecipient: false,
      requiresDestination: false,
    },
  },
}

const validForm = {
  circleId: 'circle_perera',
  expectedSenderId: 'mum',
  channel: 'email',
  requestType: 'BANK_TRANSFER',
  description: 'Please verify this transfer.',
  amount: '4850.00',
  currency: 'USD',
  recipientName: 'Northbridge Supplies',
  destinationAccount: '4821',
}

test('Accepts a valid monetary request', () => {
  const result = validateRequestForm(validForm, config)

  assert.equal(result.valid, true)
  assert.deepEqual(result.input, {
    circleId: 'circle_perera',
    expectedSenderId: 'mum',
    channel: 'email',
    requestType: 'BANK_TRANSFER',
    description: 'Please verify this transfer.',
    amountMinor: 485000,
    currency: 'USD',
    recipientName: 'Northbridge Supplies',
    destinationAccount: '4821',
  })
})

test('Clears monetary fields for nonmonetary requests', () => {
  const result = validateRequestForm({
    ...validForm,
    requestType: 'DOCUMENT_ACCESS',
  }, config)

  assert.equal(result.valid, true)
  assert.equal(result.input.amountMinor, null)
  assert.equal(result.input.currency, null)
  assert.equal(result.input.recipientName, null)
  assert.equal(result.input.destinationAccount, null)
})

const invalidFields = [
  ['circleId', ''],
  ['circleId', '   '],
  ['expectedSenderId', ''],
  ['expectedSenderId', 'alex'],
  ['channel', ''],
  ['channel', 'invalid'],
  ['requestType', 'UNKNOWN'],
  ['requestType', 'toString'],
  ['description', ''],
  ['description', '   '],
  ['description', 'a'.repeat(281)],
  ['amount', ''],
  ['amount', '0'],
  ['amount', '-1'],
  ['amount', '12.345'],
  ['amount', '90071992547409.92'],
  ['currency', 'INVALID'],
  ['recipientName', ''],
  ['destinationAccount', ''],
]

for (const [field, value] of invalidFields) {
  test(`Rejects invalid ${field}: ${value}`, () => {
    const result = validateRequestForm({
      ...validForm,
      [field]: value,
    }, config)

    assert.equal(result.valid, false)
    assert.ok(result.errors[field])
  })
}

test('Accepts exactly 280 description characters', () => {
  const result = validateRequestForm({
    ...validForm,
    description: 'a'.repeat(280),
  }, config)

  assert.equal(result.valid, true)
})

test('Counts Unicode characters correctly', () => {
  const result = validateRequestForm({
    ...validForm,
    description: '😀'.repeat(280),
  }, config)

  assert.equal(result.valid, true)
})

test('Rejects 281 Unicode characters', () => {
  const result = validateRequestForm({
    ...validForm,
    description: '😀'.repeat(281),
  }, config)

  assert.equal(result.valid, false)
  assert.ok(result.errors.description)
})

test('Preserves the original description', () => {
  const description = '  Original request text.  '

  const result = validateRequestForm({
    ...validForm,
    description,
  }, config)

  assert.equal(result.valid, true)
  assert.equal(result.input.description, description)
})

test('Reports multiple invalid fields together', () => {
  const result = validateRequestForm({
    ...validForm,
    circleId: '',
    expectedSenderId: '',
    amount: '',
    currency: '',
  }, config)

  assert.equal(result.valid, false)

  for (const field of [
    'circleId',
    'expectedSenderId',
    'amount',
    'currency',
  ]) {
    assert.ok(result.errors[field])
  }
})

test('Accepts all supported communication channels', () => {
  for (const channel of ['voice', 'video', 'text', 'email']) {
    assert.equal(validateRequestForm({
      ...validForm,
      channel,
    }, config).valid, true)
  }
})
