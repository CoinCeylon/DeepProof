import test from 'node:test'
import assert from 'node:assert/strict'
import { loadModule } from './loadModule.mjs'

import {
  requestId,
  createInput,
  creationResponse,
  myRequests,
  requestDetails,
  waitingStatus,
  earlyCorroboration,
  cancellationResponse,
  cancelledMyRequests,
  cancelledRequestDetails,
  cancelledWaitingStatus,
  jsonResponse,
} from './fixtures.mjs'

const { createApiClient } = await loadModule(
  '/src/services/apiClient.ts',
)

const { createRequestService } = await loadModule(
  '/src/services/requestService.ts',
)

function setup(response, status = 200) {
  const calls = []
  const controller = new AbortController()

  const client = createApiClient(
    () => 'test-token',
    async (path, init) => {
      calls.push({ path, init })
      return jsonResponse(response, status)
    },
  )

  return {
    service: createRequestService(client),
    signal: controller.signal,
    controller,
    calls,
  }
}

function checkCall(context, path, method, body) {
  assert.equal(context.calls.length, 1)

  const call = context.calls[0]

  assert.equal(call.path, path)
  assert.equal(call.init.method, method)
  assert.equal(call.init.signal, context.signal)
  assert.equal(
    call.init.headers.get('Authorization'),
    'Bearer test-token',
  )

  if (body === undefined) {
    assert.equal(call.init.body, undefined)
    assert.equal(call.init.headers.has('Content-Type'), false)
  } else {
    assert.deepEqual(JSON.parse(call.init.body), body)
    assert.equal(
      call.init.headers.get('Content-Type'),
      'application/json',
    )
  }
}

test('Creates a request using POST and HTTP 201', async () => {
  const context = setup(creationResponse, 201)

  const result = await context.service.createRequest(
    createInput,
    context.signal,
  )

  assert.deepEqual(result, creationResponse)

  checkCall(context, '/api/requests', 'POST', createInput)
})

test('Retrieves the authenticated user request list', async () => {
  const context = setup(myRequests)

  const result = await context.service.getMyRequests(
    context.signal,
  )

  assert.deepEqual(result, myRequests)

  checkCall(context, '/api/requests', 'GET')
})

test('Retrieves request details', async () => {
  const context = setup(requestDetails)

  const result = await context.service.getRequestDetails(
    requestId,
    context.signal,
  )

  assert.deepEqual(result, requestDetails)

  checkCall(context, `/api/requests/${requestId}`, 'GET')
})

test('Retrieves authoritative waiting status', async () => {
  const context = setup(waitingStatus)

  const result = await context.service.getWaitingStatus(
    requestId,
    context.signal,
  )

  assert.deepEqual(result, {
    ...waitingStatus,
    canCancel: false,
    canRequestEarlyCorroboration: false,
  })

  checkCall(
    context,
    `/api/requests/${requestId}/status`,
    'GET',
  )
})

test('Requests early corroboration without a body', async () => {
  const context = setup(earlyCorroboration)

  const result = await context.service.requestEarlyCorroboration(
    requestId,
    context.signal,
  )

  assert.deepEqual(result, earlyCorroboration)

  checkCall(
    context,
    `/api/requests/${requestId}/early-corroboration`,
    'POST',
  )
})

test('Rejects incorrect creation success status', async () => {
  const context = setup(creationResponse, 200)

  await assert.rejects(
    context.service.createRequest(createInput, context.signal),
    error => error.info?.code === 'UNEXPECTED_STATUS',
  )
})

const differentId =
  'req_aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee'

test('Rejects mismatched request details identity', async () => {
  const context = setup({
    ...requestDetails,
    request: {
      ...requestDetails.request,
      requestId: differentId,
    },
  })

  await assert.rejects(
    context.service.getRequestDetails(requestId, context.signal),
    error => error.info?.code === 'INVALID_RESPONSE',
  )
})

test('Rejects mismatched waiting status identity', async () => {
  const context = setup({
    ...waitingStatus,
    requestId: differentId,
  })

  await assert.rejects(
    context.service.getWaitingStatus(requestId, context.signal),
    error => error.info?.code === 'INVALID_RESPONSE',
  )
})

test('Rejects mismatched early corroboration identity', async () => {
  const context = setup({
    ...earlyCorroboration,
    requestId: differentId,
  })

  await assert.rejects(
    context.service.requestEarlyCorroboration(
      requestId,
      context.signal,
    ),
    error => error.info?.code === 'INVALID_RESPONSE',
  )
})

for (const method of [
  'getRequestDetails',
  'getWaitingStatus',
  'requestEarlyCorroboration',
  'cancelRequest',
]) {
  test(`${method} rejects invalid request IDs before fetch`, () => {
    const context = setup({})

    assert.throws(() => context.service[method](
      '../invalid',
      context.signal,
    ))

    assert.equal(context.calls.length, 0)
  })
}

