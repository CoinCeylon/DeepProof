import test from 'node:test'
import assert from 'node:assert/strict'
import { loadModule } from './loadModule.mjs'
import { jsonResponse } from './fixtures.mjs'

const {
  selectDemoSession,
  getDemoIdentity,
  revokeDemoSession,
} = await loadModule('/src/services/authService.ts')

const { ApiError } = await loadModule(
  '/src/services/apiClient.ts',
)

const selection = {
  userId: 'alex',
  deviceId: 'device_alex',
}

const identity = {
  ...selection,
  simulated: true,
}

const session = {
  ...identity,
  accessToken: 'test-access-token',
  tokenType: 'Bearer',
  expiresIn: 3600,
}

function signal() {
  return new AbortController().signal
}

function hasError(code, status) {
  return error => {
    assert.ok(error instanceof ApiError)
    assert.equal(error.info.code, code)
    assert.equal(error.info.status, status)
    return true
  }
}

function mockFetch(t, implementation) {
  return t.mock.method(
    globalThis,
    'fetch',
    implementation,
  )
}

// --------------------------------------------------
// Session selection
// --------------------------------------------------

test('Selects an initial demo session without authentication', async t => {
  const requestSignal = signal()

  const fetchMock = mockFetch(t, async (path, init) => {
    assert.equal(path, '/api/demo/session')
    assert.equal(init.method, 'POST')
    assert.equal(init.headers.has('Authorization'), false)
    assert.equal(
      init.headers.get('Content-Type'),
      'application/json',
    )
    assert.deepEqual(JSON.parse(init.body), selection)
    assert.equal(init.signal, requestSignal)

    return jsonResponse(session)
  })

  assert.deepEqual(
    await selectDemoSession(
      selection,
      null,
      requestSignal,
    ),
    session,
  )

  assert.equal(fetchMock.mock.callCount(), 1)
})

test('Includes the previous token when switching sessions', async t => {
  const fetchMock = mockFetch(t, async (path, init) => {
    assert.equal(path, '/api/demo/session')
    assert.equal(init.method, 'POST')
    assert.equal(
      init.headers.get('Authorization'),
      'Bearer previous-token',
    )
    assert.deepEqual(JSON.parse(init.body), selection)

    return jsonResponse(session)
  })

  assert.deepEqual(
    await selectDemoSession(
      selection,
      'previous-token',
      signal(),
    ),
    session,
  )

  assert.equal(fetchMock.mock.callCount(), 1)
})

test('Rejects a mismatched session user identity', async t => {
  mockFetch(t, async () => jsonResponse({
    ...session,
    userId: 'another-user',
  }))

  await assert.rejects(
    selectDemoSession(selection, null, signal()),
    hasError('INVALID_RESPONSE', 200),
  )
})

test('Rejects a mismatched session device identity', async t => {
  mockFetch(t, async () => jsonResponse({
    ...session,
    deviceId: 'another-device',
  }))

  await assert.rejects(
    selectDemoSession(selection, null, signal()),
    hasError('INVALID_RESPONSE', 200),
  )
})

test('Rejects an unexpected session success status', async t => {
  mockFetch(t, async () => jsonResponse(session, 201))

  await assert.rejects(
    selectDemoSession(selection, null, signal()),
    hasError('UNEXPECTED_STATUS', 201),
  )
})

// --------------------------------------------------
// Session response validation
// --------------------------------------------------

for (const field of Object.keys(session)) {
  test(`Rejects a session missing ${field}`, async t => {
    const invalid = { ...session }
    delete invalid[field]

    mockFetch(t, async () => jsonResponse(invalid))

    await assert.rejects(
      selectDemoSession(selection, null, signal()),
      hasError('INVALID_RESPONSE', 200),
    )
  })
}

for (const value of [
  null,
  [],
  '',
  'invalid',
  123,
]) {
  test(`Rejects malformed session ${JSON.stringify(value)}`, async t => {
    mockFetch(t, async () => jsonResponse(value))

    await assert.rejects(
      selectDemoSession(selection, null, signal()),
      hasError('INVALID_RESPONSE', 200),
    )
  })
}

for (const value of [
  '',
  ' ',
  'invalid token',
  'token\n',
  'a'.repeat(257),
  null,
  123,
]) {
  test(`Rejects invalid access token ${JSON.stringify(value)}`, async t => {
    mockFetch(t, async () => jsonResponse({
      ...session,
      accessToken: value,
    }))

    await assert.rejects(
      selectDemoSession(selection, null, signal()),
      hasError('INVALID_RESPONSE', 200),
    )
  })
}

test('Accepts a 256-character access token', async t => {
  const response = {
    ...session,
    accessToken: 'a'.repeat(256),
  }

  mockFetch(t, async () => jsonResponse(response))

  assert.deepEqual(
    await selectDemoSession(selection, null, signal()),
    response,
  )
})

for (const value of [
  'bearer',
  'Basic',
  '',
  null,
]) {
  test(`Rejects invalid token type ${JSON.stringify(value)}`, async t => {
    mockFetch(t, async () => jsonResponse({
      ...session,
      tokenType: value,
    }))

    await assert.rejects(
      selectDemoSession(selection, null, signal()),
      hasError('INVALID_RESPONSE', 200),
    )
  })
}

for (const value of [
  0,
  -1,
  1.5,
  '3600',
  true,
  null,
  Number.MAX_SAFE_INTEGER + 1,
]) {
  test(`Rejects invalid expiry ${JSON.stringify(value)}`, async t => {
    mockFetch(t, async () => jsonResponse({
      ...session,
      expiresIn: value,
    }))

    await assert.rejects(
      selectDemoSession(selection, null, signal()),
      hasError('INVALID_RESPONSE', 200),
    )
  })
}

