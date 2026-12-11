import { describe, expect, it } from 'vitest'
import {
  toHistoryInboxRecord,
} from '../../src/pages/ConsolidatedInboxPage'
import {
  decodeChallengeHistory,
  type ChallengeHistoryItem,
} from '../../src/services/challengeHistoryApi'

const confirmed: ChallengeHistoryItem = {
  requestId: 'req_c14ae20d-4a14-41d5-ad51-6195816b6067',
  challengeId: 'ch_f8fe936b-d7c8-4f30-bc04-d08ef7a81a43',
  requesterName: 'Test Requester',
  requestType: 'message_verification',
  amountMinor: null,
  currency: null,
  issuedAt: '2026-12-09T07:13:00Z',
  expiresAt: '2026-12-09T07:23:00Z',
  policyVersion: 1,
  requestStatus: 'confirmed',
  challengeState: 'used',
  senderResponse: 'CONFIRMED',
  outcome: 'DIRECTLY_AUTHORISED',
  reasonCode: 'SENDER_CONFIRMED',
  finalisedAt: '2026-12-09T07:17:00Z',
  cancelledAt: null,
}

describe('Completed Inbox integration mapping', () => {
  it('preserves the real challenge ID and formats the request ID', () => {
    const row = toHistoryInboxRecord(confirmed)

    expect(row.id).toBe(confirmed.challengeId)
    expect(row.requestReference).toBe('REQ-C14AE20D')
    expect(row.summary).toBe('REQ-C14AE20D')
    expect(row.title).toBe('Message Verification')
  })

  it('maps confirmed responses', () => {
    const row = toHistoryInboxRecord(confirmed)

    expect(row.status).toBe('Completed')
    expect(row.response).toBe('Confirmed')
    expect(row.outcome).toBe('Directly Authorised')
    expect(row.completedAt).toBeTruthy()
  })

  it('maps rejected responses', () => {
    const row = toHistoryInboxRecord({
      ...confirmed,
      requestStatus: 'rejected',
      senderResponse: 'REJECTED',
      outcome: 'REJECTED',
      reasonCode: 'SENDER_REJECTED',
    })

    expect(row.status).toBe('Completed')
    expect(row.response).toBe('Rejected')
  })

  it('maps expired requests without inventing a sender response', () => {
    const row = toHistoryInboxRecord({
      ...confirmed,
      requestStatus: 'expired',
      challengeState: 'expired',
      senderResponse: null,
      outcome: 'UNVERIFIED',
      reasonCode: 'NO_CORROBORATION',
      finalisedAt: confirmed.expiresAt,
    })

    expect(row.status).toBe('Expired')
    expect(row.response).toBe('No response recorded')
    expect(row.outcome).toBe('Unverified')
  })

  it('maps cancelled requests without inventing an outcome', () => {
    const row = toHistoryInboxRecord({
      ...confirmed,
      requestStatus: 'cancelled',
      challengeState: 'cancelled',
      senderResponse: null,
      outcome: null,
      reasonCode: 'REQUEST_CANCELLED',
      finalisedAt: null,
      cancelledAt: '2026-12-09T07:16:00Z',
    })

    expect(row.status).toBe('Cancelled')
    expect(row.response).toBe('No response recorded')
    expect(row.outcome).toBeUndefined()
    expect(row.completedAt).toBeUndefined()
    expect(row.cancelledAt).toBeTruthy()
  })

  it('formats financial request information', () => {
    const row = toHistoryInboxRecord({
      ...confirmed,
      requestType: 'money',
      amountMinor: 2500000,
      currency: 'LKR',
    })

    expect(row.title).toBe('Financial Request')
    expect(row.summary).toContain('25,000')
  })

  it('accepts an authoritative confirmed history response', () => {
    expect(
      decodeChallengeHistory({ challenges: [confirmed] }),
    ).toEqual({ challenges: [confirmed] })
  })

  it('accepts an empty authoritative history', () => {
    expect(
      decodeChallengeHistory({ challenges: [] }),
    ).toEqual({ challenges: [] })
  })

  it('rejects duplicate history records', () => {
    expect(() => decodeChallengeHistory({
      challenges: [confirmed, confirmed],
    })).toThrow()
  })

  it('rejects contradictory sender responses', () => {
    expect(() => decodeChallengeHistory({
      challenges: [{
        ...confirmed,
        senderResponse: 'REJECTED',
      }],
    })).toThrow()
  })
})


