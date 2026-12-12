import { describe, expect, it, vi } from 'vitest'

import {
  createApiClient,
} from '../../src/services/apiClient'

import {
  createCorroborationIdempotencyKey,
  recoverCorroborationAcceptance,
} from '../../src/services/corroborationAcceptanceApi'

import type {
  CorroborationSubmissionExpectation,
} from '../../src/services/corroborationAcceptanceApi'

const requestId =
  'req_12345678-1234-4234-8234-123456789abc'

const path = `/api/corroboration/requests/${requestId}/recovery`

const key = 'corroboration-test-key-0001'

const context: CorroborationSubmissionExpectation = {
  requestId,
  userId: 'corroborator-user',
  circleId: 'circle-test',
  memberId: 'member-test',
  deviceId: 'device-test',
  requesterId: 'requester-test',
  expectedSenderId: 'sender-test',
  policyVersion: 1,
  response: 'SUPPORTS_REQUEST',
  expiresAt: '2026-12-09T12:10:00Z',
  proof: {
    proof: 'AQIDBA==',
    circle_id: 'circle-test',
    action: 'CORROBORATE',
    request_id: requestId,
    request_hash: 'a'.repeat(64),
    challenge_id: 'ch_12345678-1234-4234-8234-123456789abc',
    challenge_commitment: 'b'.repeat(64),
    policy_version: 1,
    response: 'SUPPORTS_REQUEST',
  },
}

function accepted() {
  return {
    success: true,
    submissionId: 'sub_550e8400-e29b-41d4-a716-446655440002',
    requestId,
    decision: 'CORROBORATED',
    response: context.response,
    evidence: {
      signedPayload: {
        version: 1,
        requestId,
        requestHash: context.proof.request_hash,
        requesterId: context.requesterId,
        expectedSenderId: context.expectedSenderId,
        corroboratorId: context.memberId,
        deviceId: context.deviceId,
        decision: 'CORROBORATED',
        response: context.response,
        challengeId: context.proof.challenge_id,
        challengeCommitment: context.proof.challenge_commitment,
        policyVersion: 1,
        expiresAt: context.expiresAt,
        signedAt: '2026-12-09T12:05:00Z',
      },
      signature: btoa('x'.repeat(64)),
      verified: true,
      eligible: true,
      receivedAt: '2026-12-09T12:05:01Z',
      acceptedAt: '2026-12-09T12:05:02Z',
      policyDecisionId: 'policy-decision-test',
    },
  }
}

function response(value: unknown, status = 200) {
  return new Response(JSON.stringify(value), {
    status,
    headers: {
      'Content-Type': 'application/json',
    },
  })
}

function setup() {
  const fetcher = vi.fn<typeof fetch>()

  fetcher.mockImplementation(
    async () => response(accepted()),
  )

  const client = createApiClient(
    () => 'test-access-token',
    fetcher,
  )

  return { client, fetcher }
}

