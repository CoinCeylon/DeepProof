import test from 'node:test'
import assert from 'node:assert/strict'
import { loadModule } from './loadModule.mjs'

import {
  challengeId,
  inboxResponse,
  challengeDetails,
  jsonResponse,
} from './fixtures.mjs'

const { createApiClient } = await loadModule(
  '/src/services/apiClient.ts',
)

const { createChallengeService } = await loadModule(
  '/src/services/challengeService.ts',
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
    service: createChallengeService(client),
    signal: controller.signal,
    controller,
    calls,
  }
}

function checkCall(context, path) {
  assert.equal(context.calls.length, 1)

  const call = context.calls[0]

  assert.equal(call.path, path)
  assert.equal(call.init.method, 'GET')
  assert.equal(call.init.body, undefined)
  assert.equal(call.init.signal, context.signal)

  assert.equal(
    call.init.headers.get('Authorization'),
    'Bearer test-token',
  )
}

test('Retrieves the challenge inbox', async () => {
  const context = setup(inboxResponse)

  const result = await context.service.getInbox(
    context.signal,
  )

  assert.deepEqual(result, inboxResponse)

  checkCall(context, '/api/challenges/inbox')
})

test('Retrieves authorised challenge details', async () => {
  const context = setup(challengeDetails)

  const result = await context.service.getChallengeDetails(
    challengeId,
    context.signal,
  )

  assert.deepEqual(result, challengeDetails)

  checkCall(context, `/api/challenges/${challengeId}`)
})

test('Accepts an empty challenge inbox', async () => {
  const context = setup({ challenges: [] })

  assert.deepEqual(
    await context.service.getInbox(context.signal),
    { challenges: [] },
  )
})

test('Rejects mismatched challenge identity', async () => {
  const context = setup({
    ...challengeDetails,
    challengeId: 'ch_aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee',
  })

  await assert.rejects(
    context.service.getChallengeDetails(
      challengeId,
      context.signal,
    ),
    error => error.info?.code === 'INVALID_RESPONSE',
  )
})

test('Rejects invalid challenge ID before fetch', () => {
  const context = setup({})

  assert.throws(() => context.service.getChallengeDetails(
    '../invalid',
    context.signal,
  ))

  assert.equal(context.calls.length, 0)
})

test('Rejects malformed inbox responses', async () => {
  const context = setup({
    challenges: [{}],
  })

  await assert.rejects(
    context.service.getInbox(context.signal),
    error => error.info?.code === 'INVALID_RESPONSE',
  )
})

test('Rejects non-issued challenge details', async () => {
  const context = setup({
    ...challengeDetails,
    state: 'used',
  })

  await assert.rejects(
    context.service.getChallengeDetails(
      challengeId,
      context.signal,
    ),
    error => error.info?.code === 'INVALID_RESPONSE',
  )
})

test('Propagates challenge access refusal', async () => {
  const context = setup({
    detail: {
      code: 'CHALLENGE_NOT_FOUND',
      message: 'Challenge not found.',
    },
  }, 404)

  await assert.rejects(
    context.service.getChallengeDetails(
      challengeId,
      context.signal,
    ),
    error => error.info?.status === 404,
  )
})

test('Rejects unexpected success status', async () => {
  const context = setup(inboxResponse, 201)

  await assert.rejects(
    context.service.getInbox(context.signal),
    error => error.info?.code === 'UNEXPECTED_STATUS',
  )
})

test('Does not retrieve inbox after cancellation', async () => {
  const context = setup(inboxResponse)
  context.controller.abort()

  await assert.rejects(
    context.service.getInbox(context.signal),
    { name: 'AbortError' },
  )

  assert.equal(context.calls.length, 0)
})

test('Does not retrieve challenge details after cancellation', async () => {
  const context = setup(challengeDetails)
  context.controller.abort()

  await assert.rejects(
    context.service.getChallengeDetails(
      challengeId,
      context.signal,
    ),
    { name: 'AbortError' },
  )

  assert.equal(context.calls.length, 0)
})


const noncanonicalChallengeIds = [
  [
    'uppercase UUID hex',
    'ch_' + challengeId.slice(3).toUpperCase(),
  ],
  [
    'mixed-case UUID hex',
    'ch_87654321-4321-8321-8321-Abcdef123456',
  ],
  [
    'uppercase prefix',
    'CH_' + challengeId.slice(3),
  ],
]

for (const [label, invalidId] of noncanonicalChallengeIds) {
  test(`getChallengeDetails rejects ${label} before fetch`, () => {
    const context = setup({})

    assert.throws(
      () => context.service.getChallengeDetails(
        invalidId,
        context.signal,
      ),
      /Invalid challenge ID/,
    )

    assert.equal(context.calls.length, 0)
  })
}



// Cancelled challenges must not remain actionable.

// 1. Reject cancelled challenge inbox entries.

test('Rejects cancelled challenge returned in inbox', async () => {
  const context = setup({
    challenges: [
      {
        ...inboxResponse.challenges[0],
        state: 'cancelled',
      },
    ],
  })

  await assert.rejects(
    context.service.getInbox(context.signal),
    error => error.info?.code === 'INVALID_RESPONSE',
  )

  assert.equal(context.calls.length, 1)
})

// 2. Reject mixed valid and cancelled inbox entries.

test('Rejects inbox containing an actionable and cancelled challenge', async () => {
  const context = setup({
    challenges: [
      inboxResponse.challenges[0],
      {
        ...inboxResponse.challenges[0],
        challengeId: 'ch_aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee',
        state: 'cancelled',
      },
    ],
  })

  await assert.rejects(
    context.service.getInbox(context.signal),
    error => error.info?.code === 'INVALID_RESPONSE',
  )
})

// 3. Reject cancelled challenge details.

test('Rejects cancelled challenge as actionable details', async () => {
  const context = setup({
    ...challengeDetails,
    state: 'cancelled',
  })

  await assert.rejects(
    context.service.getChallengeDetails(
      challengeId,
      context.signal,
    ),
    error => error.info?.code === 'INVALID_RESPONSE',
  )

  assert.equal(context.calls.length, 1)
})
