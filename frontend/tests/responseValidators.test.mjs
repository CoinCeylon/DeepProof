import test from 'node:test'
import assert from 'node:assert/strict'
import { loadModule } from './loadModule.mjs'

import {
  requestId,
  challengeId,
  creationResponse,
  myRequests,
  requestDetails,
  waitingStatus,
  earlyCorroboration,
  inboxResponse,
  challengeDetails,
  cancellationResponse,
  cancelledMyRequests,
  cancelledRequestDetails,
  cancelledWaitingStatus,
} from './fixtures.mjs'

const validators = await loadModule(
  '/src/utils/responseValidators.ts',
)

const validResponses = [
  ['decodeCreateRequest', creationResponse],
  ['decodeMyRequests', myRequests],
  ['decodeRequestDetails', requestDetails],
  ['decodeWaitingStatus', waitingStatus],
  ['decodeEarlyCorroboration', earlyCorroboration],
  ['decodeChallengeInbox', inboxResponse],
  ['decodeChallengeDetails', challengeDetails],
  ['decodeRequestCancellation', cancellationResponse],
]

for (const [name, fixture] of validResponses) {
  test(`${name} accepts a valid response`, () => {
    const expected = name === 'decodeWaitingStatus'
      ? {
          ...fixture,
          canCancel: false,
          canRequestEarlyCorroboration: false,
        }
      : fixture

    assert.deepEqual(validators[name](fixture), expected)
  })

  for (const invalid of [null, undefined, [], 'invalid', 123]) {
    test(`${name} rejects ${String(invalid)}`, () => {
      assert.throws(() => validators[name](invalid))
    })
  }

  for (const field of Object.keys(fixture)) {
    test(`${name} rejects missing ${field}`, () => {
      const malformed = structuredClone(fixture)
      delete malformed[field]

      assert.throws(() => validators[name](malformed))
    })
  }
}

test('Accepts valid request and challenge identifiers', () => {
  assert.equal(validators.validateRequestId(requestId), requestId)
  assert.equal(validators.validateChallengeId(challengeId), challengeId)
})


test('Rejects uppercase request UUID hex', () => {
  const uppercase =
    'req_' + requestId.slice(4).toUpperCase()

  assert.throws(
    () => validators.validateRequestId(uppercase),
    /Invalid request ID/,
  )
})

test('Rejects uppercase challenge UUID hex', () => {
  const uppercase =
    'ch_' + challengeId.slice(3).toUpperCase()

  assert.throws(
    () => validators.validateChallengeId(uppercase),
    /Invalid challenge ID/,
  )
})

test('Rejects mixed-case request UUID hex', () => {
  const mixedCase =
    'req_12345678-1234-4234-8234-123456789Abc'

  assert.throws(
    () => validators.validateRequestId(mixedCase),
    /Invalid request ID/,
  )
})

test('Rejects mixed-case challenge UUID hex', () => {
  const mixedCase =
    'ch_87654321-4321-8321-8321-Abcdef123456'

  assert.throws(
    () => validators.validateChallengeId(mixedCase),
    /Invalid challenge ID/,
  )
})

test('Rejects uppercase request identifier prefix', () => {
  const uppercasePrefix =
    'REQ_' + requestId.slice(4)

  assert.throws(
    () => validators.validateRequestId(uppercasePrefix),
    /Invalid request ID/,
  )
})

test('Rejects uppercase challenge identifier prefix', () => {
  const uppercasePrefix =
    'CH_' + challengeId.slice(3)

  assert.throws(
    () => validators.validateChallengeId(uppercasePrefix),
    /Invalid challenge ID/,
  )
})

test('Rejects request identifiers with surrounding whitespace', () => {
  for (const value of [
    ` ${requestId}`,
    `${requestId} `,
    `${requestId}\n`,
  ]) {
    assert.throws(
      () => validators.validateRequestId(value),
      /Invalid request ID/,
    )
  }
})

test('Rejects challenge identifiers with surrounding whitespace', () => {
  for (const value of [
    ` ${challengeId}`,
    `${challengeId} `,
    `${challengeId}\n`,
  ]) {
    assert.throws(
      () => validators.validateChallengeId(value),
      /Invalid challenge ID/,
    )
  }
})


for (const value of [
  '',
  'invalid',
  'req_123',
  'req_zzzzzzzz-1234-4234-8234-123456789abc',
  challengeId,
]) {
  test(`Rejects invalid request ID ${value}`, () => {
    assert.throws(() => validators.validateRequestId(value))
  })
}

