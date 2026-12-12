import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  createApiClient,
} from '../../src/services/apiClient'

import {
  executeCorroborationWorkflow,
} from '../../src/services/corroborationSubmissionWorkflow'

import type {
  CorroborationWorkflowContext,
  CorroborationPendingAttempt,
  CorroborationWorkflowStage,
} from '../../src/services/corroborationSubmissionWorkflow'

const requestId =
  'req_12345678-1234-4234-8234-123456789abc'

const now = '2026-12-09T12:00:00Z'

const context: CorroborationWorkflowContext = {
  requestId,
  userId: 'corroborator-user',
  circleId: 'circle-test',
  memberId: 'member-test',
  deviceId: 'device-test',
  requesterId: 'requester-test',
  expectedSenderId: 'sender-test',
  policyVersion: 1,
  response: 'SUPPORTS_REQUEST',
  expiresAt: '2026-12-09T12:10:00Z',
}

function proofFor(
  input: CorroborationWorkflowContext,
) {
  return {
    proof: 'AQIDBA==',
    circle_id: input.circleId,
    action: 'CORROBORATE',
    request_id: input.requestId,
    request_hash: 'a'.repeat(64),
    challenge_id:
      'ch_12345678-1234-4234-8234-123456789abc',
    challenge_commitment: 'b'.repeat(64),
    policy_version: input.policyVersion,
    response: input.response,
  }
}

function acceptanceFor(
  input: CorroborationWorkflowContext,
) {
  const proof = proofFor(input)

  return {
    success: true,
    submissionId:
      'sub_550e8400-e29b-41d4-a716-446655440002',
    requestId: input.requestId,
    decision: 'CORROBORATED',
    response: input.response,
    evidence: {
      signedPayload: {
        version: 1,
        requestId: input.requestId,
        requestHash: proof.request_hash,
        requesterId: input.requesterId,
        expectedSenderId: input.expectedSenderId,
        corroboratorId: input.memberId,
        deviceId: input.deviceId,
        decision: 'CORROBORATED',
        response: input.response,
        challengeId: proof.challenge_id,
        challengeCommitment: proof.challenge_commitment,
        policyVersion: input.policyVersion,
        expiresAt: input.expiresAt,
        signedAt: '2026-12-09T12:00:01Z',
      },
      signature: btoa('x'.repeat(64)),
      verified: true,
      eligible: true,
      receivedAt: '2026-12-09T12:00:02Z',
      acceptedAt: '2026-12-09T12:00:03Z',
      policyDecisionId: 'policy-decision-test',
    },
  }
}

function json(value: unknown, status = 200) {
  return new Response(JSON.stringify(value), {
    status,
    headers: {
      'Content-Type': 'application/json',
    },
  })
}

