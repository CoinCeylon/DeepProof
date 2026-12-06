import test from 'node:test'
import assert from 'node:assert/strict'
import { loadModule } from './loadModule.mjs'
import { jsonResponse } from './fixtures.mjs'

const { createApiClient, ApiError } = await loadModule(
  '/src/services/apiClient.ts',
)

const decode = value => value

function hasError(code, status) {
  return error => {
    assert.ok(error instanceof ApiError)
    assert.equal(error.info.code, code)
    assert.equal(error.info.status, status)
    return true
  }
}

test('Adds authentication and secure request options', async () => {
  const client = createApiClient(
    () => 'test-token',
    async (path, init) => {
      assert.equal(path, '/api/test')
      assert.equal(init.method, 'GET')
      assert.equal(init.headers.get('Authorization'), 'Bearer test-token')
      assert.equal(init.headers.get('Accept'), 'application/json')
      assert.equal(init.credentials, 'omit')
      assert.equal(init.cache, 'no-store')
      assert.equal(init.redirect, 'error')
      assert.equal(init.body, undefined)

      return jsonResponse({ ok: true })
    },
  )

  assert.deepEqual(
    await client.request('/api/test', decode),
    { ok: true },
  )
})

test('Supports an asynchronous token provider', async () => {
  const client = createApiClient(
    async () => 'async-token',
    async (_, init) => {
      assert.equal(
        init.headers.get('Authorization'),
        'Bearer async-token',
      )

      return jsonResponse({ ok: true })
    },
  )

  await client.request('/api/test', decode)
})

test('Supports unauthenticated requests', async () => {
  const client = createApiClient(
    () => {
      throw new Error('Token provider must not be called')
    },
    async (_, init) => {
      assert.equal(init.headers.has('Authorization'), false)
      return jsonResponse({ ok: true })
    },
  )

  await client.request('/api/test', decode, {
    authenticated: false,
  })
})

for (const token of [null, '', ' ', 'invalid token', 'token\n']) {
  test(`Rejects invalid token ${JSON.stringify(token)}`, async () => {
    let calls = 0

    const client = createApiClient(
      () => token,
      async () => {
        calls++
        return jsonResponse({})
      },
    )

    await assert.rejects(
      client.request('/api/test', decode),
      hasError('AUTHENTICATION_REQUIRED', 401),
    )

    assert.equal(calls, 0)
  })
}

for (const path of [
  'https://example.com/api/test',
  '//example.com/api/test',
  '/other',
  '/api/../outside',
  '/api/%2e%2e/outside',
  '/api/test#fragment',
  '/api/test\\other',
  '/api/test path',
  '/api/test\n',
]) {
  test(`Rejects invalid API path ${JSON.stringify(path)}`, async () => {
    let calls = 0

    const client = createApiClient(
      () => 'token',
      async () => {
        calls++
        return jsonResponse({})
      },
    )

    await assert.rejects(
      client.request(path, decode),
      /Invalid API path/,
    )

    assert.equal(calls, 0)
  })
}

test('Serialises JSON request bodies', async () => {
  const body = { amountMinor: 485000 }

  const client = createApiClient(
    () => 'token',
    async (_, init) => {
      assert.equal(init.method, 'POST')
      assert.equal(init.headers.get('Content-Type'), 'application/json')
      assert.deepEqual(JSON.parse(init.body), body)

      return jsonResponse({ created: true }, 201)
    },
  )

  assert.deepEqual(
    await client.request('/api/test', decode, {
      method: 'POST',
      body,
      expectedStatus: 201,
    }),
    { created: true },
  )
})

test('Rejects unexpected success status', async () => {
  const client = createApiClient(
    () => 'token',
    async () => jsonResponse({}, 200),
  )

  await assert.rejects(
    client.request('/api/test', decode, {
      expectedStatus: 201,
    }),
    hasError('UNEXPECTED_STATUS', 200),
  )
})

test('Normalises application-defined errors', async () => {
  const client = createApiClient(
    () => 'token',
    async () => jsonResponse({
      detail: {
        code: 'REQUEST_REFUSED',
        message: 'Request refused.',
        fieldErrors: {
          amount: 'Invalid amount.',
          currency: ['Unsupported currency.'],
          invalid: 123,
        },
      },
    }, 422),
  )

  await assert.rejects(
    client.request('/api/test', decode),
    error => {
      hasError('REQUEST_REFUSED', 422)(error)

      assert.equal(error.message, 'Request refused.')

      assert.deepEqual(error.info.fieldErrors, {
        amount: ['Invalid amount.'],
        currency: ['Unsupported currency.'],
      })

      return true
    },
  )
})