for (const value of ['', 'invalid', 'ch_123', requestId]) {
  test(`Rejects invalid challenge ID ${value}`, () => {
    assert.throws(() => validators.validateChallengeId(value))
  })
}

for (const requestHash of [
  'a'.repeat(63),
  'a'.repeat(65),
  'A'.repeat(64),
  'g'.repeat(64),
  null,
]) {
  test(`Rejects invalid hash ${requestHash}`, () => {
    assert.throws(() => validators.decodeCreateRequest({
      ...creationResponse,
      requestHash,
    }))
  })
}

for (const policyVersion of [
  0,
  -1,
  1.5,
  '1',
  true,
  Number.MAX_SAFE_INTEGER + 1,
]) {
  test(`Rejects invalid policy version ${policyVersion}`, () => {
    assert.throws(() => validators.decodeCreateRequest({
      ...creationResponse,
      policyVersion,
    }))
  })
}

test('Rejects a newly created request with invalid status', () => {
  assert.throws(() => validators.decodeCreateRequest({
    ...creationResponse,
    status: 'confirmed',
  }))
})

test('Rejects a newly created challenge that is already used', () => {
  assert.throws(() => validators.decodeCreateRequest({
    ...creationResponse,
    challenge: {
      ...creationResponse.challenge,
      state: 'used',
    },
  }))
})

test('Rejects an invalid challenge lifetime', () => {
  assert.throws(() => validators.decodeCreateRequest({
    ...creationResponse,
    challenge: {
      ...creationResponse.challenge,
      expiresAt: '2026-11-27T10:11:00Z',
    },
  }))
})

test('Rejects mismatched request and challenge timestamps', () => {
  assert.throws(() => validators.decodeCreateRequest({
    ...creationResponse,
    createdAt: '2026-11-27T09:59:00Z',
  }))
})

test('Accepts an empty request list', () => {
  assert.deepEqual(
    validators.decodeMyRequests({ requests: [] }),
    { requests: [] },
  )
})

test('Accepts an empty challenge inbox', () => {
  assert.deepEqual(
    validators.decodeChallengeInbox({ challenges: [] }),
    { challenges: [] },
  )
})

test('Rejects a malformed request list', () => {
  assert.throws(() => validators.decodeMyRequests({
    requests: [null],
  }))
})

test('Rejects a malformed inbox item', () => {
  assert.throws(() => validators.decodeChallengeInbox({
    challenges: [{}],
  }))
})

test('Rejects a self-directed stored request', () => {
  assert.throws(() => validators.decodeRequestDetails({
    ...requestDetails,
    request: {
      ...requestDetails.request,
      requesterId: requestDetails.request.expectedSenderId,
    },
  }))
})

test('Rejects invalid stored request schema version', () => {
  assert.throws(() => validators.decodeRequestDetails({
    ...requestDetails,
    request: {
      ...requestDetails.request,
      schemaVersion: '1.0',
    },
  }))
})

test('Rejects a self-directed challenge', () => {
  assert.throws(() => validators.decodeChallengeDetails({
    ...challengeDetails,
    expectedSenderId: challengeDetails.requesterId,
  }))
})

test('Rejects invalid communication channel', () => {
  assert.throws(() => validators.decodeChallengeDetails({
    ...challengeDetails,
    channel: 'invalid',
  }))
})

test('Rejects an excessive description', () => {
  assert.throws(() => validators.decodeChallengeDetails({
    ...challengeDetails,
    description: 'a'.repeat(281),
  }))
})

for (const amountMinor of [0, -1, 1.5, '100', true]) {
  test(`Rejects invalid response amount ${amountMinor}`, () => {
    assert.throws(() => validators.decodeChallengeDetails({
      ...challengeDetails,
      amountMinor,
    }))
  })
}

test('Accepts nullable nonmonetary fields', () => {
  const fixture = {
    ...challengeDetails,
    amountMinor: null,
    currency: null,
    recipientName: null,
    destinationAccount: null,
  }

  assert.deepEqual(
    validators.decodeChallengeDetails(fixture),
    fixture,
  )
})

test('Rejects inconsistent corroboration counts', () => {
  assert.throws(() => validators.decodeWaitingStatus({
    ...waitingStatus,
    supportingCount: 2,
    corroborationCount: 1,
  }))
})

test('Rejects negative corroboration counts', () => {
  assert.throws(() => validators.decodeWaitingStatus({
    ...waitingStatus,
    corroborationCount: -1,
  }))
})

