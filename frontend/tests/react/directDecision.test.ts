import { describe, expect, it } from 'vitest'
import {
  decodeDirectReview,
  decodeDecisionResponse,
} from '../../src/services/decisionService'

function reviewFixture() {
  return {
    requestId: 'req_12345678-1234-4234-8234-123456789abc',
    requestDetails: {
      schemaVersion: '1.1',
      requestId: 'req_12345678-1234-4234-8234-123456789abc',
      circleId: 'circle-1',
      requesterId: 'requester-1',
      expectedSenderId: 'sender-1',
      channel: 'text',
      requestType: 'MONEY_TRANSFER',
      amountMinor: 485000,
      currency: 'LKR',
      recipientName: 'Example recipient',
      destinationAccount: '123456789',
      description: 'Example request',
      policyVersion: 1,
      createdAt: '2026-12-02T10:00:00Z',
    },
    requestHash: 'a'.repeat(64),
    challengeId: 'ch_87654321-4321-4321-8321-cba987654321',
    challengeState: 'issued',
    expiresAt: '2026-12-02T10:10:00Z',
    requestStatus: 'delivered',
    policyVersion: 1,
    isExpectedSender: true,
  }
}

function decisionFixture() {
  return {
    success: true,
    requestId: reviewFixture().requestId,
    decision: 'CONFIRMED',
    status: 'confirmed',
    signedAt: '2026-12-02T10:01:00Z',
    signature: 'example-signature',
    deviceId: 'device-1',
  }
}

describe('Person 3 direct review decoder', () => {
  it('accepts a valid review', () => {
    expect(decodeDirectReview(reviewFixture()))
      .toEqual(reviewFixture())
  })

  it.each([null, undefined, [], '', 123])(
    'rejects malformed review %s',
    value => {
      expect(() => decodeDirectReview(value)).toThrow()
    },
  )

  it.each(Object.keys(reviewFixture()))(
    'rejects missing review field %s',
    field => {
      const value: Record<string, unknown> = {
        ...reviewFixture(),
      }
      delete value[field]
      expect(() => decodeDirectReview(value)).toThrow()
    },
  )

  it.each(Object.keys(reviewFixture().requestDetails))(
    'rejects missing locked request field %s',
    field => {
      const value = reviewFixture()
      const details: Record<string, unknown> = {
        ...value.requestDetails,
      }
      delete details[field]

      expect(() => decodeDirectReview({
        ...value,
        requestDetails: details,
      })).toThrow()
    },
  )

  it.each(['', 'a'.repeat(63), 'A'.repeat(64), 'g'.repeat(64)])(
    'rejects invalid request hash %s',
    requestHash => {
      expect(() => decodeDirectReview({
        ...reviewFixture(),
        requestHash,
      })).toThrow()
    },
  )

  it('rejects inconsistent request identifiers', () => {
    expect(() => decodeDirectReview({
      ...reviewFixture(),
      requestId: 'different-request',
    })).toThrow()
  })

  it('rejects inconsistent policy versions', () => {
    expect(() => decodeDirectReview({
      ...reviewFixture(),
      policyVersion: 2,
    })).toThrow()
  })

  it('rejects nonboolean sender eligibility', () => {
    expect(() => decodeDirectReview({
      ...reviewFixture(),
      isExpectedSender: 'true',
    })).toThrow()
  })

  it('preserves false sender eligibility', () => {
    expect(decodeDirectReview({
      ...reviewFixture(),
      isExpectedSender: false,
    }).isExpectedSender).toBe(false)
  })

  it.each([
    '2026-12-02T09:59:00Z',
    '2026-12-02T10:00:00Z',
    '2026-02-30T10:00:00Z',
    '2026-12-02T10:10:00',
  ])('rejects invalid expiry %s', expiresAt => {
    expect(() => decodeDirectReview({
      ...reviewFixture(),
      expiresAt,
    })).toThrow()
  })
})

