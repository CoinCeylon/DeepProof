import test from 'node:test'
import assert from 'node:assert/strict'
import { loadModule } from './loadModule.mjs'

const {
  parseAmountMinor,
  formatAmountMinor,
  amountMinorToInput,
} = await loadModule('/src/utils/amount.ts')

const validAmounts = [
  ['4850.00', 485000],
  ['0.01', 1],
  ['12.50', 1250],
  ['12.5', 1250],
  ['12', 1200],
  ['0.29', 29],
  ['1.01', 101],
  [' 12.50 ', 1250],
  ['0001.20', 120],
  ['90071992547409.91', Number.MAX_SAFE_INTEGER],
]

for (const [input, expected] of validAmounts) {
  test(`Parses ${input} accurately`, () => {
    assert.equal(parseAmountMinor(input), expected)
  })
}

const invalidAmounts = [
  '',
  ' ',
  '0',
  '0.00',
  '-100',
  '+100',
  '12.345',
  '1e3',
  'NaN',
  'Infinity',
  '1,000.00',
  '.50',
  '12.',
  'abc',
  '90071992547409.92',
]

for (const input of invalidAmounts) {
  test(`Rejects invalid amount ${JSON.stringify(input)}`, () => {
    assert.throws(() => parseAmountMinor(input))
  })
}

test('Formats monetary amounts', () => {
  assert.equal(formatAmountMinor(485000, 'USD'), 'USD 4,850.00')
  assert.equal(formatAmountMinor(1, 'LKR'), 'LKR 0.01')
  assert.equal(formatAmountMinor(1250, 'USD'), 'USD 12.50')
})

test('Converts minor units into form input', () => {
  assert.equal(amountMinorToInput(485000), '4850.00')
  assert.equal(amountMinorToInput(1), '0.01')
  assert.equal(amountMinorToInput(1250), '12.50')
})

for (const value of [
  0,
  -1,
  1.5,
  NaN,
  Infinity,
  Number.MAX_SAFE_INTEGER + 1,
]) {
  test(`Rejects invalid minor units ${value}`, () => {
    assert.throws(() => formatAmountMinor(value, 'USD'))
    assert.throws(() => amountMinorToInput(value))
  })
}
