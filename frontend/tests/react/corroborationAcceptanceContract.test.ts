import { describe, expect, it } from 'vitest'

import {
  decodeCorroborationAcceptance,
} from '../../src/services/corroborationAcceptanceContract'

import type {
  CorroborationAcceptanceExpectation,
} from '../../src/services/corroborationAcceptanceContract'

const expected: CorroborationAcceptanceExpectation = {
  proof: {
    proof: 'AQIDBA==',
    circle_id: 'circle-test',
    action: 'CORROBORATE',
    request_id: 'req_12345678-1234-4234-8234-123456789abc',
    request_hash: 'a'.repeat(64),
    challenge_id: 'ch_12345678-1234-4234-8234-123456789abc',
    challenge_commitment: 'b'.repeat(64),
    policy_version: 1,
    response: 'SUPPORTS_REQUEST',
  },
  memberId: 'member-test',
  deviceId: 'device-test',
  requesterId: 'requester-test',
  expectedSenderId: 'sender-test',
  expiresAt: '2026-12-09T12:10:00Z',
}

function fixture() {
  return {
    success: true,
    submissionId: 'sub_550e8400-e29b-41d4-a716-446655440002',
    requestId: expected.proof.request_id,
    decision: 'CORROBORATED',
    response: expected.proof.response,
    evidence: {
      signedPayload: {
        version: 1,
        requestId: expected.proof.request_id,
        requestHash: expected.proof.request_hash,
        requesterId: expected.requesterId,
        expectedSenderId: expected.expectedSenderId,
        corroboratorId: expected.memberId,
        deviceId: expected.deviceId,
        decision: 'CORROBORATED',
        response: expected.proof.response,
        challengeId: expected.proof.challenge_id,
        challengeCommitment: expected.proof.challenge_commitment,
        policyVersion: 1,
        expiresAt: expected.expiresAt,
        signedAt: '2026-12-09T12:05:00Z',
      },
      signature: btoa('x'.repeat(64)),
      verified: true,
      eligible: true,
      receivedAt: '2026-12-09T12:05:01Z',
      acceptedAt: '2026-12-09T12:05:02Z',
      policyDecisionId: 'policy-decision-test',
    },
  }
}

function decode(input: unknown) {
  return decodeCorroborationAcceptance(input, expected)
}

