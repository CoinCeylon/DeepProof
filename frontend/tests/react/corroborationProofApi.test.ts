import { describe, expect, it, vi } from 'vitest'

import {
  decodeCorroborationProof,
  generateCorroborationProof,
} from '../../src/services/corroborationProofApi'

import type {
  CorroborationProofExpectation,
} from '../../src/services/corroborationProofApi'

import {
  createApiClient,
} from '../../src/services/apiClient'

const expected: CorroborationProofExpectation = {
  requestId: 'req_12345678-1234-4234-8234-123456789abc',
  circleId: 'circle-test',
  policyVersion: 1,
  response: 'SUPPORTS_REQUEST',
}

function fixture(): Record<string, unknown> {
  return {
    proof: 'AQIDBA==',
    circle_id: expected.circleId,
    action: 'CORROBORATE',
    request_id: expected.requestId,
    request_hash: 'a'.repeat(64),
    challenge_id: 'challenge-test',
    challenge_commitment: 'b'.repeat(64),
    policy_version: expected.policyVersion,
    response: expected.response,
  }
}

function decode(value: unknown) {
  return decodeCorroborationProof(value, expected)
}

describe('corroboration proof decoder', () => {
  it('accepts a structurally valid proof envelope', () => {
    const result = decode(fixture())

    expect(result).toEqual(fixture())
    expect(Object.isFrozen(result)).toBe(true)
  })

  it('accepts concern responses with matching expectation', () => {
    const result = decodeCorroborationProof(
      { ...fixture(), response: 'RAISES_CONCERN' },
      { ...expected, response: 'RAISES_CONCERN' },
    )

    expect(result.response).toBe('RAISES_CONCERN')
  })

  it.each(
    [null, undefined, false, 42, '', [], {}]
      .map(value => [value]),
  )('rejects invalid envelope %j', value => {
    expect(() => decode(value)).toThrow()
  })

  it.each(Object.keys(fixture()))(
    'rejects missing field %s',
    field => {
      const value = fixture()
      delete value[field]

      expect(() => decode(value)).toThrow()
    },
  )

  it.each([
    'secret',
    'secretHex',
    'witness',
    'credential',
    'proofRef',
    'contextDigest',
    'deviceId',
    'memberId',
    'userId',
    'verified',
    'eligible',
    'accepted',
  ])('rejects unexpected field %s', field => {
    expect(() => decode({
      ...fixture(),
      [field]: 'unexpected',
    })).toThrow()
  })

  it.each([
    '',
    ' ',
    'AQIDBA',
    'AQIDBA===',
    'AQIDBA==\n',
    ' AQIDBA==',
    'AQID BA==',
    'AQIDBA__',
    'AQIDBA--',
    'AB==',
    'AAB=',
    '====',
    'A===',
    'AAAA=AAA',
    'éAAA',
    null,
    42,
    false,
    {},
    [],
  ].map(value => [value]))(
    'rejects malformed or noncanonical proof %j',
    proof => {
      expect(() => decode({
        ...fixture(),
        proof,
      })).toThrow()
    },
  )

  it.each([1, 2, 3, 65535, 65536])(
    'accepts canonical Base64 with %i decoded bytes',
    length => {
      const proof = btoa('x'.repeat(length))

      expect(decode({
        ...fixture(),
        proof,
      }).proof).toBe(proof)
    },
  )

  it.each([65537, 65538, 65539, 70000])(
    'rejects oversized proof of %i bytes',
    length => {
      expect(() => decode({
        ...fixture(),
        proof: btoa('x'.repeat(length)),
      })).toThrow()
    },
  )

  it.each([
    ['request_id', 'req_aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'],
    ['request_id', 'req_preview_1042'],
    ['request_id', '../another-request'],
    ['circle_id', 'another-circle'],
    ['circle_id', ''],
    ['circle_id', ' circle-test'],
    ['action', 'CONFIRM'],
    ['action', 'CORROBORATED'],
    ['action', null],
    ['response', 'RAISES_CONCERN'],
    ['response', 'APPROVE'],
    ['response', null],
    ['policy_version', 2],
    ['policy_version', 0],
    ['policy_version', -1],
    ['policy_version', 1.5],
    ['policy_version', '1'],
    ['policy_version', Number.MAX_SAFE_INTEGER + 1],
    ['challenge_id', ''],
    ['challenge_id', ' '],
    ['challenge_id', ' challenge-test'],
    ['challenge_id', null],
  ])('rejects invalid binding %s = %j', (field, value) => {
    expect(() => decode({
      ...fixture(),
      [String(field)]: value,
    })).toThrow()
  })

  for (const field of [
    'request_hash',
    'challenge_commitment',
  ]) {
    it.each([
      '',
      'a'.repeat(63),
      'a'.repeat(65),
      'A'.repeat(64),
      'g'.repeat(64),
      'a'.repeat(64) + '\n',
      null,
      42,
    ].map(value => [value]))(
      `rejects invalid ${field}: %j`,
      value => {
        expect(() => decode({
          ...fixture(),
          [field]: value,
        })).toThrow()
      },
    )
  }
})

