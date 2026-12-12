import type { RequestCreationOptions } from '../components/requests/RequestCreationWorkflow'

function invalid(): never {
  throw new Error('Invalid request creation options.')
}

function record(value: unknown): Record<string, unknown> {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    return invalid()
  }

  return value as Record<string, unknown>
}

function stringValue(value: unknown): string {
  if (
    typeof value !== 'string' ||
    value.trim().length === 0 ||
    value !== value.trim()
  ) {
    return invalid()
  }

  return value
}

function booleanValue(value: unknown): boolean {
  if (typeof value !== 'boolean') {
    return invalid()
  }

  return value
}

function exactKeys(
  value: Record<string, unknown>,
  expected: readonly string[],
): void {
  const actual = Object.keys(value)

  if (
    actual.length !== expected.length ||
    expected.some(key => !Object.hasOwn(value, key))
  ) {
    invalid()
  }
}

function options(value: unknown) {
  if (!Array.isArray(value)) {
    return invalid()
  }

  const seen = new Set<string>()

  return value.map(item => {
    const entry = record(item)

    exactKeys(entry, ['value', 'label'])

    const id = stringValue(entry.value)
    const label = stringValue(entry.label)

    if (seen.has(id)) {
      return invalid()
    }

    seen.add(id)

    return { value: id, label }
  })
}

export function decodeRequestCreationOptions(
  value: unknown,
  expectedRequesterId: string,
  expectedCircleId: string,
): RequestCreationOptions {
  const root = record(value)

  exactKeys(root, [
    'circles',
    'sendersByCircle',
    'config',
  ])

  const circles = options(root.circles)

  if (
    circles.length !== 1 ||
    circles[0]?.value !== expectedCircleId
  ) {
    return invalid()
  }

  const senderMap = record(root.sendersByCircle)

  exactKeys(senderMap, [expectedCircleId])

  const senders = options(
    senderMap[expectedCircleId],
  )

  if (
    senders.some(
      sender => sender.value === expectedRequesterId,
    )
  ) {
    return invalid()
  }

  const config = record(root.config)

  exactKeys(config, [
    'requesterId',
    'requestTypes',
    'supportedCurrencies',
  ])

  if (
    stringValue(config.requesterId) !==
    expectedRequesterId
  ) {
    return invalid()
  }

  const rawRules = record(config.requestTypes)

  const requestTypes = Object.fromEntries(
    Object.entries(rawRules).map(([name, raw]) => {
      stringValue(name)

      if (
        name === '__proto__' ||
        name === 'constructor' ||
        name === 'prototype'
      ) {
        return invalid()
      }

      const rule = record(raw)

      exactKeys(rule, [
        'requiresAmount',
        'requiresRecipient',
        'requiresDestination',
      ])

      const requiresAmount = booleanValue(
        rule.requiresAmount,
      )

      const requiresRecipient = booleanValue(
        rule.requiresRecipient,
      )

      const requiresDestination = booleanValue(
        rule.requiresDestination,
      )

      if (requiresAmount !== (name === 'money')) {
        return invalid()
      }

      return [
        name,
        {
          requiresAmount,
          requiresRecipient,
          requiresDestination,
        },
      ] as const
    }),
  )

  if (Object.keys(requestTypes).length === 0) {
    return invalid()
  }

  if (!Array.isArray(config.supportedCurrencies)) {
    return invalid()
  }

  const supportedCurrencies =
    config.supportedCurrencies.map(stringValue)

  if (
    new Set(supportedCurrencies).size !==
    supportedCurrencies.length
  ) {
    return invalid()
  }

  if (
    Object.hasOwn(requestTypes, 'money') &&
    supportedCurrencies.length === 0
  ) {
    return invalid()
  }

  return {
    circles,
    sendersByCircle: {
      [expectedCircleId]: senders,
    },
    config: {
      requesterId: expectedRequesterId,
      requestTypes,
      supportedCurrencies,
    },
  }
}
