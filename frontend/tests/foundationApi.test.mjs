import assert from 'node:assert/strict'
import { after, test } from 'node:test'
import { createServer } from 'vite'

const server = await createServer({
  configFile: false,
  server: {
    middlewareMode: true,
    hmr: false,
  },
  appType: 'custom',
})

after(async () => {
  await server.close()
})

const { createFoundationService } =
  await server.ssrLoadModule(
    '/src/services/foundationApi.ts',
  )

const timestamp = '2026-12-04T10:00:00Z'

const identity = {
  userId: 'alex',
  deviceId: 'device_alex',
  simulated: true,
}

function makeIdentities() {
  return {
    simulated: true,
    identities: [{
      userId: 'alex',
      fullName: 'Alex',
      deviceId: 'device_alex',
      deviceName: 'Alex Phone',
    }],
  }
}

function makeDevice() {
  return {
    deviceId: 'device_alex',
    ownerId: 'alex',
    deviceName: 'Alex Phone',
    deviceType: 'mobile',
    status: 'ACTIVE',
    registeredAt: timestamp,
    lastUsed: null,
    compromisedAt: null,
  }
}

function makeCircle() {
  return {
    circleId: 'circle_test',
    circleName: 'Test Family',
    members: [{
      memberId: 'member_alex',
      circleId: 'circle_test',
      userId: 'alex',
      fullName: 'Alex',
      status: 'ACTIVE',
      roles: ['MEMBER', 'CIRCLE_ADMIN'],
      permissions: ['MANAGE_CIRCLE_POLICY'],
      joinedAt: timestamp,
      updatedAt: timestamp,
    }],
    devices: [{
      ...makeDevice(),
      ownerName: 'Alex',
      trustedNow: true,
    }],
    currentUserId: 'alex',
    currentDeviceId: 'device_alex',
    canAdvanceTime: true,
  }
}

function makeClock() {
  return {
    now: timestamp,
    simulated: true,
  }
}

function makeCompromise() {
  return {
    device: {
      ...makeDevice(),
      status: 'COMPROMISED',
      compromisedAt: timestamp,
    },
    changed: true,
    sessionInvalidated: true,
  }
}

function makeService(response, failure) {
  const calls = []

  const client = {
    async request(path, decode, options) {
      calls.push({ path, options })

      if (failure) {
        throw failure
      }

      return decode(response)
    },
  }

  return {
    service: createFoundationService(client),
    calls,
  }
}

test('Retrieves demo identities without authentication', async () => {
  const response = makeIdentities()

  const { service, calls } = makeService(response)

  const signal = new AbortController().signal

  assert.deepEqual(
    await service.getIdentities(signal),
    response,
  )

  assert.equal(calls.length, 1)

  assert.equal(
    calls[0].path,
    '/api/demo/identities',
  )

  assert.equal(
    calls[0].options.authenticated,
    false,
  )

  assert.equal(
    calls[0].options.expectedStatus,
    200,
  )

  assert.equal(calls[0].options.signal, signal)
})

test('Retrieves the authenticated circle', async () => {
  const response = makeCircle()

  const { service, calls } = makeService(response)

  const signal = new AbortController().signal

  assert.deepEqual(
    await service.getCircle(identity, signal),
    response,
  )

  assert.equal(calls.length, 1)
  assert.equal(calls[0].path, '/api/demo/circle')

  assert.notEqual(
    calls[0].options.authenticated,
    false,
  )

  assert.equal(
    calls[0].options.expectedStatus,
    200,
  )

  assert.equal(calls[0].options.signal, signal)
})

test('Rejects a circle belonging to another session user', async () => {
  const { service } = makeService(makeCircle())

  await assert.rejects(
    service.getCircle(
      {
        ...identity,
        userId: 'other_user',
      },
      new AbortController().signal,
    ),
    /Circle session identity mismatch/,
  )
})

test('Rejects a circle belonging to another session device', async () => {
  const { service } = makeService(makeCircle())

  await assert.rejects(
    service.getCircle(
      {
        ...identity,
        deviceId: 'other_device',
      },
      new AbortController().signal,
    ),
    /Circle session identity mismatch/,
  )
})

test('Retrieves authoritative simulated time', async () => {
  const response = makeClock()

  const { service, calls } = makeService(response)

  const signal = new AbortController().signal

  assert.deepEqual(
    await service.getTime(signal),
    response,
  )

  assert.equal(calls[0].path, '/api/time')

  assert.equal(
    calls[0].options.expectedStatus,
    200,
  )

  assert.notEqual(
    calls[0].options.authenticated,
    false,
  )

  assert.equal(calls[0].options.signal, signal)
})

for (const minutes of [1, 5, 10]) {
  test(`Advances demo time by ${minutes} minutes`, async () => {
    const response = makeClock()

    const { service, calls } = makeService(response)

    const signal = new AbortController().signal

    assert.deepEqual(
      await service.advanceTime(minutes, signal),
      response,
    )

    assert.equal(calls.length, 1)

    assert.equal(
      calls[0].path,
      '/api/demo/time/advance',
    )

    assert.equal(
      calls[0].options.method,
      'POST',
    )

    assert.deepEqual(
      calls[0].options.body,
      { minutes },
    )

    assert.equal(
      calls[0].options.expectedStatus,
      200,
    )

    assert.notEqual(
      calls[0].options.authenticated,
      false,
    )

    assert.equal(calls[0].options.signal, signal)
  })
}