test('Rejects zero required corroborations', () => {
  assert.throws(() => validators.decodeWaitingStatus({
    ...waitingStatus,
    requiredCorroborations: 0,
  }))
})

test('Rejects premature direct authorisation', () => {
  assert.throws(() => validators.decodeWaitingStatus({
    ...waitingStatus,
    outcome: 'DIRECTLY_AUTHORISED',
    isFinal: false,
  }))
})

test('Rejects an invalid provisional reason code', () => {
  assert.throws(() => validators.decodeWaitingStatus({
    ...waitingStatus,
    reasonCode: 'SENDER_CONFIRMED',
  }))
})

test('Accepts an authoritative confirmed outcome', () => {
  const fixture = {
    ...waitingStatus,
    requestStatus: 'confirmed',
    challengeState: 'used',
    outcome: 'DIRECTLY_AUTHORISED',
    reasonCode: 'SENDER_CONFIRMED',
    isFinal: true,
  }

  assert.deepEqual(
    validators.decodeWaitingStatus(fixture),
    {
      ...fixture,
      canCancel: false,
      canRequestEarlyCorroboration: false,
    },
  )
})

test('Rejects invalid boolean representations', () => {
  assert.throws(() => validators.decodeWaitingStatus({
    ...waitingStatus,
    isFinal: 'false',
  }))
})

test('Rejects unsuccessful early corroboration response', () => {
  assert.throws(() => validators.decodeEarlyCorroboration({
    ...earlyCorroboration,
    corroborationAvailable: false,
  }))
})


test('Rejects a creation response containing an uppercase request ID', () => {
  assert.throws(() => validators.decodeCreateRequest({
    ...creationResponse,
    requestId:
      'req_' + requestId.slice(4).toUpperCase(),
  }), /Invalid request ID/)
})

test('Rejects a creation response containing an uppercase challenge ID', () => {
  assert.throws(() => validators.decodeCreateRequest({
    ...creationResponse,
    challenge: {
      ...creationResponse.challenge,
      challengeId:
        'ch_' + challengeId.slice(3).toUpperCase(),
    },
  }), /Invalid challenge ID/)
})

test('Rejects waiting status containing an uppercase request ID', () => {
  assert.throws(() => validators.decodeWaitingStatus({
    ...waitingStatus,
    requestId:
      'req_' + requestId.slice(4).toUpperCase(),
  }), /Invalid request ID/)
})

test('Rejects challenge details containing an uppercase challenge ID', () => {
  assert.throws(() => validators.decodeChallengeDetails({
    ...challengeDetails,
    challengeId:
      'ch_' + challengeId.slice(3).toUpperCase(),
  }), /Invalid challenge ID/)
})



// Cancellation-specific response validation.

// 1. Cancellation metadata validation.

const invalidCancellationFields = [
  ['requestId', 'invalid'],
  ['requestId', 'req_' + requestId.slice(4).toUpperCase()],
  ['requestId', null],
  ['cancelledAt', '2026-02-30T10:00:00Z'],
  ['cancelledAt', '2026-11-27T10:06:00'],
  ['cancelledAt', '2026-11-27T10:06:00.000Z'],
  ['cancelledAt', '2026-11-27T10:06:00+00:00'],
  ['cancelledAt', null],
  ['cancelledBy', ''],
  ['cancelledBy', '   '],
  ['cancelledBy', null],
  ['cancelledBy', 123],
  ['cancellationPolicyDecisionId', ''],
  ['cancellationPolicyDecisionId', '   '],
  ['cancellationPolicyDecisionId', null],
  ['cancellationPolicyDecisionId', 123],
]

for (const [field, value] of invalidCancellationFields) {
  test(
    `Rejects invalid cancellation ${field}: ${JSON.stringify(value)}`,
    () => {
      assert.throws(() =>
        validators.decodeRequestCancellation({
          ...cancellationResponse,
          [field]: value,
        }),
      )
    },
  )
}

test('Does not expose additional cancellation metadata', () => {
  assert.deepEqual(
    validators.decodeRequestCancellation({
      ...cancellationResponse,
      internalData: 'not-for-frontend',
    }),
    cancellationResponse,
  )
})

// 2. Cancelled request history and details.

test('Preserves cancelled requests in request history', () => {
  assert.deepEqual(
    validators.decodeMyRequests(cancelledMyRequests),
    cancelledMyRequests,
  )
})

test('Accepts cancelled request and challenge details', () => {
  assert.deepEqual(
    validators.decodeRequestDetails(cancelledRequestDetails),
    cancelledRequestDetails,
  )
})

