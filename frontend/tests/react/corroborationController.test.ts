import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import type {
  ApiClient,
} from '../../src/services/apiClient'

import {
  submitControlledCorroboration,
  recoverControlledCorroboration,
} from '../../src/services/corroborationController'

import {
  getCorroborationAttempt,
  reserveCorroborationAttempt,
  recordCorroborationAcceptance,
} from '../../src/services/corroborationAttemptGuard'

import type {
  CorroborationPendingAttempt,
  CorroborationWorkflowContext,
} from '../../src/services/corroborationSubmissionWorkflow'

import type {
  CorroborationAcceptance,
} from '../../src/services/corroborationAcceptanceContract'

const mocks = vi.hoisted(() => ({
  execute: vi.fn(),
  recover: vi.fn(),
}))

vi.mock(
  '../../src/services/corroborationSubmissionWorkflow',
  () => ({
    executeCorroborationWorkflow: mocks.execute,
  }),
)

vi.mock(
  '../../src/services/corroborationAcceptanceApi',
  () => ({
    recoverCorroborationAcceptance: mocks.recover,
  }),
)

const requestId =
  'req_12345678-1234-4234-8234-123456789abc'

const context: CorroborationWorkflowContext = {
  requestId,
  userId: 'user-corroborator',
  memberId: 'member-corroborator',
  deviceId: 'device-corroborator',
  circleId: 'circle-test',
  requesterId: 'user-requester',
  expectedSenderId: 'user-sender',
  policyVersion: 1,
  response: 'SUPPORTS_REQUEST',
  expiresAt: '2026-12-10T12:10:00Z',
}

function makeAttempt(): CorroborationPendingAttempt {
  return {
    idempotencyKey: 'corroboration-test-key-0001',
    expectation: {
      ...context,
      proof: {
        proof: 'AAAA',
        circle_id: context.circleId,
        action: 'CORROBORATE',
        request_id: requestId,
        request_hash: 'a'.repeat(64),
        challenge_id: 'challenge-test',
        challenge_commitment: 'b'.repeat(64),
        policy_version: 1,
        response: 'SUPPORTS_REQUEST',
      },
    },
  }
}

function makeAcceptance(): CorroborationAcceptance {
  return {
    success: true,
    submissionId:
      'sub_12345678-1234-4234-8234-123456789abc',
    requestId,
    decision: 'CORROBORATED',
    response: 'SUPPORTS_REQUEST',
    evidence: {
      signedPayload: {
        version: 1,
        requestId,
        requestHash: 'a'.repeat(64),
        requesterId: context.requesterId,
        expectedSenderId: context.expectedSenderId,
        corroboratorId: context.memberId,
        deviceId: context.deviceId,
        decision: 'CORROBORATED',
        response: 'SUPPORTS_REQUEST',
        challengeId: 'challenge-test',
        challengeCommitment: 'b'.repeat(64),
        policyVersion: 1,
        expiresAt: context.expiresAt,
        signedAt: '2026-12-10T12:01:00Z',
      },
      signature: btoa('\0'.repeat(64)),
      verified: true,
      eligible: true,
      receivedAt: '2026-12-10T12:01:01Z',
      acceptedAt: '2026-12-10T12:01:02Z',
      policyDecisionId: 'policy-decision-test',
    },
  }
}

function setup() {
  const session = new AbortController()

  return {
    session,
    api: {} as ApiClient,
    options: {
      signal: session.signal,
      assertCurrent: vi.fn(),
      assertSubmissionCurrent: vi.fn(),
      onStage: vi.fn(),
    },
  }
}

function configureSubmission(
  result: unknown = {
    status: 'accepted',
    acceptance: makeAcceptance(),
  },
) {
  mocks.execute.mockImplementation(
    async (_api, _context, options) => {
      options.assertCurrent()
      options.reserveAttempt(makeAttempt())
      return result
    },
  )
}

