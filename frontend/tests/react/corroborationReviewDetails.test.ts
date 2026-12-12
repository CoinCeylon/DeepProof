import { describe, expect, it } from 'vitest'
import {
  decodeCorroborationReview,
  decodeCorroborationOpportunity,
} from '../../src/services/corroborationQueryApi'

const base = {
  requestId: 'req_test',
  requesterId: 'usr_requester',
  expectedSenderId: 'usr_sender',
  requestType: 'money',
  amountMinor: 2500000,
  currency: 'LKR',
  createdAt: '2026-12-10T10:00:00Z',
  expiresAt: '2026-12-10T10:10:00Z',
  policyVersion: 1,
  eligible: true,
}

const reviewDetails = {
  channel: 'text',
  recipientName: 'Test recipient',
  description: 'Test request description',
}

describe('Restricted corroboration review details', () => {
  it('preserves authorised original information', () => {
    expect(
      decodeCorroborationReview({
        ...base,
        reviewDetails,
      }).reviewDetails,
    ).toEqual(reviewDetails)
  })

  it('accepts a genuinely absent recipient', () => {
    expect(
      decodeCorroborationReview({
        ...base,
        reviewDetails: {
          ...reviewDetails,
          recipientName: null,
        },
      }).reviewDetails?.recipientName,
    ).toBeNull()
  })

  it('rejects destination account disclosure', () => {
    expect(() => decodeCorroborationReview({
      ...base,
      reviewDetails: {
        ...reviewDetails,
        destinationAccount: 'private',
      },
    })).toThrow()
  })

  it('rejects unexpected proof context', () => {
    expect(() => decodeCorroborationReview({
      ...base,
      reviewDetails,
      proofContext: {},
    })).toThrow()
  })

  it('rejects malformed recipient information', () => {
    expect(() => decodeCorroborationReview({
      ...base,
      reviewDetails: {
        ...reviewDetails,
        recipientName: 123,
      },
    })).toThrow()
  })

  it('rejects malformed descriptions', () => {
    expect(() => decodeCorroborationReview({
      ...base,
      reviewDetails: {
        ...reviewDetails,
        description: null,
      },
    })).toThrow()
  })

  it('rejects review information in opportunity lists', () => {
    expect(() => decodeCorroborationOpportunity({
      ...base,
      reviewDetails,
    })).toThrow()
  })

  it('retains compatibility with previous review responses', () => {
    expect(
      decodeCorroborationReview(base).reviewDetails,
    ).toBeUndefined()
  })

  it('does not relax eligibility validation', () => {
    expect(() => decodeCorroborationReview({
      ...base,
      eligible: false,
      reviewDetails,
    })).toThrow()
  })
})