test('Propagates request access refusal', async () => {
  const context = setup({
    detail: {
      code: 'REQUEST_NOT_FOUND',
      message: 'Request not found.',
    },
  }, 404)

  await assert.rejects(
    context.service.getRequestDetails(requestId, context.signal),
    error => (
      error.info?.status === 404 &&
      error.info?.code === 'REQUEST_NOT_FOUND'
    ),
  )
})

test('Propagates early corroboration conflict', async () => {
  const context = setup({
    detail: {
      code: 'CORROBORATION_UNAVAILABLE',
      message: 'Early corroboration is unavailable.',
    },
  }, 409)

  await assert.rejects(
    context.service.requestEarlyCorroboration(
      requestId,
      context.signal,
    ),
    error => error.info?.status === 409,
  )

  assert.equal(context.calls.length, 1)
})

test('Rejects malformed request list responses', async () => {
  const context = setup({ requests: [{}] })

  await assert.rejects(
    context.service.getMyRequests(context.signal),
    error => error.info?.code === 'INVALID_RESPONSE',
  )
})

test('Does not retrieve requests after cancellation', async () => {
  const context = setup(myRequests)
  context.controller.abort()

  await assert.rejects(
    context.service.getMyRequests(context.signal),
    { name: 'AbortError' },
  )

  assert.equal(context.calls.length, 0)
})


const noncanonicalRequestIds = [
  [
    'uppercase UUID hex',
    'req_' + requestId.slice(4).toUpperCase(),
  ],
  [
    'mixed-case UUID hex',
    'req_12345678-1234-4234-8234-123456789Abc',
  ],
  [
    'uppercase prefix',
    'REQ_' + requestId.slice(4),
  ],
]

for (const method of [
  'getRequestDetails',
  'getWaitingStatus',
  'requestEarlyCorroboration',
]) {
  for (const [label, invalidId] of noncanonicalRequestIds) {
    test(`${method} rejects ${label} before fetch`, () => {
      const context = setup({})

      assert.throws(
        () => context.service[method](
          invalidId,
          context.signal,
        ),
        /Invalid request ID/,
      )

      assert.equal(context.calls.length, 0)
    })
  }
}



// Cancellation API service tests.

// 1. Authenticated bodyless cancellation request.

test('Cancels a request using authenticated bodyless POST', async () => {
  const context = setup(cancellationResponse)

  const result = await context.service.cancelRequest(
    requestId,
    context.signal,
  )

  assert.deepEqual(result, cancellationResponse)

  checkCall(
    context,
    `/api/requests/${requestId}/cancel`,
    'POST',
  )
})

// 2. Authoritative cancellation response validation.

test('Rejects mismatched cancellation request identity', async () => {
  const context = setup({
    ...cancellationResponse,
    requestId: differentId,
  })

  await assert.rejects(
    context.service.cancelRequest(requestId, context.signal),
    error => error.info?.code === 'INVALID_RESPONSE',
  )

  assert.equal(context.calls.length, 1)
})

for (const field of Object.keys(cancellationResponse)) {
  test(`Rejects cancellation response missing ${field}`, async () => {
    const malformed = structuredClone(cancellationResponse)

    delete malformed[field]

    const context = setup(malformed)

    await assert.rejects(
      context.service.cancelRequest(requestId, context.signal),
      error => error.info?.code === 'INVALID_RESPONSE',
    )

    assert.equal(context.calls.length, 1)
  })
}

test('Rejects malformed cancellation response', async () => {
  const context = setup(null)

  await assert.rejects(
    context.service.cancelRequest(requestId, context.signal),
    error => error.info?.code === 'INVALID_RESPONSE',
  )
})

// 3. HTTP success status enforcement.

for (const status of [201, 202]) {
  test(`Rejects unexpected cancellation HTTP ${status}`, async () => {
    const context = setup(cancellationResponse, status)

    await assert.rejects(
      context.service.cancelRequest(requestId, context.signal),
      error => error.info?.code === 'UNEXPECTED_STATUS',
    )

    assert.equal(context.calls.length, 1)
  })
}

// 4. Backend refusal and dependency error propagation.

const cancellationErrors = [
  [401, 'AUTHENTICATION_REQUIRED'],
  [403, 'CANCELLATION_FORBIDDEN'],
  [404, 'RESOURCE_NOT_FOUND'],
  [409, 'LIFECYCLE_CONFLICT'],
  [422, 'VALIDATION_ERROR'],
  [500, 'INTERNAL_ERROR'],
  [503, 'DEPENDENCY_UNAVAILABLE'],
  [503, 'DATABASE_UNAVAILABLE'],
]

for (const [status, code] of cancellationErrors) {
  test(`Propagates cancellation HTTP ${status} ${code}`, async () => {
    const context = setup({
      detail: {
        code,
        message: 'Cancellation was not accepted.',
      },
    }, status)

    await assert.rejects(
      context.service.cancelRequest(requestId, context.signal),
      error => (
        error.info?.status === status &&
        error.info?.code === code
      ),
    )

    // Cancellation must never be automatically retried.

    assert.equal(context.calls.length, 1)
  })
}

