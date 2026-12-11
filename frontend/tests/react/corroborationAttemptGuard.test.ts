import { describe, expect, it } from 'vitest'

import {
  getCorroborationAttempt,
  reserveCorroborationAttempt,
  markCorroborationUncertain,
} from '../../src/services/corroborationAttemptGuard'

import type {
  CorroborationPendingAttempt,
} from '../../src/services/corroborationSubmissionWorkflow'

const requestId =
  'req_12345678-1234-4234-8234-123456789abc'

function makeAttempt(
  key = 'corroboration-test-key-0001',
): CorroborationPendingAttempt {
  return {
    idempotencyKey: key,
    expectation: {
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
      proof: {
        proof: 'AAAA',
        circle_id: 'circle-test',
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

describe('session-scoped corroboration attempt guard', () => {
  it('starts without an attempt', () => {
    const session = new AbortController()

    expect(
      getCorroborationAttempt(session.signal, requestId),
    ).toBeUndefined()
  })

  it('reserves the original attempt', () => {
    const session = new AbortController()
    const attempt = makeAttempt()

    reserveCorroborationAttempt(session.signal, attempt)

    expect(
      getCorroborationAttempt(session.signal, requestId),
    ).toEqual({
      status: 'pending',
      attempt,
    })
  })

  it('rejects a duplicate reservation', () => {
    const session = new AbortController()

    reserveCorroborationAttempt(session.signal, makeAttempt())

    expect(() =>
      reserveCorroborationAttempt(
        session.signal,
        makeAttempt(),
      ),
    ).toThrow()
  })

  it('rejects a replacement idempotency key', () => {
    const session = new AbortController()

    reserveCorroborationAttempt(session.signal, makeAttempt())

    expect(() =>
      reserveCorroborationAttempt(
        session.signal,
        makeAttempt('corroboration-test-key-0002'),
      ),
    ).toThrow()
  })

  it('preserves the original uncertain attempt', () => {
    const session = new AbortController()
    const attempt = makeAttempt()

    reserveCorroborationAttempt(session.signal, attempt)

    markCorroborationUncertain(
      session.signal,
      requestId,
      attempt.idempotencyKey,
    )

    expect(
      getCorroborationAttempt(session.signal, requestId),
    ).toEqual({
      status: 'uncertain',
      attempt,
    })

    expect(() =>
      reserveCorroborationAttempt(session.signal, makeAttempt()),
    ).toThrow()
  })

  it('rejects a mismatched attempt key', () => {
    const session = new AbortController()

    reserveCorroborationAttempt(session.signal, makeAttempt())

    expect(() =>
      markCorroborationUncertain(
        session.signal,
        requestId,
        'corroboration-test-key-0002',
      ),
    ).toThrow()

    expect(
      getCorroborationAttempt(session.signal, requestId)?.status,
    ).toBe('pending')
  })

  it('isolates different authenticated sessions', () => {
    const first = new AbortController()
    const second = new AbortController()

    reserveCorroborationAttempt(first.signal, makeAttempt())

    expect(
      getCorroborationAttempt(second.signal, requestId),
    ).toBeUndefined()
  })

  it('refuses an aborted session', () => {
    const session = new AbortController()

    reserveCorroborationAttempt(session.signal, makeAttempt())

    session.abort()

    expect(() =>
      getCorroborationAttempt(session.signal, requestId),
    ).toThrow()

    expect(() =>
      reserveCorroborationAttempt(session.signal, makeAttempt()),
    ).toThrow()
  })

  it.each([
    '',
    'short',
    'invalid key with spaces',
    'corroboration-test-key-0001\n',
    'corroboration-test-key-0001\r',
    'corroboration-test-key-0001\r\n',
  ])('rejects invalid key %j', key => {
    const session = new AbortController()

    expect(() =>
      reserveCorroborationAttempt(
        session.signal,
        makeAttempt(key),
      ),
    ).toThrow()

    expect(
      getCorroborationAttempt(session.signal, requestId),
    ).toBeUndefined()
  })

  it('freezes the reserved proof and expectation', () => {
    const session = new AbortController()

    reserveCorroborationAttempt(session.signal, makeAttempt())

    const current = getCorroborationAttempt(
      session.signal,
      requestId,
    )

    expect(current?.status).toBe('pending')

    if (current?.status !== 'pending') {
      throw new Error('Missing pending attempt.')
    }

    expect(Object.isFrozen(current)).toBe(true)
    expect(Object.isFrozen(current.attempt)).toBe(true)
    expect(Object.isFrozen(current.attempt.expectation)).toBe(true)
    expect(
      Object.isFrozen(current.attempt.expectation.proof),
    ).toBe(true)
  })
})