describe('Challenge history lifecycle security', () => {
  const expired = {
    ...confirmed,
    requestStatus: 'expired',
    challengeState: 'expired',
    senderResponse: null,
    outcome: 'UNVERIFIED',
    reasonCode: 'NO_CORROBORATION',
    finalisedAt: confirmed.expiresAt,
  }

  it.each([
    'DIRECTLY_AUTHORISED',
    'UNKNOWN_OUTCOME',
    '',
  ])('rejects invalid expired outcome %s', outcome => {
    expect(() => decodeChallengeHistory({
      challenges: [{ ...expired, outcome }],
    })).toThrow()
  })

  it('accepts expired corroborated history', () => {
    expect(decodeChallengeHistory({
      challenges: [{
        ...expired,
        outcome: 'CORROBORATED_NOT_AUTHORISED',
      }],
    }).challenges).toHaveLength(1)
  })

  it.each([
    'confirmed',
    'rejected',
    'expired',
  ])('accepts %s awaiting finalisation', requestStatus => {
    const item = {
      ...confirmed,
      requestStatus,
      challengeState:
        requestStatus === 'expired' ? 'expired' : 'used',
      senderResponse:
        requestStatus === 'expired'
          ? null
          : requestStatus === 'confirmed'
            ? 'CONFIRMED'
            : 'REJECTED',
      outcome: null,
      reasonCode: null,
      finalisedAt: null,
    }

    expect(decodeChallengeHistory({
      challenges: [item],
    }).challenges).toHaveLength(1)
  })

  it('rejects partial finalisation metadata', () => {
    expect(() => decodeChallengeHistory({
      challenges: [{
        ...confirmed,
        finalisedAt: null,
      }],
    })).toThrow()
  })

  it('rejects finalisation before challenge issuance', () => {
    expect(() => decodeChallengeHistory({
      challenges: [{
        ...confirmed,
        finalisedAt: '2026-12-09T07:12:59Z',
      }],
    })).toThrow()
  })

  it('rejects expiry finalisation one microsecond early', () => {
    expect(() => decodeChallengeHistory({
      challenges: [{
        ...expired,
        expiresAt: '2026-12-09T07:23:00.000002Z',
        finalisedAt: '2026-12-09T07:23:00.000001Z',
      }],
    })).toThrow()
  })

  it('accepts cancellation one microsecond before expiry', () => {
    expect(decodeChallengeHistory({
      challenges: [{
        ...confirmed,
        requestStatus: 'cancelled',
        challengeState: 'cancelled',
        senderResponse: null,
        outcome: null,
        reasonCode: 'REQUEST_CANCELLED',
        finalisedAt: null,
        expiresAt: '2026-12-09T07:23:00.000002Z',
        cancelledAt: '2026-12-09T07:23:00.000001Z',
      }],
    }).challenges).toHaveLength(1)
  })

  it('rejects duplicate request IDs with different challenges', () => {
    expect(() => decodeChallengeHistory({
      challenges: [
        confirmed,
        {
          ...confirmed,
          challengeId: 'ch_12345678-1234-4234-8234-123456789abc',
        },
      ],
    })).toThrow()
  })

  it('rejects duplicate challenge IDs with different requests', () => {
    expect(() => decodeChallengeHistory({
      challenges: [
        confirmed,
        {
          ...confirmed,
          requestId: 'req_12345678-1234-4234-8234-123456789abc',
        },
      ],
    })).toThrow()
  })

  it('rejects unexpected private response fields', () => {
    expect(() => decodeChallengeHistory({
      challenges: [{
        ...confirmed,
        accessToken: 'unexpected-field',
      }],
    })).toThrow()
  })
})
