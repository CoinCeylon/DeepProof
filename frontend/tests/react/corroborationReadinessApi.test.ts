import { describe, expect, it, vi } from 'vitest'

import {
  createApiClient,
} from '../../src/services/apiClient'

import {
  checkCorroborationEligibility,
  checkCorroborationReadiness,
  decodeCorroborationEligibility,
  decodeCorroborationReadiness,
} from '../../src/services/corroborationReadinessApi'

import type {
  CorroborationResponse,
} from '../../src/services/corroborationReadinessApi'

const requestId =
  'req_1898e038-453f-4cb0-a95e-5aa836ec0530'

const responses = [
  'SUPPORTS_REQUEST',
  'RAISES_CONCERN',
] as const

const operations = [
  {
    endpoint: 'eligibility',
    flag: 'eligible',
    check: checkCorroborationEligibility,
    decode: decodeCorroborationEligibility,
  },
  {
    endpoint: 'readiness',
    flag: 'ready',
    check: checkCorroborationReadiness,
    decode: decodeCorroborationReadiness,
  },
] as const

function jsonResponse(
  body: unknown,
  status = 200,
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      'Content-Type': 'application/json',
    },
  })
}

function setup(
  body: unknown,
  status = 200,
) {
  const fetcher = vi.fn<typeof fetch>()
    .mockResolvedValue(jsonResponse(body, status))

  const apiClient = createApiClient(
    () => 'synthetic-test-token',
    fetcher,
  )

  return { fetcher, apiClient }
}