test('Preserves original request data after cancellation', () => {
  const result = validators.decodeRequestDetails(
    cancelledRequestDetails,
  )

  assert.equal(
    result.request.requestHash,
    requestDetails.request.requestHash,
  )

  assert.equal(
    result.request.createdAt,
    requestDetails.request.createdAt,
  )

  assert.equal(
    result.request.description,
    requestDetails.request.description,
  )

  assert.equal(
    result.challenge.challengeId,
    requestDetails.challenge.challengeId,
  )

  assert.equal(
    result.challenge.expiresAt,
    requestDetails.challenge.expiresAt,
  )
})

// 3. Valid request/challenge lifecycle pairs.

const lifecyclePairs = {
  created: 'issued',
  delivered: 'issued',
  confirmed: 'used',
  rejected: 'used',
  expired: 'expired',
  cancelled: 'cancelled',
}

const allChallengeStates = [
  'issued',
  'used',
  'expired',
  'cancelled',
]

for (const [status, state] of Object.entries(lifecyclePairs)) {
  test(`Accepts request details lifecycle ${status}/${state}`, () => {
    const fixture = {
      request: {
        ...requestDetails.request,
        status,
      },
      challenge: {
        ...requestDetails.challenge,
        state,
      },
    }

    assert.deepEqual(
      validators.decodeRequestDetails(fixture),
      fixture,
    )
  })

  // Reject every contradictory lifecycle combination.

  for (const invalidState of allChallengeStates) {
    if (invalidState === state) continue

    test(
      `Rejects request details lifecycle ${status}/${invalidState}`,
      () => {
        assert.throws(
          () => validators.decodeRequestDetails({
            request: {
              ...requestDetails.request,
              status,
            },
            challenge: {
              ...requestDetails.challenge,
              state: invalidState,
            },
          }),
          /Inconsistent request and challenge lifecycle states/,
        )
      },
    )
  }
}

// 4. Terminal cancellation status.

test('Accepts authoritative terminal cancellation status', () => {
  assert.deepEqual(
    validators.decodeWaitingStatus(cancelledWaitingStatus),
    {
      ...cancelledWaitingStatus,
      canCancel: false,
      canRequestEarlyCorroboration: false,
    },
  )
})

test('Preserves accepted corroborations after cancellation', () => {
  const result = validators.decodeWaitingStatus(
    cancelledWaitingStatus,
  )

  assert.equal(result.corroborationCount, 2)
  assert.equal(result.supportingCount, 1)
  assert.equal(result.concernCount, 1)
  assert.equal(result.outcome, null)
  assert.equal(result.isFinal, true)
  assert.equal(result.corroborationAvailable, false)
})

test('Accepts cancellation without previous corroborations', () => {
  const fixture = {
    ...cancelledWaitingStatus,
    corroborationCount: 0,
    supportingCount: 0,
    concernCount: 0,
    earlyCorroborationRequestedAt: null,
    corroborationAvailableAt:
      waitingStatus.corroborationAvailableAt,
  }

  assert.deepEqual(
    validators.decodeWaitingStatus(fixture),
    {
      ...fixture,
      canCancel: false,
      canRequestEarlyCorroboration: false,
    },
  )
})

// 5. Invalid terminal cancellation fields.

const invalidCancelledStatusFields = [
  ['challengeState', 'issued'],
  ['challengeState', 'used'],
  ['challengeState', 'expired'],
  ['outcome', 'DIRECTLY_AUTHORISED'],
  ['outcome', 'REJECTED'],
  ['outcome', 'CORROBORATED_NOT_AUTHORISED'],
  ['outcome', 'UNVERIFIED'],
  ['outcome', 'CANCELLED'],
  ['reasonCode', 'AWAITING_RESPONSES'],
  ['reasonCode', 'SENDER_CONFIRMED'],
  ['reasonCode', 'SENDER_REJECTED'],
  ['isFinal', false],
  ['corroborationAvailable', true],
  ['corroborationCount', 3],
  ['supportingCount', -1],
  ['concernCount', -1],
  ['requiredCorroborations', 0],
]

for (const [field, value] of invalidCancelledStatusFields) {
  test(
    `Rejects cancelled status ${field}: ${JSON.stringify(value)}`,
    () => {
      assert.throws(() =>
        validators.decodeWaitingStatus({
          ...cancelledWaitingStatus,
          [field]: value,
        }),
      )
    },
  )
}