describe('accepted corroboration response', () => {
  it('accepts the exact success contract', () => {
    const result = decode(fixture())

    expect(result).toEqual(fixture())
    expect(Object.isFrozen(result)).toBe(true)
    expect(Object.isFrozen(result.evidence)).toBe(true)
    expect(Object.isFrozen(result.evidence.signedPayload))
      .toBe(true)
  })

  it('accepts a correctly bound concern response', () => {
    const result = fixture()

    const concern = 'RAISES_CONCERN' as const

    expect(decodeCorroborationAcceptance({
      ...result,
      response: concern,
      evidence: {
        ...result.evidence,
        signedPayload: {
          ...result.evidence.signedPayload,
          response: concern,
        },
      },
    }, {
      ...expected,
      proof: {
        ...expected.proof,
        response: concern,
      },
    }).response).toBe(concern)
  })

  it.each(
    [null, undefined, false, true, 42, '', [], {}]
      .map(value => [value]),
  )('rejects invalid envelope %#', value => {
    expect(() => decode(value)).toThrow()
  })

  it.each(Object.keys(fixture()))(
    'rejects missing result field %s',
    key => {
      const value: Record<string, unknown> = fixture()
      delete value[key]

      expect(() => decode(value)).toThrow()
    },
  )

  it.each(Object.keys(fixture().evidence))(
    'rejects missing evidence field %s',
    key => {
      const value = fixture()
      const evidence: Record<string, unknown> = {
        ...value.evidence,
      }

      delete evidence[key]

      expect(() => decode({
        ...value,
        evidence,
      })).toThrow()
    },
  )

  it.each(Object.keys(fixture().evidence.signedPayload))(
    'rejects missing payload field %s',
    key => {
      const value = fixture()
      const signedPayload: Record<string, unknown> = {
        ...value.evidence.signedPayload,
      }

      delete signedPayload[key]

      expect(() => decode({
        ...value,
        evidence: {
          ...value.evidence,
          signedPayload,
        },
      })).toThrow()
    },
  )

  it.each([
    ['version', 2],
    ['requestId', 'another-request'],
    ['requestHash', 'c'.repeat(64)],
    ['requesterId', 'another-requester'],
    ['expectedSenderId', 'another-sender'],
    ['corroboratorId', 'another-member'],
    ['deviceId', 'another-device'],
    ['decision', 'VERIFIED'],
    ['response', 'RAISES_CONCERN'],
    ['challengeId', 'another-challenge'],
    ['challengeCommitment', 'd'.repeat(64)],
    ['policyVersion', 2],
    ['expiresAt', '2026-12-09T12:11:00Z'],
    ['signedAt', '2026-12-09T12:05:03Z'],
  ])('rejects mismatched payload field %s', (key, value) => {
    const result = fixture()

    expect(() => decode({
      ...result,
      evidence: {
        ...result.evidence,
        signedPayload: {
          ...result.evidence.signedPayload,
          [String(key)]: value,
        },
      },
    })).toThrow()
  })

  it.each([
    ['success', false],
    ['success', 'true'],
    ['submissionId', 'sub_invalid'],
    ['submissionId', 'sub_550e8400-e29b-11d4-a716-446655440002'],
    ['requestId', 'foreign-request'],
    ['decision', 'VERIFIED'],
    ['response', 'RAISES_CONCERN'],
  ])('rejects invalid result field %s', (key, value) => {
    expect(() => decode({
      ...fixture(),
      [String(key)]: value,
    })).toThrow()
  })

  it.each([
    ['verified', false],
    ['verified', 'true'],
    ['eligible', false],
    ['eligible', 'true'],
    ['signature', 'AQIDBA=='],
    ['signature', btoa('x'.repeat(63))],
    ['signature', btoa('x'.repeat(65))],
    ['signature', btoa('x'.repeat(64)) + '\n'],
    ['policyDecisionId', ''],
    ['receivedAt', '2026-12-09T12:04:59Z'],
    ['receivedAt', '2026-12-09T12:05:03Z'],
    ['acceptedAt', '2026-12-09T12:10:00Z'],
    ['acceptedAt', '2026-12-09T12:11:00Z'],
    ['acceptedAt', '2026-02-30T12:05:02Z'],
    ['acceptedAt', 'invalid'],
  ])('rejects invalid evidence field %s', (key, value) => {
    const result = fixture()

    expect(() => decode({
      ...result,
      evidence: {
        ...result.evidence,
        [String(key)]: value,
      },
    })).toThrow()
  })

  it('rejects unexpected top-level fields', () => {
    expect(() => decode({
      ...fixture(),
      extra: true,
    })).toThrow()
  })

  it('rejects unexpected evidence fields', () => {
    const result = fixture()

    expect(() => decode({
      ...result,
      evidence: {
        ...result.evidence,
        witness: 'unexpected',
      },
    })).toThrow()
  })

  it('rejects unexpected signed payload fields', () => {
    const result = fixture()

    expect(() => decode({
      ...result,
      evidence: {
        ...result.evidence,
        signedPayload: {
          ...result.evidence.signedPayload,
          circleId: 'unexpected',
        },
      },
    })).toThrow()
  })

  it('accepts equal second-precision evidence timestamps', () => {
    const result = fixture()

    expect(decode({
      ...result,
      evidence: {
        ...result.evidence,
        receivedAt: result.evidence.signedPayload.signedAt,
        acceptedAt: result.evidence.signedPayload.signedAt,
      },
    }).success).toBe(true)
  })
})