for (const minutes of [
  0, 2, 3, 15, -1, 1.5, '5', true, null, undefined,
]) {
  test(`Rejects invalid time increment: ${String(minutes)}`, async () => {
    const { service, calls } = makeService(makeClock())

    await assert.rejects(
      service.advanceTime(
        minutes,
        new AbortController().signal,
      ),
      /Choose 1, 5 or 10 minutes/,
    )

    assert.equal(calls.length, 0)
  })
}

test('Reports the current device as compromised', async () => {
  const response = makeCompromise()

  const { service, calls } = makeService(response)

  const signal = new AbortController().signal

  assert.deepEqual(
    await service.reportCompromised(
      'device_alex',
      identity,
      signal,
    ),
    response,
  )

  assert.equal(calls.length, 1)

  assert.equal(
    calls[0].path,
    '/api/devices/device_alex/compromise',
  )

  assert.equal(
    calls[0].options.method,
    'POST',
  )

  assert.equal(
    calls[0].options.expectedStatus,
    200,
  )

  assert.notEqual(
    calls[0].options.authenticated,
    false,
  )

  assert.equal(calls[0].options.signal, signal)
})

test('Reports another owned device without invalidating current session', async () => {
  const response = makeCompromise()

  response.device.deviceId = 'device_second'
  response.sessionInvalidated = false

  const { service, calls } = makeService(response)

  assert.deepEqual(
    await service.reportCompromised(
      'device_second',
      identity,
      new AbortController().signal,
    ),
    response,
  )

  assert.equal(
    calls[0].path,
    '/api/devices/device_second/compromise',
  )
})

for (const deviceId of [
  '',
  ' ',
  '../device',
  'device/other',
  'device?query',
  'device#fragment',
  'device%2Fother',
  'device name',
]) {
  test(`Rejects invalid device identifier: ${JSON.stringify(deviceId)}`, async () => {
    const { service, calls } = makeService(
      makeCompromise(),
    )

    await assert.rejects(
      service.reportCompromised(
        deviceId,
        identity,
        new AbortController().signal,
      ),
      /Invalid device identifier/,
    )

    assert.equal(calls.length, 0)
  })
}

test('Rejects compromise response for another device', async () => {
  const response = makeCompromise()

  response.device.deviceId = 'other_device'

  const { service } = makeService(response)

  await assert.rejects(
    service.reportCompromised(
      'device_alex',
      identity,
      new AbortController().signal,
    ),
    /Compromise response identity mismatch/,
  )
})

test('Rejects compromise response for another owner', async () => {
  const response = makeCompromise()

  response.device.ownerId = 'other_user'

  const { service } = makeService(response)

  await assert.rejects(
    service.reportCompromised(
      'device_alex',
      identity,
      new AbortController().signal,
    ),
    /Compromise response identity mismatch/,
  )
})

test('Rejects missing current session invalidation', async () => {
  const response = makeCompromise()

  response.sessionInvalidated = false

  const { service } = makeService(response)

  await assert.rejects(
    service.reportCompromised(
      'device_alex',
      identity,
      new AbortController().signal,
    ),
    /Compromise response identity mismatch/,
  )
})

test('Rejects unexpected invalidation for another device', async () => {
  const response = makeCompromise()

  response.device.deviceId = 'device_second'

  const { service } = makeService(response)

  await assert.rejects(
    service.reportCompromised(
      'device_second',
      identity,
      new AbortController().signal,
    ),
    /Compromise response identity mismatch/,
  )
})

const operations = [
  {
    name: 'identity retrieval',
    call: (service, signal) =>
      service.getIdentities(signal),
  },
  {
    name: 'circle retrieval',
    call: (service, signal) =>
      service.getCircle(identity, signal),
  },
  {
    name: 'clock retrieval',
    call: (service, signal) =>
      service.getTime(signal),
  },
  {
    name: 'clock advancement',
    call: (service, signal) =>
      service.advanceTime(5, signal),
  },
  {
    name: 'device compromise',
    call: (service, signal) =>
      service.reportCompromised(
        'device_alex',
        identity,
        signal,
      ),
  },
]

for (const operation of operations) {
  test(`${operation.name} rejects malformed responses`, async () => {
    const { service } = makeService(null)

    await assert.rejects(
      operation.call(
        service,
        new AbortController().signal,
      ),
    )
  })

  for (const status of [401, 403, 409, 503]) {
    test(`${operation.name} propagates HTTP ${status}`, async () => {
      const failure = Object.assign(
        new Error(`HTTP ${status}`),
        { status },
      )

      const { service, calls } = makeService(
        null,
        failure,
      )

      await assert.rejects(
        operation.call(
          service,
          new AbortController().signal,
        ),
        error => error === failure,
      )

      assert.equal(calls.length, 1)
    })
  }

  test(`${operation.name} propagates dependency failure without retry`, async () => {
    const failure = new Error(
      'Test dependency failure',
    )

    const { service, calls } = makeService(
      null,
      failure,
    )

    await assert.rejects(
      operation.call(
        service,
        new AbortController().signal,
      ),
      error => error === failure,
    )

    assert.equal(calls.length, 1)
  })

  test(`${operation.name} forwards cancellation and propagates abort`, async () => {
    const controller = new AbortController()

    controller.abort()

    const failure = new DOMException(
      'Request aborted',
      'AbortError',
    )

    const { service, calls } = makeService(
      null,
      failure,
    )

    await assert.rejects(
      operation.call(
        service,
        controller.signal,
      ),
      error => error === failure,
    )

    assert.equal(calls.length, 1)

    assert.equal(
      calls[0].options.signal,
      controller.signal,
    )

    assert.equal(
      calls[0].options.signal.aborted,
      true,
    )
  })
}