test('Normalises FastAPI validation errors', async () => {
  const client = createApiClient(
    () => 'token',
    async () => jsonResponse({
      detail: [
        {
          loc: ['body', 'amountMinor'],
          msg: 'Internal validation details',
          type: 'int_type',
        },
        {
          loc: ['body', 'amountMinor'],
          msg: 'Additional details',
          type: 'greater_than',
        },
        {
          loc: ['body'],
          msg: 'Invalid body',
          type: 'value_error',
        },
      ],
    }, 422),
  )

  await assert.rejects(
    client.request('/api/test', decode),
    error => {
      hasError('VALIDATION_ERROR', 422)(error)

      assert.deepEqual(error.info.fieldErrors, {
        amountMinor: ['Invalid value.', 'Invalid value.'],
        _form: ['Invalid value.'],
      })

      return true
    },
  )
})

for (const status of [401, 403, 404, 409]) {
  test(`Normalises generic HTTP ${status}`, async () => {
    const client = createApiClient(
      () => 'token',
      async () => jsonResponse({
        detail: 'Generic backend detail',
      }, status),
    )

    await assert.rejects(
      client.request('/api/test', decode),
      hasError(`HTTP_${status}`, status),
    )
  })
}

test('Does not expose internal server error messages', async () => {
  const client = createApiClient(
    () => 'token',
    async () => jsonResponse({
      detail: {
        code: 'DEPENDENCY_UNAVAILABLE',
        message: 'Private database error',
        fieldErrors: {
          database: 'Private database details',
        },
      },
    }, 503),
  )

  await assert.rejects(
    client.request('/api/test', decode),
    error => {
      hasError('DEPENDENCY_UNAVAILABLE', 503)(error)
      assert.equal(error.message, 'The service is unavailable.')
      assert.equal(error.info.fieldErrors, undefined)
      return true
    },
  )
})

test('Normalises network failures without retrying', async () => {
  let calls = 0

  const client = createApiClient(
    () => 'token',
    async () => {
      calls++
      throw new TypeError('Network unavailable')
    },
  )

  await assert.rejects(
    client.request('/api/test', decode),
    hasError('NETWORK_ERROR', 0),
  )

  assert.equal(calls, 1)
})

test('Rejects malformed JSON success responses', async () => {
  const client = createApiClient(
    () => 'token',
    async () => new Response('{invalid JSON', {
      status: 200,
    }),
  )

  await assert.rejects(
    client.request('/api/test', decode),
    hasError('INVALID_RESPONSE', 200),
  )
})

test('Normalises decoder failures', async () => {
  const client = createApiClient(
    () => 'token',
    async () => jsonResponse({ invalid: true }),
  )

  await assert.rejects(
    client.request('/api/test', () => {
      throw new Error('Invalid response')
    }),
    hasError('INVALID_RESPONSE', 200),
  )
})

test('Does not fetch when already aborted', async () => {
  const controller = new AbortController()
  controller.abort()

  let calls = 0

  const client = createApiClient(
    () => 'token',
    async () => {
      calls++
      return jsonResponse({})
    },
  )

  await assert.rejects(
    client.request('/api/test', decode, {
      signal: controller.signal,
    }),
    { name: 'AbortError' },
  )

  assert.equal(calls, 0)
})

test('Checks cancellation after token retrieval', async () => {
  const controller = new AbortController()

  let calls = 0

  const client = createApiClient(
    async () => {
      controller.abort()
      return 'token'
    },
    async () => {
      calls++
      return jsonResponse({})
    },
  )

  await assert.rejects(
    client.request('/api/test', decode, {
      signal: controller.signal,
    }),
    { name: 'AbortError' },
  )

  assert.equal(calls, 0)
})

test('Passes the cancellation signal to fetch', async () => {
  const controller = new AbortController()

  const client = createApiClient(
    () => 'token',
    async (_, init) => {
      assert.equal(init.signal, controller.signal)
      return jsonResponse({})
    },
  )

  await client.request('/api/test', decode, {
    signal: controller.signal,
  })
})

test('Rejects responses received after cancellation', async () => {
  const controller = new AbortController()

  const client = createApiClient(
    () => 'token',
    async () => {
      controller.abort()
      return jsonResponse({ ok: true })
    },
  )

  await assert.rejects(
    client.request('/api/test', decode, {
      signal: controller.signal,
    }),
    { name: 'AbortError' },
  )
})