describe('authenticated corroboration proof API', () => {
  function setup(
    value: unknown = fixture(),
    status = 200,
  ) {
    const fetcher = vi.fn<typeof fetch>(
      async () => new Response(
        JSON.stringify(value),
        { status },
      ),
    )

    const client = createApiClient(
      () => 'synthetic-test-token',
      fetcher,
    )

    return { client, fetcher }
  }

  it('sends only the selected response to the proof endpoint', async () => {
    const { client, fetcher } = setup()

    const result = await generateCorroborationProof(
      client,
      expected,
    )

    expect(result).toEqual(fixture())
    expect(fetcher).toHaveBeenCalledTimes(1)

    const call = fetcher.mock.calls[0]!

    expect(call[0]).toBe(
      `/api/midnight/requests/${expected.requestId}/proof`,
    )

    expect(call[1]?.method).toBe('POST')
    expect(call[1]?.body).toBe(JSON.stringify({
      response: expected.response,
    }))

    expect(call[1]?.cache).toBe('no-store')

    expect(new Headers(call[1]?.headers).get(
      'Authorization',
    )).toBe('Bearer synthetic-test-token')
  })

  it('uses shared browser session authentication', async () => {
    const fetcher = vi.fn<typeof fetch>(
      async () => new Response(
        JSON.stringify(fixture()),
        { status: 200 },
      ),
    )

    const client = createApiClient(
      () => null,
      fetcher,
      {
        mode: 'browser',
        getSessionContext: () => 'c'.repeat(64),
      },
    )

    await generateCorroborationProof(client, expected)

    const init = fetcher.mock.calls[0]![1]
    const headers = new Headers(init?.headers)

    expect(headers.get('Authorization')).toBeNull()
    expect(headers.get('X-DeepProof-Browser')).toBe('1')
    expect(headers.get('X-DeepProof-Session-Context'))
      .toBe('c'.repeat(64))
    expect(init?.credentials).toBe('same-origin')
  })

  it('does not contact the API with an invalid request ID', async () => {
    const { client, fetcher } = setup()

    await expect(generateCorroborationProof(
      client,
      { ...expected, requestId: '../foreign' },
    )).rejects.toThrow()

    expect(fetcher).not.toHaveBeenCalled()
  })

  it('rejects a missing authenticated session', async () => {
    const { fetcher } = setup()
    const client = createApiClient(() => null, fetcher)

    await expect(generateCorroborationProof(
      client,
      expected,
    )).rejects.toMatchObject({
      info: { code: 'AUTHENTICATION_REQUIRED' },
    })

    expect(fetcher).not.toHaveBeenCalled()
  })

  it('forwards the cancellation signal', async () => {
    const { client, fetcher } = setup()
    const controller = new AbortController()

    await generateCorroborationProof(
      client,
      expected,
      controller.signal,
    )

    expect(fetcher.mock.calls[0]![1]?.signal)
      .toBe(controller.signal)
  })

  it('refuses a previously aborted operation', async () => {
    const { client, fetcher } = setup()
    const controller = new AbortController()

    controller.abort()

    await expect(generateCorroborationProof(
      client,
      expected,
      controller.signal,
    )).rejects.toThrow()

    expect(fetcher).not.toHaveBeenCalled()
  })

  it('rejects a response arriving after cancellation', async () => {
    const controller = new AbortController()

    const fetcher = vi.fn<typeof fetch>(async () => {
      controller.abort()

      return new Response(
        JSON.stringify(fixture()),
        { status: 200 },
      )
    })

    const client = createApiClient(
      () => 'synthetic-test-token',
      fetcher,
    )

    await expect(generateCorroborationProof(
      client,
      expected,
      controller.signal,
    )).rejects.toThrow()
  })

  it('captures expectation before the asynchronous operation', async () => {
    const mutable = { ...expected }

    const fetcher = vi.fn<typeof fetch>(async () => {
      mutable.circleId = 'changed-circle'

      return new Response(
        JSON.stringify(fixture()),
        { status: 200 },
      )
    })

    const client = createApiClient(
      () => 'synthetic-test-token',
      fetcher,
    )

    const result = await generateCorroborationProof(
      client,
      mutable,
    )

    expect(result.circle_id).toBe(expected.circleId)
  })

  it.each([401, 403, 409, 422, 429, 500, 503])(
    'propagates HTTP failure %i without retry',
    async status => {
      const { client, fetcher } = setup(
        { detail: { code: 'TEST_REFUSAL' } },
        status,
      )

      await expect(generateCorroborationProof(
        client,
        expected,
      )).rejects.toMatchObject({
        info: { status },
      })

      expect(fetcher).toHaveBeenCalledTimes(1)
    },
  )

  it('rejects unexpected success status', async () => {
    const { client } = setup(fixture(), 201)

    await expect(generateCorroborationProof(
      client,
      expected,
    )).rejects.toMatchObject({
      info: { code: 'UNEXPECTED_STATUS' },
    })
  })

  it('rejects a mismatched proof returned by the server', async () => {
    const { client } = setup({
      ...fixture(),
      circle_id: 'foreign-circle',
    })

    await expect(generateCorroborationProof(
      client,
      expected,
    )).rejects.toMatchObject({
      info: { code: 'INVALID_RESPONSE' },
    })
  })

  it('does not retry a network failure', async () => {
    const fetcher = vi.fn<typeof fetch>(
      async () => {
        throw new Error('Synthetic network failure')
      },
    )

    const client = createApiClient(
      () => 'synthetic-test-token',
      fetcher,
    )

    await expect(generateCorroborationProof(
      client,
      expected,
    )).rejects.toMatchObject({
      info: { code: 'NETWORK_ERROR' },
    })

    expect(fetcher).toHaveBeenCalledTimes(1)
  })
})