function setup(
  input: CorroborationWorkflowContext = context,
) {
  const controller = new AbortController()

  const events: string[] = []

  const reserveAttempt = vi.fn(
    (_attempt: CorroborationPendingAttempt) => {
      events.push('reserved')
    },
  )

  const assertCurrent = vi.fn(() => {})

  const onStage = vi.fn(
    (stage: CorroborationWorkflowStage) => {
      events.push(stage)
    },
  )

  const fetcher = vi.fn<typeof fetch>()

  fetcher.mockImplementation(async url => {
    const path = String(url)

    if (path.endsWith('/eligibility')) {
      events.push('eligibility-http')
      return json({ eligible: true })
    }

    if (path.endsWith('/readiness')) {
      events.push('readiness-http')
      return json({ ready: true })
    }

    if (path.endsWith('/proof')) {
      events.push('proof-http')
      return json(proofFor(input))
    }

    if (path.endsWith('/corroborations')) {
      events.push('acceptance-http')
      return json(acceptanceFor(input))
    }

    throw new Error('Unexpected HTTP request')
  })

  const client = createApiClient(
    () => 'synthetic-test-token',
    fetcher,
  )

  const options = {
    signal: controller.signal,
    assertCurrent,
    reserveAttempt,
    onStage,
  }

  return {
    client,
    controller,
    fetcher,
    options,
    events,
    reserveAttempt,
    assertCurrent,
    onStage,
    run: () =>
      executeCorroborationWorkflow(
        client,
        input,
        options,
      ),
  }
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date(now))
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('corroboration submission workflow', () => {
  it.each([
    'SUPPORTS_REQUEST',
    'RAISES_CONCERN',
  ] as const)(
    'coordinates the complete %s workflow',
    async response => {
      const input = { ...context, response }
      const s = setup(input)

      const result = await s.run()

      expect(result).toEqual({
        status: 'accepted',
        acceptance: acceptanceFor(input),
      })

      expect(s.events).toEqual([
        'checking-eligibility',
        'eligibility-http',
        'checking-readiness',
        'readiness-http',
        'generating-proof',
        'proof-http',
        'submitting-response',
        'reserved',
        'acceptance-http',
      ])

      expect(s.fetcher).toHaveBeenCalledTimes(4)
      expect(s.reserveAttempt).toHaveBeenCalledTimes(1)

      const attempt =
        s.reserveAttempt.mock.calls[0]![0]

      expect(attempt.expectation).toEqual({
        ...input,
        proof: proofFor(input),
      })

      expect(Object.isFrozen(attempt)).toBe(true)
      expect(Object.isFrozen(attempt.expectation))
        .toBe(true)

      const finalCall = s.fetcher.mock.calls[3]!

      expect(finalCall[0]).toBe(
        `/api/requests/${requestId}/corroborations`,
      )

      expect(
        new Headers(finalCall[1]?.headers)
          .get('Idempotency-Key'),
      ).toBe(attempt.idempotencyKey)

      expect(
        JSON.parse(String(finalCall[1]?.body)),
      ).toEqual({
        response,
        proof: proofFor(input),
      })

      for (const call of s.fetcher.mock.calls) {
        expect(call[1]?.signal)
          .toBe(s.controller.signal)

        expect(call[1]?.method).toBe('POST')
        expect(call[1]?.cache).toBe('no-store')
      }
    },
  )

  it.each([
    { requestId: '../foreign' },
    { requestId: '' },
    { userId: '' },
    { userId: context.requesterId },
    { userId: context.expectedSenderId },
    { deviceId: '' },
    { memberId: '' },
    { circleId: ' ' },
    { requesterId: context.expectedSenderId },
    { expectedSenderId: '' },
    { policyVersion: 0 },
    { policyVersion: -1 },
    { policyVersion: 1.5 },
    { policyVersion: Number.MAX_SAFE_INTEGER + 1 },
    { expiresAt: 'invalid' },
    { expiresAt: now },
    { expiresAt: '2026-12-09T11:59:59Z' },
  ])('rejects invalid context %#', async changes => {
    const s = setup({ ...context, ...changes })

    expect(await s.run()).toEqual({
      status: 'not-submitted',
    })

    expect(s.fetcher).not.toHaveBeenCalled()
    expect(s.reserveAttempt).not.toHaveBeenCalled()
  })

  it('rejects an unsupported response', async () => {
    const input = {
      ...context,
      response: 'APPROVE',
    } as unknown as CorroborationWorkflowContext

    const s = setup(input)

    expect(await s.run()).toEqual({
      status: 'not-submitted',
    })

    expect(s.fetcher).not.toHaveBeenCalled()
  })

  it.each([401, 403, 409, 422, 429, 500, 503])(
    'stops on eligibility refusal %i',
    async status => {
      const s = setup()

      s.fetcher.mockResolvedValueOnce(
        json({ detail: { code: 'REFUSED' } }, status),
      )

      expect(await s.run()).toEqual({
        status: 'not-submitted',
      })

      expect(s.fetcher).toHaveBeenCalledTimes(1)
      expect(s.reserveAttempt).not.toHaveBeenCalled()
    },
  )

  it.each([false, null, 'true', 1])(
    'rejects invalid eligibility value %j',
    async eligible => {
      const s = setup()

      s.fetcher.mockResolvedValueOnce(
        json({ eligible }),
      )

      expect(await s.run()).toEqual({
        status: 'not-submitted',
      })

      expect(s.fetcher).toHaveBeenCalledTimes(1)
    },
  )

  it.each([401, 403, 409, 500, 503])(
    'stops on readiness refusal %i',
    async status => {
      const s = setup()

      s.fetcher
        .mockResolvedValueOnce(json({ eligible: true }))
        .mockResolvedValueOnce(
          json({ detail: { code: 'REFUSED' } }, status),
        )

      expect(await s.run()).toEqual({
        status: 'not-submitted',
      })

      expect(s.fetcher).toHaveBeenCalledTimes(2)
      expect(s.reserveAttempt).not.toHaveBeenCalled()
    },
  )

  it('does not submit with a false readiness response', async () => {
    const s = setup()

    s.fetcher
      .mockResolvedValueOnce(json({ eligible: true }))
      .mockResolvedValueOnce(json({ ready: false }))

    expect(await s.run()).toEqual({
      status: 'not-submitted',
    })

    expect(s.fetcher).toHaveBeenCalledTimes(2)
  })

  it.each([
    { circle_id: 'foreign-circle' },
    { request_id: 'foreign-request' },
    { response: 'RAISES_CONCERN' },
    { policy_version: 2 },
    { proof: 'invalid proof' },
    { action: 'CONFIRM' },
  ])('rejects malformed or unbound proof %#', async changes => {
    const s = setup()

    s.fetcher
      .mockResolvedValueOnce(json({ eligible: true }))
      .mockResolvedValueOnce(json({ ready: true }))
      .mockResolvedValueOnce(
        json({ ...proofFor(context), ...changes }),
      )

    expect(await s.run()).toEqual({
      status: 'not-submitted',
    })

    expect(s.fetcher).toHaveBeenCalledTimes(3)
    expect(s.reserveAttempt).not.toHaveBeenCalled()
  })

  it.each([1, 2, 3])(
    'does not retry a network failure at operation %i',
    async operation => {
      const s = setup()

      const responses = [
        { eligible: true },
        { ready: true },
        proofFor(context),
      ]

      for (let index = 0; index < operation - 1; index++) {
        s.fetcher.mockResolvedValueOnce(
          json(responses[index]),
        )
      }

      s.fetcher.mockRejectedValueOnce(
        new Error('Synthetic network interruption'),
      )

      expect(await s.run()).toEqual({
        status: 'not-submitted',
      })

      expect(s.fetcher).toHaveBeenCalledTimes(operation)
      expect(s.reserveAttempt).not.toHaveBeenCalled()
    },
  )

  it('blocks an already aborted session', async () => {
    const s = setup()
    s.controller.abort()

    expect(await s.run()).toEqual({
      status: 'not-submitted',
    })

    expect(s.fetcher).not.toHaveBeenCalled()
  })

  it.each([
    'checking-eligibility',
    'checking-readiness',
    'generating-proof',
    'submitting-response',
  ] as const)(
    'blocks session interruption at stage %s',
    async target => {
      const s = setup()

      s.onStage.mockImplementation(stage => {
        if (stage === target) {
          s.controller.abort()
        }
      })

      expect(await s.run()).toEqual({
        status: 'not-submitted',
      })

      expect(s.reserveAttempt).not.toHaveBeenCalled()

      expect(
        s.fetcher.mock.calls.some(
          call => String(call[0])
            .endsWith('/corroborations'),
        ),
      ).toBe(false)
    },
  )

  it('blocks stale account context', async () => {
    const s = setup()

    s.assertCurrent.mockImplementation(() => {
      throw new Error('Session changed')
    })

    expect(await s.run()).toEqual({
      status: 'not-submitted',
    })

    expect(s.fetcher).not.toHaveBeenCalled()
  })

  it('blocks expiry during proof generation', async () => {
    const s = setup()

    s.fetcher
      .mockResolvedValueOnce(json({ eligible: true }))
      .mockResolvedValueOnce(json({ ready: true }))
      .mockImplementationOnce(async () => {
        vi.setSystemTime(new Date(context.expiresAt))
        return json(proofFor(context))
      })

    expect(await s.run()).toEqual({
      status: 'not-submitted',
    })

    expect(s.fetcher).toHaveBeenCalledTimes(3)
    expect(s.reserveAttempt).not.toHaveBeenCalled()
  })

  it('does not submit when reservation fails', async () => {
    const s = setup()

    s.reserveAttempt.mockImplementation(() => {
      throw new Error('Reservation unavailable')
    })

    expect(await s.run()).toEqual({
      status: 'not-submitted',
    })

    expect(s.fetcher).toHaveBeenCalledTimes(3)
    expect(s.reserveAttempt).toHaveBeenCalledTimes(1)
  })

  it('retains uncertainty after reservation and abort', async () => {
    const s = setup()

    s.reserveAttempt.mockImplementation(() => {
      s.controller.abort()
    })

    expect(await s.run()).toEqual({
      status: 'uncertain',
    })

    expect(s.fetcher).toHaveBeenCalledTimes(3)
    expect(s.reserveAttempt).toHaveBeenCalledTimes(1)
  })

  it.each([401, 403, 409, 422, 429, 500, 503])(
    'retains uncertainty after acceptance HTTP %i',
    async status => {
      const s = setup()

      s.fetcher
        .mockResolvedValueOnce(json({ eligible: true }))
        .mockResolvedValueOnce(json({ ready: true }))
        .mockResolvedValueOnce(json(proofFor(context)))
        .mockResolvedValueOnce(
          json({ detail: { code: 'REFUSED' } }, status),
        )

      expect(await s.run()).toEqual({
        status: 'uncertain',
      })

      expect(s.fetcher).toHaveBeenCalledTimes(4)
      expect(s.reserveAttempt).toHaveBeenCalledTimes(1)
    },
  )

  it('does not replay an interrupted acceptance', async () => {
    const s = setup()

    s.fetcher
      .mockResolvedValueOnce(json({ eligible: true }))
      .mockResolvedValueOnce(json({ ready: true }))
      .mockResolvedValueOnce(json(proofFor(context)))
      .mockRejectedValueOnce(
        new Error('Acceptance response lost'),
      )

    expect(await s.run()).toEqual({
      status: 'uncertain',
    })

    expect(s.fetcher).toHaveBeenCalledTimes(4)
    expect(s.reserveAttempt).toHaveBeenCalledTimes(1)
  })

  it.each([
    { success: false },
    { requestId: 'foreign-request' },
    { response: 'RAISES_CONCERN' },
    { decision: 'CONFIRMED' },
    { evidence: null },
  ])('does not accept invalid success %#', async changes => {
    const s = setup()

    s.fetcher
      .mockResolvedValueOnce(json({ eligible: true }))
      .mockResolvedValueOnce(json({ ready: true }))
      .mockResolvedValueOnce(json(proofFor(context)))
      .mockResolvedValueOnce(
        json({ ...acceptanceFor(context), ...changes }),
      )

    expect(await s.run()).toEqual({
      status: 'uncertain',
    })

    expect(s.fetcher).toHaveBeenCalledTimes(4)
  })

  it('does not publish acceptance after session abort', async () => {
    const s = setup()

    s.fetcher
      .mockResolvedValueOnce(json({ eligible: true }))
      .mockResolvedValueOnce(json({ ready: true }))
      .mockResolvedValueOnce(json(proofFor(context)))
      .mockImplementationOnce(async () => {
        s.controller.abort()
        return json(acceptanceFor(context))
      })

    expect(await s.run()).toEqual({
      status: 'uncertain',
    })

    expect(s.reserveAttempt).toHaveBeenCalledTimes(1)
  })

  it('preserves persisted acceptance arriving after expiry', async () => {
    const s = setup()

    s.fetcher
      .mockResolvedValueOnce(json({ eligible: true }))
      .mockResolvedValueOnce(json({ ready: true }))
      .mockResolvedValueOnce(json(proofFor(context)))
      .mockImplementationOnce(async () => {
        vi.setSystemTime(
          new Date('2026-12-09T12:11:00Z'),
        )

        return json(acceptanceFor(context))
      })

    expect(await s.run()).toEqual({
      status: 'accepted',
      acceptance: acceptanceFor(context),
    })
  })

  it('blocks a contradictory attempt when reservation refuses it', async () => {
    const first = setup()

    expect((await first.run()).status).toBe('accepted')

    const second = setup({
      ...context,
      response: 'RAISES_CONCERN',
    })

    second.reserveAttempt.mockImplementation(() => {
      throw new Error('Request already reserved')
    })

    expect(await second.run()).toEqual({
      status: 'not-submitted',
    })

    expect(second.fetcher).toHaveBeenCalledTimes(3)

    expect(
      second.fetcher.mock.calls.some(
        call => String(call[0])
          .endsWith('/corroborations'),
      ),
    ).toBe(false)
  })
})