// 5. Authentication is mandatory.

test('Does not submit cancellation without authentication', async () => {
  const calls = []

  const client = createApiClient(
    () => null,
    async (path, init) => {
      calls.push({ path, init })

      return jsonResponse(cancellationResponse)
    },
  )

  const service = createRequestService(client)

  await assert.rejects(
    service.cancelRequest(
      requestId,
      new AbortController().signal,
    ),
    error => error.info?.status === 401,
  )

  assert.equal(calls.length, 0)
})

// 6. Caller cancellation before transmission.

test('Does not submit request cancellation after abort', async () => {
  const context = setup(cancellationResponse)

  context.controller.abort()

  await assert.rejects(
    context.service.cancelRequest(requestId, context.signal),
    { name: 'AbortError' },
  )

  assert.equal(context.calls.length, 0)
})

// 7. Caller cancellation while response is pending.

test('Rejects cancellation response received after abort', async () => {
  const controller = new AbortController()

  let resolveResponse
  let notifyStarted

  const responsePending = new Promise(resolve => {
    resolveResponse = resolve
  })

  const fetchStarted = new Promise(resolve => {
    notifyStarted = resolve
  })

  const calls = []

  const client = createApiClient(
    () => 'test-token',
    async (path, init) => {
      calls.push({ path, init })

      notifyStarted()

      return responsePending
    },
  )

  const service = createRequestService(client)

  const pending = service.cancelRequest(
    requestId,
    controller.signal,
  )

  const rejected = assert.rejects(
    pending,
    { name: 'AbortError' },
  )

  await fetchStarted

  controller.abort()

  resolveResponse(jsonResponse(cancellationResponse))

  await rejected

  assert.equal(calls.length, 1)
})

// 8. Network failure must not cause automatic resubmission.

test('Does not retry cancellation after network failure', async () => {
  const calls = []

  const client = createApiClient(
    () => 'test-token',
    async (path, init) => {
      calls.push({ path, init })

      throw new TypeError('Network unavailable.')
    },
  )

  const service = createRequestService(client)

  await assert.rejects(
    service.cancelRequest(
      requestId,
      new AbortController().signal,
    ),
    error => error.info?.code === 'NETWORK_ERROR',
  )

  assert.equal(calls.length, 1)
})

// 9. Repeated explicit cancellation preserves server metadata.

test('Returns original metadata on repeated explicit cancellation', async () => {
  const context = setup(cancellationResponse)

  const first = await context.service.cancelRequest(
    requestId,
    context.signal,
  )

  const second = await context.service.cancelRequest(
    requestId,
    context.signal,
  )

  assert.deepEqual(first, cancellationResponse)
  assert.deepEqual(second, first)

  assert.equal(context.calls.length, 2)

  for (const call of context.calls) {
    assert.equal(
      call.path,
      `/api/requests/${requestId}/cancel`,
    )

    assert.equal(call.init.method, 'POST')
    assert.equal(call.init.body, undefined)
  }
})

// 10. Cancelled requests remain retrievable.

test('Retrieves cancelled requests in request history', async () => {
  const context = setup(cancelledMyRequests)

  const result = await context.service.getMyRequests(
    context.signal,
  )

  assert.deepEqual(result, cancelledMyRequests)

  checkCall(context, '/api/requests', 'GET')
})

test('Retrieves cancelled request details', async () => {
  const context = setup(cancelledRequestDetails)

  const result = await context.service.getRequestDetails(
    requestId,
    context.signal,
  )

  assert.deepEqual(result, cancelledRequestDetails)

  checkCall(
    context,
    `/api/requests/${requestId}`,
    'GET',
  )
})

test('Retrieves authoritative cancelled waiting status', async () => {
  const context = setup(cancelledWaitingStatus)

  const result = await context.service.getWaitingStatus(
    requestId,
    context.signal,
  )

  assert.deepEqual(result, {
    ...cancelledWaitingStatus,
    canCancel: false,
    canRequestEarlyCorroboration: false,
  })

  checkCall(
    context,
    `/api/requests/${requestId}/status`,
    'GET',
  )
})

// 11. Contradictory cancellation status must fail closed.

test('Rejects cancelled waiting status with verification outcome', async () => {
  const context = setup({
    ...cancelledWaitingStatus,
    outcome: 'DIRECTLY_AUTHORISED',
  })

  await assert.rejects(
    context.service.getWaitingStatus(requestId, context.signal),
    error => error.info?.code === 'INVALID_RESPONSE',
  )
})

test('Rejects cancelled request details with issued challenge', async () => {
  const context = setup({
    ...cancelledRequestDetails,
    challenge: {
      ...cancelledRequestDetails.challenge,
      state: 'issued',
    },
  })

  await assert.rejects(
    context.service.getRequestDetails(requestId, context.signal),
    error => error.info?.code === 'INVALID_RESPONSE',
  )
})