describe.each(operations)(
  'corroboration $endpoint contract',
  ({ endpoint, flag, check, decode }) => {
    it('accepts only the positive response contract', () => {
      const result = decode({ [flag]: true })

      expect(result).toEqual({ [flag]: true })
      expect(Object.isFrozen(result)).toBe(true)
    })

    it.each(
      [
        null,
        undefined,
        false,
        true,
        1,
        '',
        [],
        {},
        { [flag]: false },
        { [flag]: 'true' },
        { [flag]: 1 },
        { [flag]: null },
        { [flag]: true, witness: 'unexpected' },
        { [flag]: true, privateKey: 'unexpected' },
        { [flag]: true, requestId },
        { [flag]: true, extra: null },
      ].map(value => [value]),
    )('rejects malformed response %#', value => {
      expect(() => decode(value)).toThrow()
    })

    it('rejects the other operation response', () => {
      expect(() => decode({
        [flag === 'ready' ? 'eligible' : 'ready']: true,
      })).toThrow()
    })

    it.each(responses)(
      'sends an authenticated POST for %s',
      async response => {
        const { fetcher, apiClient } = setup({
          [flag]: true,
        })

        const signal = new AbortController().signal

        await expect(
          check(apiClient, requestId, response, signal),
        ).resolves.toEqual({ [flag]: true })

        expect(fetcher).toHaveBeenCalledTimes(1)

        const call = fetcher.mock.calls[0]

        expect(call?.[0]).toBe(
          `/api/midnight/requests/${requestId}/${endpoint}`,
        )

        const init = call?.[1]

        expect(init?.method).toBe('POST')
        expect(init?.signal).toBe(signal)
        expect(init?.cache).toBe('no-store')
        expect(init?.redirect).toBe('error')

        expect(init?.body).toBe(
          JSON.stringify({ response }),
        )

        const headers = new Headers(init?.headers)

        expect(headers.get('Authorization')).toBe(
          'Bearer synthetic-test-token',
        )

        expect(headers.get('Content-Type')).toBe(
          'application/json',
        )
      },
    )

    it('supports an omitted cancellation signal', async () => {
      const { fetcher, apiClient } = setup({
        [flag]: true,
      })

      await expect(
        check(apiClient, requestId, 'SUPPORTS_REQUEST'),
      ).resolves.toEqual({ [flag]: true })

      expect(fetcher.mock.calls[0]?.[1])
        .not.toHaveProperty('signal')
    })

    it('uses the authenticated browser transport', async () => {
      const fetcher = vi.fn<typeof fetch>()
        .mockResolvedValue(jsonResponse({
          [flag]: true,
        }))

      const context = 'a'.repeat(64)
      const tokenProvider = vi.fn(() => null)

      const apiClient = createApiClient(
        tokenProvider,
        fetcher,
        {
          mode: 'browser',
          getSessionContext: () => context,
        },
      )

      await expect(
        check(apiClient, requestId, 'RAISES_CONCERN'),
      ).resolves.toEqual({ [flag]: true })

      const init = fetcher.mock.calls[0]?.[1]
      const headers = new Headers(init?.headers)

      expect(init?.credentials).toBe('same-origin')

      expect(headers.get('X-DeepProof-Browser'))
        .toBe('1')

      expect(headers.get('X-DeepProof-Session-Context'))
        .toBe(context)

      expect(headers.has('Authorization')).toBe(false)
      expect(tokenProvider).not.toHaveBeenCalled()
    })

    it.each([
      '',
      'req_invalid',
      '../private',
      'https://example.invalid',
      `${requestId}/proof`,
      `${requestId}?response=SUPPORTS_REQUEST`,
      `${requestId}#fragment`,
      `${requestId} `,
      ` ${requestId}`,
      `${requestId}\n`,
    ])('rejects invalid request identifier %#', async id => {
      const { fetcher, apiClient } = setup({
        [flag]: true,
      })

      await expect(
        check(apiClient, id, 'SUPPORTS_REQUEST'),
      ).rejects.toThrow()

      expect(fetcher).not.toHaveBeenCalled()
    })

    it.each(
      [
        '',
        'CORROBORATED',
        'VERIFIED',
        'REJECTED',
        'supports_request',
        null,
        undefined,
        true,
        {},
      ].map(value => [value]),
    )('rejects invalid decision %#', async response => {
      const { fetcher, apiClient } = setup({
        [flag]: true,
      })

      await expect(
        check(
          apiClient,
          requestId,
          response as CorroborationResponse,
        ),
      ).rejects.toThrow()

      expect(fetcher).not.toHaveBeenCalled()
    })

    it('refuses missing bearer authentication', async () => {
      const fetcher = vi.fn<typeof fetch>()

      const apiClient = createApiClient(
        () => null,
        fetcher,
      )

      await expect(
        check(apiClient, requestId, 'SUPPORTS_REQUEST'),
      ).rejects.toMatchObject({
        info: {
          status: 401,
          code: 'AUTHENTICATION_REQUIRED',
        },
      })

      expect(fetcher).not.toHaveBeenCalled()
    })

    it('refuses missing browser session context', async () => {
      const fetcher = vi.fn<typeof fetch>()

      const apiClient = createApiClient(
        () => null,
        fetcher,
        {
          mode: 'browser',
          getSessionContext: () => null,
        },
      )

      await expect(
        check(apiClient, requestId, 'SUPPORTS_REQUEST'),
      ).rejects.toMatchObject({
        info: { status: 401 },
      })

      expect(fetcher).not.toHaveBeenCalled()
    })

    it('blocks an already aborted request', async () => {
      const { fetcher, apiClient } = setup({
        [flag]: true,
      })

      const controller = new AbortController()
      controller.abort()

      await expect(
        check(
          apiClient,
          requestId,
          'SUPPORTS_REQUEST',
          controller.signal,
        ),
      ).rejects.toMatchObject({
        name: 'AbortError',
      })

      expect(fetcher).not.toHaveBeenCalled()
    })

    it('discards a successful response after session abort', async () => {
      const controller = new AbortController()

      const fetcher = vi.fn<typeof fetch>()
        .mockImplementation(async () => {
          controller.abort()

          return jsonResponse({ [flag]: true })
        })

      const apiClient = createApiClient(
        () => 'synthetic-test-token',
        fetcher,
      )

      await expect(
        check(
          apiClient,
          requestId,
          'SUPPORTS_REQUEST',
          controller.signal,
        ),
      ).rejects.toMatchObject({
        name: 'AbortError',
      })
    })

    it.each([
      [401, 'UNAUTHENTICATED'],
      [403, 'CORROBORATION_INELIGIBLE'],
      [409, 'CREDENTIAL_UNAVAILABLE'],
      [429, 'RATE_LIMITED'],
      [503, 'DEPENDENCY_UNAVAILABLE'],
    ] as const)(
      'preserves refusal %s: %s',
      async (status, code) => {
        const { apiClient } = setup({
          detail: {
            code,
            message: 'Controlled refusal.',
          },
        }, status)

        await expect(
          check(apiClient, requestId, 'SUPPORTS_REQUEST'),
        ).rejects.toMatchObject({
          info: { status, code },
        })
      },
    )

    it('rejects an unexpected successful HTTP status', async () => {
      const { apiClient } = setup({
        [flag]: true,
      }, 201)

      await expect(
        check(apiClient, requestId, 'SUPPORTS_REQUEST'),
      ).rejects.toMatchObject({
        info: { code: 'UNEXPECTED_STATUS' },
      })
    })

    it('rejects malformed successful JSON', async () => {
      const fetcher = vi.fn<typeof fetch>()
        .mockResolvedValue(new Response(
          'invalid JSON',
          { status: 200 },
        ))

      const apiClient = createApiClient(
        () => 'synthetic-test-token',
        fetcher,
      )

      await expect(
        check(apiClient, requestId, 'SUPPORTS_REQUEST'),
      ).rejects.toMatchObject({
        info: { code: 'INVALID_RESPONSE' },
      })
    })

    it('rejects a negative flag returned with HTTP 200', async () => {
      const { apiClient } = setup({
        [flag]: false,
      })

      await expect(
        check(apiClient, requestId, 'SUPPORTS_REQUEST'),
      ).rejects.toMatchObject({
        info: { code: 'INVALID_RESPONSE' },
      })
    })

    it('does not retry a network failure automatically', async () => {
      const fetcher = vi.fn<typeof fetch>()
        .mockRejectedValue(new Error('Network failure'))

      const apiClient = createApiClient(
        () => 'synthetic-test-token',
        fetcher,
      )

      await expect(
        check(apiClient, requestId, 'SUPPORTS_REQUEST'),
      ).rejects.toMatchObject({
        info: { code: 'NETWORK_ERROR' },
      })

      expect(fetcher).toHaveBeenCalledTimes(1)
    })

    it('redacts internal server error messages', async () => {
      const { apiClient } = setup({
        detail: {
          code: 'DEPENDENCY_UNAVAILABLE',
          message: 'PRIVATE_RUNTIME_INFORMATION',
        },
      }, 503)

      await expect(
        check(apiClient, requestId, 'SUPPORTS_REQUEST'),
      ).rejects.toMatchObject({
        message: 'The service is unavailable.',
        info: {
          status: 503,
          code: 'DEPENDENCY_UNAVAILABLE',
        },
      })
    })
  },
)

describe('eligibility and readiness separation', () => {
  it('does not treat policy eligibility as proof readiness', async () => {
    const fetcher = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse({
        eligible: true,
      }))
      .mockResolvedValueOnce(jsonResponse({
        detail: {
          code: 'CREDENTIAL_UNAVAILABLE',
          message: 'Credential unavailable.',
        },
      }, 409))

    const apiClient = createApiClient(
      () => 'synthetic-test-token',
      fetcher,
    )

    await expect(
      checkCorroborationEligibility(
        apiClient,
        requestId,
        'SUPPORTS_REQUEST',
      ),
    ).resolves.toEqual({ eligible: true })

    await expect(
      checkCorroborationReadiness(
        apiClient,
        requestId,
        'SUPPORTS_REQUEST',
      ),
    ).rejects.toMatchObject({
      info: {
        status: 409,
        code: 'CREDENTIAL_UNAVAILABLE',
      },
    })

    expect(fetcher).toHaveBeenCalledTimes(2)
  })
})