describe('corroboration recovery transport', () => {
  it('generates independent valid keys', () => {
    const first = createCorroborationIdempotencyKey()
    const second = createCorroborationIdempotencyKey()

    expect(first).toMatch(/^[A-Za-z0-9._~-]{16,128}$/)
    expect(second).not.toBe(first)
  })

  it('recovers using the exact authenticated body and key', async () => {
    const { client, fetcher } = setup()

    const result = await recoverCorroborationAcceptance(
      client,
      context,
      key,
    )

    expect(result).toEqual(accepted())
    expect(fetcher).toHaveBeenCalledTimes(1)

    const [url, init] = fetcher.mock.calls[0]!

    expect(url).toBe(path)
    expect(init?.method).toBe('POST')

    const headers = new Headers(init?.headers)

    expect(headers.get('Idempotency-Key')).toBe(key)
    expect(headers.get('Authorization'))
      .toBe('Bearer test-access-token')

    expect(init?.cache).toBe('no-store')
    expect(init?.redirect).toBe('error')

    expect(JSON.parse(String(init?.body))).toEqual({
      response: context.response,
      proof: context.proof,
    })
  })

  it('preserves browser session security', async () => {
    const { fetcher } = setup()

    const client = createApiClient(
      () => {
        throw new Error('Bearer token must not be used')
      },
      fetcher,
      {
        mode: 'browser',
        getSessionContext: () => 'a'.repeat(64),
      },
    )

    await recoverCorroborationAcceptance(
      client,
      context,
      key,
    )

    const [, init] = fetcher.mock.calls[0]!
    const headers = new Headers(init?.headers)

    expect(headers.get('Idempotency-Key')).toBe(key)
    expect(headers.get('X-DeepProof-Browser')).toBe('1')
    expect(headers.get('X-DeepProof-Session-Context'))
      .toBe('a'.repeat(64))

    expect(headers.has('Authorization')).toBe(false)
    expect(init?.credentials).toBe('same-origin')
  })

  it.each([
    '',
    'short',
    'a'.repeat(129),
    'invalid key with spaces',
    'invalid-key\r\ninjected',
    'invalid-key-000000/',
  ])('rejects invalid key %# before transport', async value => {
    const { client, fetcher } = setup()

    await expect(
      recoverCorroborationAcceptance(client, context, value),
    ).rejects.toThrow()

    expect(fetcher).not.toHaveBeenCalled()
  })

  it.each([
    'GET',
    'DELETE',
    'PUT',
    'PATCH',
  ] as const)('rejects key on %s', async method => {
    const { client, fetcher } = setup()

    await expect(
      client.request(path, value => value, {
        method,
        idempotencyKey: key,
      }),
    ).rejects.toThrow()

    expect(fetcher).not.toHaveBeenCalled()
  })

  it.each([
    '/api/auth/login',
    '/api/requests',
    '/api/corroboration/requests/invalid/recovery',
    `${path}?unexpected=true`,
    `${path}/`,
  ])('rejects key on unrelated path %s', async url => {
    const { client, fetcher } = setup()

    await expect(
      client.request(url, value => value, {
        method: 'POST',
        idempotencyKey: key,
      }),
    ).rejects.toThrow()

    expect(fetcher).not.toHaveBeenCalled()
  })

  it('rejects unauthenticated idempotent submission', async () => {
    const { client, fetcher } = setup()

    await expect(
      client.request(path, value => value, {
        method: 'POST',
        authenticated: false,
        idempotencyKey: key,
      }),
    ).rejects.toThrow()

    expect(fetcher).not.toHaveBeenCalled()
  })

  it.each([
    { userId: context.requesterId },
    { userId: context.expectedSenderId },
    { memberId: '' },
    { deviceId: '' },
    { circleId: 'foreign-circle' },
    { policyVersion: 2 },
    { response: 'RAISES_CONCERN' as const },
    { expiresAt: 'invalid' },
  ])('rejects inconsistent context %#', async changes => {
    const { client, fetcher } = setup()

    await expect(
      recoverCorroborationAcceptance(
        client,
        { ...context, ...changes },
        key,
      ),
    ).rejects.toThrow()

    expect(fetcher).not.toHaveBeenCalled()
  })

  it('does not retry network failures automatically', async () => {
    const { client, fetcher } = setup()

    fetcher.mockRejectedValueOnce(
      new Error('Connection interrupted'),
    )

    await expect(
      recoverCorroborationAcceptance(client, context, key),
    ).rejects.toMatchObject({
      info: { code: 'NETWORK_ERROR' },
    })

    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('preserves the canonical conflict error', async () => {
    const { client, fetcher } = setup()

    fetcher.mockResolvedValueOnce(response({
      detail: {
        code: 'IDEMPOTENCY_CONFLICT',
        message: 'Idempotency conflict',
      },
    }, 409))

    await expect(
      recoverCorroborationAcceptance(client, context, key),
    ).rejects.toMatchObject({
      info: {
        status: 409,
        code: 'IDEMPOTENCY_CONFLICT',
      },
    })

    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('rejects an unbound success response', async () => {
    const { client, fetcher } = setup()

    fetcher.mockResolvedValueOnce(response({
      ...accepted(),
      requestId: 'foreign-request',
    }))

    await expect(
      recoverCorroborationAcceptance(client, context, key),
    ).rejects.toMatchObject({
      info: { code: 'INVALID_RESPONSE' },
    })

    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('does not submit after session cancellation', async () => {
    const { client, fetcher } = setup()
    const controller = new AbortController()

    controller.abort()

    await expect(
      recoverCorroborationAcceptance(
        client,
        context,
        key,
        controller.signal,
      ),
    ).rejects.toThrow()

    expect(fetcher).not.toHaveBeenCalled()
  })

  it('does not fabricate success after an in-flight abort', async () => {
    const { client, fetcher } = setup()
    const controller = new AbortController()

    fetcher.mockImplementationOnce(async () => {
      controller.abort()
      return response(accepted())
    })

    await expect(
      recoverCorroborationAcceptance(
        client,
        context,
        key,
        controller.signal,
      ),
    ).rejects.toThrow()

    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('preserves the exact key and body on explicit replay', async () => {
    const { client, fetcher } = setup()

    const first = await recoverCorroborationAcceptance(
      client,
      context,
      key,
    )

    const second = await recoverCorroborationAcceptance(
      client,
      context,
      key,
    )

    expect(second).toEqual(first)
    expect(fetcher).toHaveBeenCalledTimes(2)

    const [, initial] = fetcher.mock.calls[0]!
    const [, replay] = fetcher.mock.calls[1]!

    expect(replay?.body).toBe(initial?.body)

    expect(new Headers(replay?.headers).get('Idempotency-Key'))
      .toBe(key)
  })

  it('does not add idempotency headers to ordinary requests', async () => {
    const { client, fetcher } = setup()

    await client.request(
      '/api/auth/session',
      value => value,
      { method: 'GET' },
    )

    const [, init] = fetcher.mock.calls[0]!

    expect(
      new Headers(init?.headers).has('Idempotency-Key'),
    ).toBe(false)
  })
})