describe('corroboration controller security', () => {
  beforeEach(() => {
    vi.resetAllMocks()
  })

  it('records validated acceptance', async () => {
    const { api, options } = setup()

    configureSubmission()

    expect(
      await submitControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({
      status: 'accepted',
      acceptance: makeAcceptance(),
    })

    expect(
      getCorroborationAttempt(
        options.signal,
        requestId,
      )?.status,
    ).toBe('accepted')
  })

  it('blocks a replacement after acceptance', async () => {
    const { api, options } = setup()

    configureSubmission()

    await submitControlledCorroboration(
      api,
      context,
      options,
    )

    expect(
      await submitControlledCorroboration(
        api,
        {
          ...context,
          response: 'RAISES_CONCERN',
        },
        options,
      ),
    ).toEqual({ status: 'unavailable' })

    expect(mocks.execute).toHaveBeenCalledTimes(1)
  })

  it('preserves the exact uncertain attempt', async () => {
    const { api, options } = setup()

    configureSubmission({ status: 'uncertain' })

    expect(
      await submitControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({ status: 'uncertain' })

    expect(
      getCorroborationAttempt(
        options.signal,
        requestId,
      ),
    ).toEqual({
      status: 'uncertain',
      attempt: makeAttempt(),
    })
  })

  it('recovers using the original proof and key', async () => {
    const { api, options } = setup()

    configureSubmission({ status: 'uncertain' })

    await submitControlledCorroboration(
      api,
      context,
      options,
    )

    mocks.recover.mockResolvedValue(makeAcceptance())

    expect(
      await recoverControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({
      status: 'accepted',
      acceptance: makeAcceptance(),
    })

    expect(mocks.recover).toHaveBeenCalledExactlyOnceWith(
      api,
      makeAttempt().expectation,
      makeAttempt().idempotencyKey,
      options.signal,
    )
  })

  it('returns cached acceptance for the original scope', async () => {
    const { api, options } = setup()

    configureSubmission()

    await submitControlledCorroboration(
      api,
      context,
      options,
    )

    expect(
      await recoverControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({
      status: 'accepted',
      acceptance: makeAcceptance(),
    })

    expect(mocks.recover).not.toHaveBeenCalled()
  })

  it.each([
    'userId',
    'deviceId',
    'memberId',
    'circleId',
  ] as const)(
    'rejects cached acceptance for mismatched %s',
    async field => {
      const { api, options } = setup()

      configureSubmission()

      await submitControlledCorroboration(
        api,
        context,
        options,
      )

      expect(
        await recoverControlledCorroboration(
          api,
          {
            ...context,
            [field]: 'different-identity',
          },
          options,
        ),
      ).toEqual({ status: 'unavailable' })

      expect(mocks.recover).not.toHaveBeenCalled()
    },
  )

  it.each([
    'userId',
    'deviceId',
    'memberId',
    'circleId',
  ] as const)(
    'rejects pending recovery for mismatched %s',
    async field => {
      const { api, options } = setup()

      reserveCorroborationAttempt(
        options.signal,
        makeAttempt(),
      )

      expect(
        await recoverControlledCorroboration(
          api,
          {
            ...context,
            [field]: 'different-identity',
          },
          options,
        ),
      ).toEqual({ status: 'unavailable' })

      expect(mocks.recover).not.toHaveBeenCalled()
    },
  )

  it('rejects evidence for another device', () => {
    const { options } = setup()

    reserveCorroborationAttempt(
      options.signal,
      makeAttempt(),
    )

    const valid = makeAcceptance()

    const invalid: CorroborationAcceptance = {
      ...valid,
      evidence: {
        ...valid.evidence,
        signedPayload: {
          ...valid.evidence.signedPayload,
          deviceId: 'different-device',
        },
      },
    }

    expect(() =>
      recordCorroborationAcceptance(
        options.signal,
        requestId,
        makeAttempt().idempotencyKey,
        invalid,
      ),
    ).toThrow()

    expect(
      getCorroborationAttempt(
        options.signal,
        requestId,
      )?.status,
    ).toBe('pending')
  })

  it('does not publish malformed acceptance', async () => {
    const { api, options } = setup()

    const valid = makeAcceptance()

    configureSubmission({
      status: 'accepted',
      acceptance: {
        ...valid,
        evidence: {
          ...valid.evidence,
          signature: 'invalid',
        },
      },
    })

    expect(
      await submitControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({ status: 'uncertain' })

    expect(
      getCorroborationAttempt(
        options.signal,
        requestId,
      )?.status,
    ).toBe('uncertain')
  })

  it('preserves uncertainty after recovery failure', async () => {
    const { api, options } = setup()

    configureSubmission({ status: 'uncertain' })

    await submitControlledCorroboration(
      api,
      context,
      options,
    )

    mocks.recover.mockRejectedValue(
      new Error('Recovery unavailable'),
    )

    expect(
      await recoverControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({ status: 'uncertain' })

    expect(
      getCorroborationAttempt(
        options.signal,
        requestId,
      ),
    ).toEqual({
      status: 'uncertain',
      attempt: makeAttempt(),
    })
  })

  it('does not recover across sessions', async () => {
    const first = setup()
    const second = setup()

    configureSubmission()

    await submitControlledCorroboration(
      first.api,
      context,
      first.options,
    )

    expect(
      await recoverControlledCorroboration(
        second.api,
        context,
        second.options,
      ),
    ).toEqual({ status: 'unavailable' })

    expect(mocks.recover).not.toHaveBeenCalled()
  })

  it('blocks an aborted session', async () => {
    const { api, options, session } = setup()

    session.abort()

    expect(
      await submitControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({ status: 'not-submitted' })

    expect(mocks.execute).not.toHaveBeenCalled()
  })

  it('blocks stale account context', async () => {
    const { api, options } = setup()

    options.assertCurrent.mockImplementation(() => {
      throw new Error('Stale account')
    })

    expect(
      await submitControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({ status: 'not-submitted' })

    expect(mocks.execute).not.toHaveBeenCalled()
  })

  it('blocks submission when readiness is unavailable', async () => {
    const { api, options } = setup()

    options.assertSubmissionCurrent.mockImplementation(() => {
      throw new Error('Credential unavailable')
    })

    expect(
      await submitControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({ status: 'not-submitted' })

    expect(mocks.execute).not.toHaveBeenCalled()
  })

  it('blocks concurrent submissions before reservation', async () => {
    const { api, options } = setup()

    let finish!: (value: unknown) => void

    mocks.execute.mockImplementation(
      () => new Promise(resolve => {
        finish = resolve
      }),
    )

    const first = submitControlledCorroboration(
      api,
      context,
      options,
    )

    expect(
      await submitControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({ status: 'unavailable' })

    finish({ status: 'not-submitted' })

    expect(await first).toEqual({
      status: 'not-submitted',
    })

    expect(mocks.execute).toHaveBeenCalledTimes(1)
  })

  it('blocks recovery during active submission', async () => {
    const { api, options } = setup()

    let finish!: (value: unknown) => void

    mocks.execute.mockImplementation(
      async (_api, _context, callbacks) => {
        callbacks.reserveAttempt(makeAttempt())

        return new Promise(resolve => {
          finish = resolve
        })
      },
    )

    const first = submitControlledCorroboration(
      api,
      context,
      options,
    )

    expect(
      await recoverControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({ status: 'unavailable' })

    finish({ status: 'uncertain' })

    expect(await first).toEqual({
      status: 'uncertain',
    })

    expect(mocks.recover).not.toHaveBeenCalled()
  })

  it('does not require current readiness after reservation', async () => {
    const { api, options } = setup()

    mocks.execute.mockImplementation(
      async (_api, _context, callbacks) => {
        callbacks.reserveAttempt(makeAttempt())

        options.assertSubmissionCurrent.mockImplementation(
          () => {
            throw new Error('Request expired')
          },
        )

        callbacks.assertCurrent()

        return {
          status: 'accepted',
          acceptance: makeAcceptance(),
        }
      },
    )

    expect(
      await submitControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({
      status: 'accepted',
      acceptance: makeAcceptance(),
    })
  })

  it('does not publish acceptance after session invalidation', async () => {
    const { api, options, session } = setup()

    mocks.execute.mockImplementation(
      async (_api, _context, callbacks) => {
        callbacks.reserveAttempt(makeAttempt())

        session.abort()

        return {
          status: 'accepted',
          acceptance: makeAcceptance(),
        }
      },
    )

    expect(
      await submitControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({ status: 'uncertain' })
  })

  it('rejects a reservation for another account', async () => {
    const { api, options } = setup()

    mocks.execute.mockImplementation(
      async (_api, _context, callbacks) => {
        const attempt = makeAttempt()

        callbacks.reserveAttempt({
          ...attempt,
          expectation: {
            ...attempt.expectation,
            userId: 'different-user',
          },
        })

        return { status: 'uncertain' }
      },
    )

    expect(
      await submitControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({ status: 'not-submitted' })

    expect(
      getCorroborationAttempt(
        options.signal,
        requestId,
      ),
    ).toBeUndefined()
  })

  it('does not treat missing recovery evidence as permission to resubmit', async () => {
    const { api, options } = setup()

    configureSubmission({ status: 'uncertain' })

    await submitControlledCorroboration(
      api,
      context,
      options,
    )

    mocks.recover.mockRejectedValue(
      new Error('No persisted acceptance found'),
    )

    await recoverControlledCorroboration(
      api,
      context,
      options,
    )

    expect(
      await submitControlledCorroboration(
        api,
        context,
        options,
      ),
    ).toEqual({ status: 'unavailable' })

    expect(mocks.execute).toHaveBeenCalledTimes(1)
  })
})
