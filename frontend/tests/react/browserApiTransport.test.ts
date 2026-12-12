
import {
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  createApiClient,
} from '../../src/services/apiClient'

const CONTEXT = 'a'.repeat(64)
const REPLACEMENT = 'b'.repeat(64)

const decode = (value: unknown) => value

function setup(
  context: string | null = CONTEXT,
) {
  const tokenProvider = vi.fn(
    () => 'legacy-token',
  )

  const contextProvider = vi.fn(
    (): string | null => context,
  )

  const fetcher = vi.fn(
    async (
      _input: RequestInfo | URL,
      _init?: RequestInit,
    ) => new Response(
      JSON.stringify({ ok: true }),
      {
        status: 200,
        headers: {
          'Content-Type': 'application/json',
        },
      },
    ),
  )

  const client = createApiClient(
    tokenProvider,
    fetcher,
    {
      mode: 'browser',
      getSessionContext: contextProvider,
    },
  )

  function requestInit() {
    const call = fetcher.mock.calls[0]

    if (!call || !call[1]) {
      throw new Error('Request was not sent.')
    }

    return call[1]
  }

  return {
    client,
    fetcher,
    tokenProvider,
    contextProvider,
    requestInit,
  }
}

describe('Browser API transport', () => {
  it('uses same-origin cookie credentials', async () => {
    const test = setup()

    await test.client.request(
      '/api/account/identity',
      decode,
    )

    expect(
      test.requestInit().credentials,
    ).toBe('same-origin')
  })

  it('sends the explicit browser header', async () => {
    const test = setup()

    await test.client.request(
      '/api/account/identity',
      decode,
    )

    const headers = new Headers(
      test.requestInit().headers,
    )

    expect(
      headers.get('X-DeepProof-Browser'),
    ).toBe('1')
  })

  it('sends the current session context', async () => {
    const test = setup()

    await test.client.request(
      '/api/account/identity',
      decode,
    )

    const headers = new Headers(
      test.requestInit().headers,
    )

    expect(
      headers.get(
        'X-DeepProof-Session-Context',
      ),
    ).toBe(CONTEXT)
  })

  it('never sends a Bearer token in browser mode', async () => {
    const test = setup()

    await test.client.request(
      '/api/account/identity',
      decode,
    )

    const headers = new Headers(
      test.requestInit().headers,
    )

    expect(
      headers.has('Authorization'),
    ).toBe(false)

    expect(
      test.tokenProvider,
    ).not.toHaveBeenCalled()
  })

  it('rejects missing session context before fetching', async () => {
    const test = setup(null)

    await expect(
      test.client.request(
        '/api/account/identity',
        decode,
      ),
    ).rejects.toMatchObject({
      info: {
        code: 'AUTHENTICATION_REQUIRED',
      },
    })

    expect(
      test.fetcher,
    ).not.toHaveBeenCalled()
  })

  it('rejects malformed session context', async () => {
    const test = setup('invalid-context')

    await expect(
      test.client.request(
        '/api/account/identity',
        decode,
      ),
    ).rejects.toMatchObject({
      info: {
        code: 'AUTHENTICATION_REQUIRED',
      },
    })

    expect(
      test.fetcher,
    ).not.toHaveBeenCalled()
  })

  it('supports context-free login', async () => {
    const test = setup(null)

    await test.client.request(
      '/api/auth/login',
      decode,
      {
        method: 'POST',
        authenticated: false,
        body: {
          email: 'test@example.com',
          password: 'test-password',
        },
      },
    )

    const headers = new Headers(
      test.requestInit().headers,
    )

    expect(
      headers.get('X-DeepProof-Browser'),
    ).toBe('1')

    expect(
      headers.has(
        'X-DeepProof-Session-Context',
      ),
    ).toBe(false)

    expect(
      test.contextProvider,
    ).not.toHaveBeenCalled()
  })

  it('supports initial session restoration', async () => {
    const test = setup(null)

    await test.client.request(
      '/api/auth/session',
      decode,
      {
        method: 'GET',
        authenticated: false,
      },
    )

    expect(
      test.requestInit().credentials,
    ).toBe('same-origin')
  })

  it('supports public account registration', async () => {
    const test = setup(null)

    await test.client.request(
      '/api/auth/register',
      decode,
      {
        method: 'POST',
        authenticated: false,
        body: {},
      },
    )

    expect(
      test.fetcher,
    ).toHaveBeenCalledTimes(1)
  })

  it('rejects context-free protected requests', async () => {
    const test = setup(null)

    await expect(
      test.client.request(
        '/api/requests',
        decode,
        {
          method: 'POST',
          authenticated: false,
          body: {},
        },
      ),
    ).rejects.toMatchObject({
      info: {
        code: 'AUTHENTICATION_REQUIRED',
      },
    })

    expect(
      test.fetcher,
    ).not.toHaveBeenCalled()
  })

  it('rejects context-free logout', async () => {
    const test = setup(null)

    await expect(
      test.client.request(
        '/api/auth/session',
        decode,
        {
          method: 'DELETE',
          authenticated: false,
        },
      ),
    ).rejects.toMatchObject({
      info: {
        code: 'AUTHENTICATION_REQUIRED',
      },
    })

    expect(
      test.fetcher,
    ).not.toHaveBeenCalled()
  })

  it('reads the replacement context after rotation', async () => {
    const test = setup()

    await test.client.request(
      '/api/account/identity',
      decode,
    )

    test.contextProvider.mockReturnValue(
      REPLACEMENT,
    )

    await test.client.request(
      '/api/account/identity',
      decode,
    )

    expect(
      test.fetcher,
    ).toHaveBeenCalledTimes(2)

    const secondCall =
      test.fetcher.mock.calls[1]

    if (!secondCall || !secondCall[1]) {
      throw new Error(
        'Replacement-context request was not sent.',
      )
    }

    const second = secondCall[1]

    expect(
      new Headers(second.headers).get(
        'X-DeepProof-Session-Context',
      ),
    ).toBe(REPLACEMENT)
  })

  it('preserves default Bearer authentication', async () => {
    const test = setup()

    const legacy = createApiClient(
      test.tokenProvider,
      test.fetcher,
    )

    await legacy.request(
      '/api/account/identity',
      decode,
    )

    const init = test.requestInit()
    const headers = new Headers(init.headers)

    expect(init.credentials).toBe('omit')

    expect(
      headers.get('Authorization'),
    ).toBe('Bearer legacy-token')

    expect(
      headers.has('X-DeepProof-Browser'),
    ).toBe(false)
  })

  it('rejects external API URLs', async () => {
    const test = setup()

    await expect(
      test.client.request(
        'https://foreign.example/api/account/identity',
        decode,
      ),
    ).rejects.toThrow('Invalid API path.')

    expect(
      test.fetcher,
    ).not.toHaveBeenCalled()
  })

  it('preserves redirect and cache protection', async () => {
    const test = setup()

    await test.client.request(
      '/api/account/identity',
      decode,
    )

    const init = test.requestInit()

    expect(init.redirect).toBe('error')
    expect(init.cache).toBe('no-store')
  })

  it('does not send an already aborted request', async () => {
    const test = setup()
    const controller = new AbortController()

    controller.abort()

    await expect(
      test.client.request(
        '/api/account/identity',
        decode,
        {
          signal: controller.signal,
        },
      ),
    ).rejects.toThrow()

    expect(
      test.fetcher,
    ).not.toHaveBeenCalled()
  })

  it('preserves server stale-context errors', async () => {
    const test = setup()

    test.fetcher.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          detail: {
            code: 'SESSION_CONTEXT_CHANGED',
            message: 'Browser session has changed.',
          },
        }),
        { status: 409 },
      ),
    )

    await expect(
      test.client.request(
        '/api/account/identity',
        decode,
      ),
    ).rejects.toMatchObject({
      info: {
        code: 'SESSION_CONTEXT_CHANGED',
        status: 409,
      },
    })
  })
})