for (const value of [false, 'true', 1, null]) {
  test(`Rejects invalid simulated mode ${JSON.stringify(value)}`, async t => {
    mockFetch(t, async () => jsonResponse({
      ...session,
      simulated: value,
    }))

    await assert.rejects(
      selectDemoSession(selection, null, signal()),
      hasError('INVALID_RESPONSE', 200),
    )
  })
}

// --------------------------------------------------
// Identity retrieval
// --------------------------------------------------

test('Retrieves the authenticated demo identity', async t => {
  const requestSignal = signal()

  const fetchMock = mockFetch(t, async (path, init) => {
    assert.equal(path, '/api/demo/session')
    assert.equal(init.method, 'GET')
    assert.equal(
      init.headers.get('Authorization'),
      'Bearer test-access-token',
    )
    assert.equal(init.body, undefined)
    assert.equal(init.signal, requestSignal)

    return jsonResponse(identity)
  })

  assert.deepEqual(
    await getDemoIdentity(
      session.accessToken,
      requestSignal,
    ),
    identity,
  )

  assert.equal(fetchMock.mock.callCount(), 1)
})

test('Does not expose additional identity response fields', async t => {
  mockFetch(t, async () => jsonResponse({
    ...identity,
    accessToken: 'unexpected-token',
    extraField: 'unexpected-value',
  }))

  assert.deepEqual(
    await getDemoIdentity(session.accessToken, signal()),
    identity,
  )
})

for (const field of Object.keys(identity)) {
  test(`Rejects an identity missing ${field}`, async t => {
    const invalid = { ...identity }
    delete invalid[field]

    mockFetch(t, async () => jsonResponse(invalid))

    await assert.rejects(
      getDemoIdentity(session.accessToken, signal()),
      hasError('INVALID_RESPONSE', 200),
    )
  })
}

for (const field of ['userId', 'deviceId']) {
  for (const value of ['', ' ', null, 123]) {
    test(`Rejects invalid identity ${field}: ${JSON.stringify(value)}`, async t => {
      mockFetch(t, async () => jsonResponse({
        ...identity,
        [field]: value,
      }))

      await assert.rejects(
        getDemoIdentity(session.accessToken, signal()),
        hasError('INVALID_RESPONSE', 200),
      )
    })
  }
}

// --------------------------------------------------
// Session revocation
// --------------------------------------------------

test('Revokes the authenticated demo session', async t => {
  const requestSignal = signal()

  const fetchMock = mockFetch(t, async (path, init) => {
    assert.equal(path, '/api/demo/session')
    assert.equal(init.method, 'DELETE')
    assert.equal(
      init.headers.get('Authorization'),
      'Bearer test-access-token',
    )
    assert.equal(init.body, undefined)
    assert.equal(init.signal, requestSignal)

    return jsonResponse({ signedOut: true })
  })

  assert.deepEqual(
    await revokeDemoSession(
      session.accessToken,
      requestSignal,
    ),
    { signedOut: true },
  )

  assert.equal(fetchMock.mock.callCount(), 1)
})

for (const value of [
  {},
  null,
  { signedOut: false },
  { signedOut: 'true' },
  { signedOut: 1 },
]) {
  test(`Rejects invalid sign-out response ${JSON.stringify(value)}`, async t => {
    mockFetch(t, async () => jsonResponse(value))

    await assert.rejects(
      revokeDemoSession(session.accessToken, signal()),
      hasError('INVALID_RESPONSE', 200),
    )
  })
}

test('Rejects unexpected revocation success status', async t => {
  mockFetch(t, async () => new Response(null, {
    status: 204,
  }))

  await assert.rejects(
    revokeDemoSession(session.accessToken, signal()),
    hasError('UNEXPECTED_STATUS', 204),
  )
})

// --------------------------------------------------
// Error propagation and cancellation
// --------------------------------------------------

const operations = [
  [
    'session selection',
    requestSignal => selectDemoSession(
      selection,
      null,
      requestSignal,
    ),
  ],
  [
    'identity retrieval',
    requestSignal => getDemoIdentity(
      session.accessToken,
      requestSignal,
    ),
  ],
  [
    'session revocation',
    requestSignal => revokeDemoSession(
      session.accessToken,
      requestSignal,
    ),
  ],
]

for (const [name, operation] of operations) {
  for (const status of [401, 403, 409, 503]) {
    test(`${name} propagates HTTP ${status}`, async t => {
      mockFetch(t, async () => jsonResponse({
        detail: 'Request refused.',
      }, status))

      await assert.rejects(
        operation(signal()),
        hasError(`HTTP_${status}`, status),
      )
    })
  }

  test(`${name} propagates network failure`, async t => {
    const fetchMock = mockFetch(t, async () => {
      throw new TypeError('Network unavailable')
    })

    await assert.rejects(
      operation(signal()),
      hasError('NETWORK_ERROR', 0),
    )

    assert.equal(fetchMock.mock.callCount(), 1)
  })

  test(`${name} does not fetch after cancellation`, async t => {
    const controller = new AbortController()
    controller.abort()

    const fetchMock = mockFetch(t, async () => {
      throw new Error('Fetch must not be called')
    })

    await assert.rejects(
      operation(controller.signal),
      { name: 'AbortError' },
    )

    assert.equal(fetchMock.mock.callCount(), 0)
  })

  test(`${name} rejects a response received after cancellation`, async t => {
    const controller = new AbortController()

    mockFetch(t, async () => {
      controller.abort()
      return jsonResponse(session)
    })

    await assert.rejects(
      operation(controller.signal),
      { name: 'AbortError' },
    )
  })
}