describe('Person 3 decision acceptance decoder', () => {
  it('accepts confirmation', () => {
    expect(decodeDecisionResponse(decisionFixture()))
      .toEqual(decisionFixture())
  })

  it('accepts rejection', () => {
    const value = {
      ...decisionFixture(),
      decision: 'REJECTED',
      status: 'rejected',
    }

    expect(decodeDecisionResponse(value)).toEqual(value)
  })

  it.each(Object.keys(decisionFixture()))(
    'rejects missing acceptance field %s',
    field => {
      const value: Record<string, unknown> = {
        ...decisionFixture(),
      }
      delete value[field]
      expect(() => decodeDecisionResponse(value)).toThrow()
    },
  )

  it('rejects unsuccessful acceptance', () => {
    expect(() => decodeDecisionResponse({
      ...decisionFixture(),
      success: false,
    })).toThrow()
  })

  it('rejects unsupported decision values', () => {
    expect(() => decodeDecisionResponse({
      ...decisionFixture(),
      decision: 'CORROBORATED',
    })).toThrow()
  })

  it('rejects inconsistent acceptance status', () => {
    expect(() => decodeDecisionResponse({
      ...decisionFixture(),
      status: 'rejected',
    })).toThrow()
  })

  it('rejects an empty signature', () => {
    expect(() => decodeDecisionResponse({
      ...decisionFixture(),
      signature: '',
    })).toThrow()
  })

  it('rejects an empty device identifier', () => {
    expect(() => decodeDecisionResponse({
      ...decisionFixture(),
      deviceId: '',
    })).toThrow()
  })

  it('rejects an invalid signing timestamp', () => {
    expect(() => decodeDecisionResponse({
      ...decisionFixture(),
      signedAt: 'invalid',
    })).toThrow()
  })
})


describe('Person 3 additional security validation', () => {
  it.each([
    'invalid',
    'req_123',
    'req_12345678-1234-4234-8234-123456789ABC',
  ])('rejects invalid request identifier %s', requestId => {
    const value = reviewFixture()

    expect(() => decodeDirectReview({
      ...value,
      requestId,
      requestDetails: {
        ...value.requestDetails,
        requestId,
      },
    })).toThrow()
  })

  it.each(['invalid', 'ch_123'])(
    'rejects invalid challenge identifier %s',
    challengeId => {
      expect(() => decodeDirectReview({
        ...reviewFixture(),
        challengeId,
      })).toThrow()
    },
  )

  it.each(['1.0', '2.0', '', null])(
    'rejects unsupported schema version %s',
    schemaVersion => {
      const value = reviewFixture()

      expect(() => decodeDirectReview({
        ...value,
        requestDetails: {
          ...value.requestDetails,
          schemaVersion,
        },
      })).toThrow()
    },
  )

  it.each(['WHATSAPP', 'SMS', 'unknown', '', null])(
    'rejects unsupported communication channel %s',
    channel => {
      const value = reviewFixture()

      expect(() => decodeDirectReview({
        ...value,
        requestDetails: {
          ...value.requestDetails,
          channel,
        },
      })).toThrow()
    },
  )

  it.each(['voice', 'video', 'text', 'email'])(
    'accepts supported communication channel %s',
    channel => {
      const value = reviewFixture()

      expect(decodeDirectReview({
        ...value,
        requestDetails: {
          ...value.requestDetails,
          channel,
        },
      }).requestDetails.channel).toBe(channel)
    },
  )

  it('rejects self-directed requests', () => {
    const value = reviewFixture()

    expect(() => decodeDirectReview({
      ...value,
      requestDetails: {
        ...value.requestDetails,
        expectedSenderId: value.requestDetails.requesterId,
      },
    })).toThrow()
  })

  it('rejects excessive descriptions', () => {
    const value = reviewFixture()

    expect(() => decodeDirectReview({
      ...value,
      requestDetails: {
        ...value.requestDetails,
        description: 'a'.repeat(281),
      },
    })).toThrow()
  })

  it('rejects monetary requests without currency', () => {
    const value = reviewFixture()

    expect(() => decodeDirectReview({
      ...value,
      requestDetails: {
        ...value.requestDetails,
        currency: null,
      },
    })).toThrow()
  })

  it.each([
    ['created', 'issued'],
    ['delivered', 'issued'],
    ['confirmed', 'used'],
    ['rejected', 'used'],
    ['expired', 'expired'],
    ['cancelled', 'cancelled'],
  ])('accepts lifecycle %s/%s', (requestStatus, challengeState) => {
    expect(decodeDirectReview({
      ...reviewFixture(),
      requestStatus,
      challengeState,
    }).requestStatus).toBe(requestStatus)
  })

  it.each([
    ['cancelled', 'issued'],
    ['expired', 'issued'],
    ['confirmed', 'issued'],
    ['rejected', 'issued'],
    ['delivered', 'cancelled'],
    ['delivered', 'expired'],
    ['delivered', 'used'],
    ['unknown', 'issued'],
  ])('rejects lifecycle %s/%s', (requestStatus, challengeState) => {
    expect(() => decodeDirectReview({
      ...reviewFixture(),
      requestStatus,
      challengeState,
    })).toThrow()
  })
})
