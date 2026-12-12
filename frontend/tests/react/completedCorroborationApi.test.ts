import { describe, expect, it, vi } from 'vitest'

import {
  decodeCompletedCorroboration,
  decodeCompletedCorroborations,
  createCorroborationQueryService,
} from '../../src/services/corroborationQueryApi'

import type { ApiClient } from '../../src/services/apiClient'

const record = {
  requestId: 'req_1898e038-453f-4cb0-a95e-5aa836ec0530',
  requesterId: 'usr_requester',
  expectedSenderId: 'usr_sender',
  requestType: 'money',
  amountMinor: 10000,
  currency: 'LKR',
  requestStatus: 'delivered',
  policyVersion: 1,
  response: 'SUPPORTS_REQUEST',
  acceptedAt: '2026-12-09T12:30:00.123456Z',
  policyDecisionId: 'decision_test',
  proofStatus: 'VERIFIED',
}

describe('Completed corroboration contract', () => {
  it.each([
    'delivered',
    'cancelled',
    'expired',
    'confirmed',
    'rejected',
  ])('preserves acceptance for %s requests', requestStatus => {
    const result = decodeCompletedCorroboration({
      ...record,
      requestStatus,
    })

    expect(result.requestStatus).toBe(requestStatus)
    expect(result.response).toBe('SUPPORTS_REQUEST')
    expect(result.proofStatus).toBe('VERIFIED')
    expect(result.acceptedAt).toBe(record.acceptedAt)
  })

  it('preserves a recorded concern', () => {
    expect(
      decodeCompletedCorroboration({
        ...record,
        response: 'RAISES_CONCERN',
      }).response,
    ).toBe('RAISES_CONCERN')
  })

  it('accepts an empty history', () => {
    expect(
      decodeCompletedCorroborations({ completed: [] }),
    ).toEqual({ completed: [] })
  })

  it('returns immutable historical evidence summaries', () => {
    const result = decodeCompletedCorroborations({
      completed: [record],
    })

    expect(Object.isFrozen(result)).toBe(true)
    expect(Object.isFrozen(result.completed)).toBe(true)
    expect(Object.isFrozen(result.completed[0])).toBe(true)
  })

  it.each([
    ['requestId', ''],
    ['requestId', 'request id'],
    ['requesterId', 'usr_sender'],
    ['expectedSenderId', ''],
    ['requestType', ''],
    ['amountMinor', 0],
    ['amountMinor', -1],
    ['amountMinor', 1.5],
    ['amountMinor', null],
    ['currency', null],
    ['currency', 'lkr'],
    ['currency', 'INVALID'],
    ['requestStatus', 'created'],
    ['requestStatus', 'unknown'],
    ['policyVersion', 0],
    ['policyVersion', '1'],
    ['response', 'CONFIRMED'],
    ['response', 'CORROBORATED'],
    ['acceptedAt', 'invalid'],
    ['acceptedAt', '2026-02-30T12:00:00Z'],
    ['acceptedAt', '2026-12-09T12:30:00'],
    ['policyDecisionId', ''],
    ['proofStatus', 'PENDING'],
    ['proofStatus', false],
  ])('rejects invalid %s: %s', (field, value) => {
    expect(() =>
      decodeCompletedCorroboration({
        ...record,
        [String(field)]: value,
      }),
    ).toThrow()
  })

  it.each(Object.keys(record))(
    'rejects missing %s',
    field => {
      const incomplete: Record<string, unknown> = {
        ...record,
      }

      delete incomplete[field]

      expect(() =>
        decodeCompletedCorroboration(incomplete),
      ).toThrow()
    },
  )

  it.each([
    'signature',
    'signedPayload',
    'proof',
    'credentialSecret',
    'accountNumber',
    'devicePrivateKey',
  ])('rejects unexpected field %s', field => {
    expect(() =>
      decodeCompletedCorroboration({
        ...record,
        [field]: 'unexpected',
      }),
    ).toThrow()
  })

  it('rejects duplicate request identities', () => {
    expect(() =>
      decodeCompletedCorroborations({
        completed: [
          record,
          {
            ...record,
            policyDecisionId: 'decision_other',
          },
        ],
      }),
    ).toThrow()
  })

  it('rejects duplicate policy decision identities', () => {
    expect(() =>
      decodeCompletedCorroborations({
        completed: [
          record,
          {
            ...record,
            requestId: 'req_other',
          },
        ],
      }),
    ).toThrow()
  })

  it.each([
    null,
    [],
    {},
    { completed: null },
    { completed: {} },
    { completed: [], extra: true },
  ])('rejects malformed history envelope', input => {
    expect(() =>
      decodeCompletedCorroborations(input),
    ).toThrow()
  })

  it('uses authenticated read-only transport', async () => {
    const request = vi.fn().mockResolvedValue({
      completed: [],
    })

    const apiClient = { request } as unknown as ApiClient
    const service = createCorroborationQueryService(apiClient)
    const signal = new AbortController().signal

    await service.getCompleted(signal)

    expect(request).toHaveBeenCalledExactlyOnceWith(
      '/api/corroboration/completed',
      decodeCompletedCorroborations,
      {
        method: 'GET',
        authenticated: true,
        expectedStatus: 200,
        signal,
      },
    )
  })
})