import { describe, expect, it, vi } from 'vitest'

import {
  decodeCirclePolicy,
  getCurrentCirclePolicy,
  type CirclePolicyClient,
} from '../../src/services/circlePolicyApi'

function policy() {
  return {
    circleId: 'circle-test',
    circleName: 'Synthetic Test Circle',
    policyVersion: 1,
    membership: {
      eligibleStatus: 'ACTIVE',
    },
    corroboration: {
      requiredCount: 2,
      distinctMembersOnly: true,
      requesterAllowed: false,
      expectedSenderAllowed: false,
      requiredRole: 'MEMBER',
      requiredPermission: 'CORROBORATE',
      conflictRule: 'CONCERN_BLOCKS',
    },
    timing: {
      corroborationUnlockMinutes: 5,
      requestExpiryMinutes: 10,
      earlyCorroborationAllowed: true,
      sharedClockRequired: true,
    },
    proof: {
      midnightRequired: true,
      failClosed: true,
      verificationMode: 'REAL_MIDNIGHT',
    },
  }
}

describe('current circle policy decoder', () => {
  it('preserves the actual returned policy', () => {
    const input = policy()

    expect(
      decodeCirclePolicy(input, input.circleId),
    ).toEqual(input)
  })

  it('does not substitute baseline policy values', () => {
    const input = policy()

    input.policyVersion = 3
    input.corroboration.requiredCount = 4
    input.timing.corroborationUnlockMinutes = 7
    input.timing.requestExpiryMinutes = 15
    input.timing.earlyCorroborationAllowed = false

    expect(
      decodeCirclePolicy(input, input.circleId),
    ).toEqual(input)
  })

  it('rejects a policy belonging to another circle', () => {
    expect(() =>
      decodeCirclePolicy(policy(), 'another-circle'),
    ).toThrow()
  })

  it.each([
    null,
    undefined,
    [],
    'policy',
    42,
    true,
    {},
  ])('rejects malformed response %j', (value) => {
    expect(() =>
      decodeCirclePolicy(value, 'circle-test'),
    ).toThrow()
  })

  it.each([
    0,
    -1,
    1.5,
    NaN,
    Infinity,
    '1',
    null,
    true,
  ])('rejects invalid policy version %j', (value) => {
    expect(() =>
      decodeCirclePolicy(
        { ...policy(), policyVersion: value },
        'circle-test',
      ),
    ).toThrow()
  })

  it.each([
    'membership',
    'corroboration',
    'timing',
    'proof',
  ])('rejects missing section %s', (key) => {
    const input: Record<string, unknown> = policy()

    delete input[key]

    expect(() =>
      decodeCirclePolicy(input, 'circle-test'),
    ).toThrow()
  })

  it.each([
    'distinctMembersOnly',
    'requesterAllowed',
    'expectedSenderAllowed',
  ])('rejects non-boolean corroboration field %s', (key) => {
    const input = policy()

    expect(() =>
      decodeCirclePolicy(
        {
          ...input,
          corroboration: {
            ...input.corroboration,
            [key]: 'true',
          },
        },
        input.circleId,
      ),
    ).toThrow()
  })

  it.each([0, -1, 2.5, '2', null])(
    'rejects invalid threshold %j',
    (requiredCount) => {
      const input = policy()

      expect(() =>
        decodeCirclePolicy(
          {
            ...input,
            corroboration: {
              ...input.corroboration,
              requiredCount,
            },
          },
          input.circleId,
        ),
      ).toThrow()
    },
  )

  it.each([
    [-1, 10],
    [5, 0],
    [10, 10],
    [11, 10],
    [1.5, 10],
  ])('rejects invalid timing %j / %j', (unlock, expiry) => {
    const input = policy()

    input.timing.corroborationUnlockMinutes = unlock
    input.timing.requestExpiryMinutes = expiry

    expect(() =>
      decodeCirclePolicy(input, input.circleId),
    ).toThrow()
  })

  it('rejects unexpected root fields', () => {
    expect(() =>
      decodeCirclePolicy(
        { ...policy(), privateWitness: 'synthetic' },
        'circle-test',
      ),
    ).toThrow()
  })

  it('rejects unexpected nested fields', () => {
    const input = policy()

    expect(() =>
      decodeCirclePolicy(
        {
          ...input,
          proof: {
            ...input.proof,
            secret: 'synthetic',
          },
        },
        input.circleId,
      ),
    ).toThrow()
  })

  it('returns an immutable policy representation', () => {
    const result = decodeCirclePolicy(
      policy(),
      'circle-test',
    )

    expect(Object.isFrozen(result)).toBe(true)
    expect(Object.isFrozen(result.membership)).toBe(true)
    expect(Object.isFrozen(result.corroboration)).toBe(true)
    expect(Object.isFrozen(result.timing)).toBe(true)
    expect(Object.isFrozen(result.proof)).toBe(true)
  })
})

describe('authenticated current policy retrieval', () => {
  it('uses the shared authenticated GET contract', async () => {
    const controller = new AbortController()

    const request = vi.fn(
      async (
        _path: string,
        decode: (value: unknown) => unknown,
        _options: unknown,
      ) => decode(policy()),
    )

    const client = { request } as unknown as CirclePolicyClient

    await expect(
      getCurrentCirclePolicy(
        client,
        'circle-test',
        controller.signal,
      ),
    ).resolves.toEqual(policy())

    expect(request).toHaveBeenCalledTimes(1)

    expect(request).toHaveBeenCalledWith(
      '/api/circles/circle-test/policy',
      expect.any(Function),
      {
        method: 'GET',
        authenticated: true,
        expectedStatus: 200,
        signal: controller.signal,
      },
    )
  })

  it('encodes the circle identifier', async () => {
    const input = policy()
    input.circleId = 'circle/test'

    const request = vi.fn(
      async (
        _path: string,
        decode: (value: unknown) => unknown,
      ) => decode(input),
    )

    const client = { request } as unknown as CirclePolicyClient

    await getCurrentCirclePolicy(client, input.circleId)

    expect(request.mock.calls[0]?.[0]).toBe(
      '/api/circles/circle%2Ftest/policy',
    )
  })

  it('does not replace API failures with default policy', async () => {
    const request = vi.fn().mockRejectedValue(
      new Error('POLICY_UNAVAILABLE'),
    )

    const client = { request } as unknown as CirclePolicyClient

    await expect(
      getCurrentCirclePolicy(client, 'circle-test'),
    ).rejects.toThrow('POLICY_UNAVAILABLE')
  })

  it('does not request policy after cancellation', async () => {
    const controller = new AbortController()
    controller.abort()

    const request = vi.fn()
    const client = { request } as unknown as CirclePolicyClient

    await expect(
      getCurrentCirclePolicy(
        client,
        'circle-test',
        controller.signal,
      ),
    ).rejects.toThrow()

    expect(request).not.toHaveBeenCalled()
  })

  it('discards a response received after cancellation', async () => {
    const controller = new AbortController()

    const request = vi.fn(
      async (
        _path: string,
        decode: (value: unknown) => unknown,
      ) => {
        controller.abort()
        return decode(policy())
      },
    )

    const client = { request } as unknown as CirclePolicyClient

    await expect(
      getCurrentCirclePolicy(
        client,
        'circle-test',
        controller.signal,
      ),
    ).rejects.toThrow()
  })
})
