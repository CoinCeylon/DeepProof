import { describe, expect, it } from 'vitest'

import {
  decodeRequestCreationOptions,
} from '../../src/services/requestCreationOptions'

function validOptions() {
  return {
    circles: [
      { value: 'circle-1', label: 'Family Circle' },
    ],
    sendersByCircle: {
      'circle-1': [
        { value: 'sender-1', label: 'Trusted Sender' },
      ],
    },
    config: {
      requesterId: 'requester-1',
      requestTypes: {
        money: {
          requiresAmount: true,
          requiresRecipient: true,
          requiresDestination: true,
        },
        other: {
          requiresAmount: false,
          requiresRecipient: false,
          requiresDestination: false,
        },
      },
      supportedCurrencies: ['LKR'],
    },
  }
}

function decode(value: unknown) {
  return decodeRequestCreationOptions(
    value,
    'requester-1',
    'circle-1',
  )
}

describe('Authoritative request creation options', () => {
  it('accepts a valid authoritative response', () => {
    const value = validOptions()
    expect(decode(value)).toEqual(value)
  })

  it('accepts an empty eligible sender list', () => {
    const value = validOptions()
    value.sendersByCircle['circle-1'] = []

    expect(decode(value)).toEqual(value)
  })

  it('rejects a foreign requester', () => {
    const value = validOptions()
    value.config.requesterId = 'foreign-user'

    expect(() => decode(value)).toThrow()
  })

  it('rejects a foreign circle', () => {
    const value = validOptions()
    value.circles[0]!.value = 'foreign-circle'

    expect(() => decode(value)).toThrow()
  })

  it('rejects multiple circles', () => {
    const value = validOptions()

    value.circles.push({
      value: 'foreign-circle',
      label: 'Foreign Circle',
    })

    expect(() => decode(value)).toThrow()
  })

  it('rejects an additional sender scope', () => {
    const value = validOptions()

    Object.assign(value.sendersByCircle, {
      'foreign-circle': [],
    })

    expect(() => decode(value)).toThrow()
  })

  it('rejects requester self-selection', () => {
    const value = validOptions()

    value.sendersByCircle['circle-1'][0]!.value =
      'requester-1'

    expect(() => decode(value)).toThrow()
  })

  it('rejects duplicate sender identifiers', () => {
    const value = validOptions()

    value.sendersByCircle['circle-1'].push({
      value: 'sender-1',
      label: 'Duplicate Sender',
    })

    expect(() => decode(value)).toThrow()
  })

  it('rejects an empty sender label', () => {
    const value = validOptions()

    value.sendersByCircle['circle-1'][0]!.label = ''

    expect(() => decode(value)).toThrow()
  })

  it('rejects an invalid amount requirement', () => {
    const value = validOptions()

    value.config.requestTypes.money.requiresAmount =
      false

    expect(() => decode(value)).toThrow()
  })

  it('rejects non-boolean validation rules', () => {
    const value = validOptions()

    Object.assign(value.config.requestTypes.money, {
      requiresRecipient: 'true',
    })

    expect(() => decode(value)).toThrow()
  })

  it('rejects duplicate currencies', () => {
    const value = validOptions()

    value.config.supportedCurrencies.push('LKR')

    expect(() => decode(value)).toThrow()
  })

  it('rejects money requests without currencies', () => {
    const value = validOptions()

    value.config.supportedCurrencies = []

    expect(() => decode(value)).toThrow()
  })

  it('rejects empty request type configuration', () => {
    const value = validOptions()

    Object.assign(value.config, {
      requestTypes: {},
    })

    expect(() => decode(value)).toThrow()
  })

  it('rejects unexpected response fields', () => {
    const value = validOptions()

    expect(() => decode({
      ...value,
      unexpected: true,
    })).toThrow()
  })

  it.each([
    null,
    undefined,
    [],
    true,
    123,
    'invalid',
    {},
  ])('rejects malformed response %#', value => {
    expect(() => decode(value)).toThrow()
  })
})