// 6. Cancellation fields cannot appear on other states.

for (const [status, state] of Object.entries(lifecyclePairs)) {
  if (status === 'cancelled') continue

  test(`Rejects null verification outcome for ${status}`, () => {
    assert.throws(() =>
      validators.decodeWaitingStatus({
        ...waitingStatus,
        requestStatus: status,
        challengeState: state,
        outcome: null,
      }),
    )
  })

  test(`Rejects cancellation reason for ${status}`, () => {
    assert.throws(() =>
      validators.decodeWaitingStatus({
        ...waitingStatus,
        requestStatus: status,
        challengeState: state,
        reasonCode: 'REQUEST_CANCELLED',
      }),
    )
  })

  test(`Rejects cancelled challenge for ${status}`, () => {
    assert.throws(() =>
      validators.decodeWaitingStatus({
        ...waitingStatus,
        requestStatus: status,
        challengeState: 'cancelled',
      }),
    )
  })
}

// 7. Reject contradictory waiting-status lifecycle pairs.

for (const [status, state] of Object.entries(lifecyclePairs)) {
  if (status === 'cancelled') continue

  for (const invalidState of ['issued', 'used', 'expired']) {
    if (invalidState === state) continue

    test(
      `Rejects waiting lifecycle ${status}/${invalidState}`,
      () => {
        assert.throws(
          () => validators.decodeWaitingStatus({
            ...waitingStatus,
            requestStatus: status,
            challengeState: invalidState,
          }),
          /Inconsistent request and challenge lifecycle states/,
        )
      },
    )
  }
}

// 8. Cancellation is not a fifth verification outcome.

test('Rejects CANCELLED as a verification outcome', () => {
  assert.throws(() =>
    validators.decodeWaitingStatus({
      ...waitingStatus,
      outcome: 'CANCELLED',
      isFinal: true,
    }),
  )
})

// 9. Cancelled challenges cannot be actionable.

test('Rejects cancelled challenge in creation response', () => {
  assert.throws(() =>
    validators.decodeCreateRequest({
      ...creationResponse,
      challenge: {
        ...creationResponse.challenge,
        state: 'cancelled',
      },
    }),
  )
})

test('Rejects cancelled challenge in inbox response', () => {
  assert.throws(() =>
    validators.decodeChallengeInbox({
      challenges: [
        {
          ...inboxResponse.challenges[0],
          state: 'cancelled',
        },
      ],
    }),
  )
})

test('Rejects cancelled actionable challenge details', () => {
  assert.throws(() =>
    validators.decodeChallengeDetails({
      ...challengeDetails,
      state: 'cancelled',
    }),
  )
})


// Backend action permissions must remain authoritative.
// Missing legacy permissions must never enable an action.

test('Legacy waiting status permissions fail closed', () => {
  const fixture = { ...waitingStatus }

  delete fixture.canCancel
  delete fixture.canRequestEarlyCorroboration

  const decoded = validators.decodeWaitingStatus(fixture)

  assert.equal(decoded.canCancel, false)
  assert.equal(decoded.canRequestEarlyCorroboration, false)
})

for (const field of [
  'canCancel',
  'canRequestEarlyCorroboration',
]) {
  for (const value of [
    null,
    'true',
    'false',
    0,
    1,
    [],
    {},
  ]) {
    test(`Rejects malformed permission ${field}: ${JSON.stringify(value)}`, () => {
      assert.throws(() =>
        validators.decodeWaitingStatus({
          ...waitingStatus,
          [field]: value,
        }),
      )
    })
  }

  test(`Rejects terminal cancellation with ${field} enabled`, () => {
    assert.throws(() =>
      validators.decodeWaitingStatus({
        ...cancelledWaitingStatus,
        [field]: true,
      }),
    )
  })

  test(`Rejects confirmed request with ${field} enabled`, () => {
    assert.throws(() =>
      validators.decodeWaitingStatus({
        ...waitingStatus,
        requestStatus: 'confirmed',
        challengeState: 'used',
        outcome: 'DIRECTLY_AUTHORISED',
        reasonCode: 'SENDER_CONFIRMED',
        isFinal: true,
        [field]: true,
      }),
    )
  })
}

test('Preserves explicitly denied action permissions', () => {
  const decoded = validators.decodeWaitingStatus({
    ...waitingStatus,
    canCancel: false,
    canRequestEarlyCorroboration: false,
  })

  assert.equal(decoded.canCancel, false)
  assert.equal(decoded.canRequestEarlyCorroboration, false)
})
