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

const {
  requireFoundationRecord,
  requireFoundationString,
  requireFoundationBoolean,
  requireFoundationArray,
  requireFoundationTimestamp,
  requireNullableFoundationTimestamp,
  requireSimulatedMode,
  decodeIdentityChoices,
  decodeCircleView,
  decodeClockView,
  decodeCompromiseResponse,
} = await server.ssrLoadModule(
  '/src/utils/foundationValidators.ts',
)

const timestamp = '2026-12-04T10:00:00Z'

function makeIdentity() {
  return {
    userId: 'alex',
    fullName: 'Alex',
    deviceId: 'device_alex',
    deviceName: 'Alex Phone',
  }
}

function makeMember() {
  return {
    memberId: 'member_alex',
    circleId: 'circle_test',
    userId: 'alex',
    fullName: 'Alex',
    status: 'ACTIVE',
    roles: ['MEMBER', 'CIRCLE_ADMIN'],
    permissions: ['MANAGE_CIRCLE_POLICY'],
    joinedAt: timestamp,
    updatedAt: timestamp,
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
    members: [makeMember()],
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

test('Accepts a foundation record', () => {
  const value = { name: 'Test' }
  assert.equal(requireFoundationRecord(value), value)
})

for (const value of [
  null, undefined, [], '', 123, true,
]) {
  test(`Rejects invalid record: ${String(value)}`, () => {
    assert.throws(() => requireFoundationRecord(value))
  })
}

test('Accepts a nonempty foundation string', () => {
  assert.equal(requireFoundationString('alex'), 'alex')
})

for (const value of [
  '', ' ', null, undefined, 123, true, [],
]) {
  test(`Rejects invalid string: ${String(value)}`, () => {
    assert.throws(() => requireFoundationString(value))
  })
}

test('Accepts actual boolean values', () => {
  assert.equal(requireFoundationBoolean(true), true)
  assert.equal(requireFoundationBoolean(false), false)
})

for (const value of [
  0, 1, 'true', 'false', null, undefined,
]) {
  test(`Rejects invalid boolean: ${String(value)}`, () => {
    assert.throws(() => requireFoundationBoolean(value))
  })
}

test('Decodes array items', () => {
  assert.deepEqual(
    requireFoundationArray(
      ['alex', 'mum'],
      requireFoundationString,
    ),
    ['alex', 'mum'],
  )
})

test('Accepts an empty foundation array', () => {
  assert.deepEqual(
    requireFoundationArray([], requireFoundationString),
    [],
  )
})

test('Rejects malformed array items', () => {
  assert.throws(() =>
    requireFoundationArray(
      ['alex', null],
      requireFoundationString,
    ),
  )
})

for (const value of [null, {}, 'alex', 123]) {
  test(`Rejects invalid array: ${String(value)}`, () => {
    assert.throws(() =>
      requireFoundationArray(value, requireFoundationString),
    )
  })
}

test('Accepts a canonical UTC timestamp', () => {
  assert.equal(
    requireFoundationTimestamp(timestamp),
    timestamp,
  )
})

for (const value of [
  '',
  'invalid',
  '2026-02-30T10:00:00Z',
  '2026-12-04T10:00:00',
  '2026-12-04T10:00:00+00:00',
  null,
  undefined,
  123,
]) {
  test(`Rejects invalid timestamp: ${String(value)}`, () => {
    assert.throws(() =>
      requireFoundationTimestamp(value),
    )
  })
}

test('Accepts nullable timestamps', () => {
  assert.equal(
    requireNullableFoundationTimestamp(null),
    null,
  )

  assert.equal(
    requireNullableFoundationTimestamp(timestamp),
    timestamp,
  )
})

test('Rejects missing nullable timestamp', () => {
  assert.throws(() =>
    requireNullableFoundationTimestamp(undefined),
  )
})

test('Accepts explicitly simulated mode', () => {
  assert.equal(requireSimulatedMode(true), true)
})

for (const value of [
  false, 1, 'true', null, undefined,
]) {
  test(`Rejects invalid demo mode: ${String(value)}`, () => {
    assert.throws(() => requireSimulatedMode(value))
  })
}

// Identity response validation

test('Decodes valid identity choices', () => {
  const value = {
    simulated: true,
    identities: [makeIdentity()],
  }

  assert.deepEqual(
    decodeIdentityChoices(value),
    value,
  )
})

test('Accepts empty identity choices', () => {
  const value = {
    simulated: true,
    identities: [],
  }

  assert.deepEqual(
    decodeIdentityChoices(value),
    value,
  )
})

test('Allows multiple devices belonging to one user', () => {
  const value = {
    simulated: true,
    identities: [
      makeIdentity(),
      {
        ...makeIdentity(),
        deviceId: 'device_alex_second',
      },
    ],
  }

  assert.deepEqual(
    decodeIdentityChoices(value),
    value,
  )
})

test('Rejects duplicate identity device IDs', () => {
  assert.throws(() =>
    decodeIdentityChoices({
      simulated: true,
      identities: [makeIdentity(), makeIdentity()],
    }),
  )
})

for (const field of [
  'userId',
  'fullName',
  'deviceId',
  'deviceName',
]) {
  test(`Rejects identity missing ${field}`, () => {
    const identity = makeIdentity()

    delete identity[field]

    assert.throws(() =>
      decodeIdentityChoices({
        simulated: true,
        identities: [identity],
      }),
    )
  })
}

test('Rejects non-simulated identity response', () => {
  assert.throws(() =>
    decodeIdentityChoices({
      simulated: false,
      identities: [makeIdentity()],
    }),
  )
})

test('Does not expose unexpected identity metadata', () => {
  const decoded = decodeIdentityChoices({
    simulated: true,
    identities: [{
      ...makeIdentity(),
      internalMetadata: 'not part of contract',
    }],
    unexpected: true,
  })

  assert.deepEqual(decoded, {
    simulated: true,
    identities: [makeIdentity()],
  })
})

// Circle response validation

test('Decodes a valid authenticated circle', () => {
  const circle = makeCircle()

  assert.deepEqual(
    decodeCircleView(circle),
    circle,
  )
})

test('Accepts an ordinary member without clock permission', () => {
  const circle = makeCircle()

  circle.members[0].roles = ['MEMBER']
  circle.canAdvanceTime = false

  assert.deepEqual(
    decodeCircleView(circle),
    circle,
  )
})

for (const field of [
  'circleId',
  'circleName',
  'members',
  'devices',
  'currentUserId',
  'currentDeviceId',
  'canAdvanceTime',
]) {
  test(`Rejects circle missing ${field}`, () => {
    const circle = makeCircle()

    delete circle[field]

    assert.throws(() => decodeCircleView(circle))
  })
}

test('Rejects duplicate member IDs', () => {
  const circle = makeCircle()

  circle.members.push({
    ...makeMember(),
    userId: 'different_user',
  })

  assert.throws(() => decodeCircleView(circle))
})

test('Rejects duplicate member user IDs', () => {
  const circle = makeCircle()

  circle.members.push({
    ...makeMember(),
    memberId: 'different_member',
  })

  assert.throws(() => decodeCircleView(circle))
})

test('Rejects duplicate circle device IDs', () => {
  const circle = makeCircle()

  circle.devices.push({ ...circle.devices[0] })

  assert.throws(() => decodeCircleView(circle))
})

test('Rejects membership from another circle', () => {
  const circle = makeCircle()

  circle.members[0].circleId = 'other_circle'

  assert.throws(() => decodeCircleView(circle))
})

test('Rejects missing authenticated member', () => {
  const circle = makeCircle()

  circle.currentUserId = 'unknown_user'

  assert.throws(() => decodeCircleView(circle))
})

test('Rejects inactive authenticated membership', () => {
  const circle = makeCircle()

  circle.members[0].status = 'SUSPENDED'

  assert.throws(() => decodeCircleView(circle))
})

test('Rejects missing authenticated device', () => {
  const circle = makeCircle()

  circle.currentDeviceId = 'unknown_device'

  assert.throws(() => decodeCircleView(circle))
})

test('Rejects an untrusted authenticated device', () => {
  const circle = makeCircle()

  circle.devices[0].trustedNow = false

  assert.throws(() => decodeCircleView(circle))
})

test('Rejects authenticated device ownership mismatch', () => {
  const circle = makeCircle()

  circle.devices[0].ownerId = 'other_user'

  assert.throws(() => decodeCircleView(circle))
})

test('Rejects device owner name mismatch', () => {
  const circle = makeCircle()

  circle.devices[0].ownerName = 'Incorrect Name'

  assert.throws(() => decodeCircleView(circle))
})

test('Rejects duplicate membership roles', () => {
  const circle = makeCircle()

  circle.members[0].roles.push('MEMBER')

  assert.throws(() => decodeCircleView(circle))
})

test('Rejects duplicate membership permissions', () => {
  const circle = makeCircle()

  circle.members[0].permissions.push(
    'MANAGE_CIRCLE_POLICY',
  )

  assert.throws(() => decodeCircleView(circle))
})

for (const status of [
  'SUSPENDED',
  'REVOKED',
  'COMPROMISED',
  'UNKNOWN',
]) {
  test(`Rejects trusted device with status ${status}`, () => {
    const circle = makeCircle()

    circle.devices[0].status = status

    assert.throws(() => decodeCircleView(circle))
  })
}

test('Rejects trusted device with compromise timestamp', () => {
  const circle = makeCircle()

  circle.devices[0].compromisedAt = timestamp

  assert.throws(() => decodeCircleView(circle))
})

test('Accepts a separate compromised untrusted device', () => {
  const circle = makeCircle()

  circle.devices.push({
    ...circle.devices[0],
    deviceId: 'device_second',
    status: 'COMPROMISED',
    compromisedAt: timestamp,
    trustedNow: false,
  })

  assert.deepEqual(
    decodeCircleView(circle),
    circle,
  )
})

test('Rejects clock permission for ordinary member', () => {
  const circle = makeCircle()

  circle.members[0].roles = ['MEMBER']

  assert.throws(() => decodeCircleView(circle))
})

test('Rejects inconsistent administrator clock permission', () => {
  const circle = makeCircle()

  circle.canAdvanceTime = false

  assert.throws(() => decodeCircleView(circle))
})

// Clock response validation

test('Decodes a valid simulated clock', () => {
  const value = {
    now: timestamp,
    simulated: true,
  }

  assert.deepEqual(decodeClockView(value), value)
})

test('Rejects malformed clock timestamp', () => {
  assert.throws(() =>
    decodeClockView({
      now: 'invalid',
      simulated: true,
    }),
  )
})

test('Rejects nonsimulated clock response', () => {
  assert.throws(() =>
    decodeClockView({
      now: timestamp,
      simulated: false,
    }),
  )
})

test('Rejects missing clock simulation flag', () => {
  assert.throws(() =>
    decodeClockView({ now: timestamp }),
  )
})

// Compromise response validation

test('Decodes a valid compromise response', () => {
  const value = makeCompromise()

  assert.deepEqual(
    decodeCompromiseResponse(value),
    value,
  )
})

test('Accepts an unchanged idempotent compromise result', () => {
  const value = makeCompromise()

  value.changed = false
  value.sessionInvalidated = false

  assert.deepEqual(
    decodeCompromiseResponse(value),
    value,
  )
})

test('Rejects a noncompromised device result', () => {
  const value = makeCompromise()

  value.device.status = 'ACTIVE'

  assert.throws(() =>
    decodeCompromiseResponse(value),
  )
})

test('Rejects missing compromise timestamp', () => {
  const value = makeCompromise()

  value.device.compromisedAt = null

  assert.throws(() =>
    decodeCompromiseResponse(value),
  )
})

test('Rejects invalid changed flag', () => {
  const value = makeCompromise()

  value.changed = 'true'

  assert.throws(() =>
    decodeCompromiseResponse(value),
  )
})

test('Rejects invalid session invalidation flag', () => {
  const value = makeCompromise()

  value.sessionInvalidated = 1

  assert.throws(() =>
    decodeCompromiseResponse(value),
  )
})
