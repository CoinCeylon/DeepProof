import { describe, expect, it, vi } from 'vitest'

import type { ApiClient } from '../../src/services/apiClient'

import {
  createCorroborationQueryService,
  decodeCorroborationOpportunity,
  decodeCorroborationOpportunities,
} from '../../src/services/corroborationQueryApi'

const record = {
  requestId: 'req_1898e038-453f-4cb0-a95e-5aa836ec0530',
  requesterId: 'usr_requester',
  expectedSenderId: 'usr_sender',
  requestType: 'money',
  amountMinor: 10000,
  currency: 'LKR',
  createdAt: '2026-12-09T17:39:05Z',
  expiresAt: '2026-12-09T17:49:05Z',
  policyVersion: 1,
  eligible: true,
}

describe('corroboration retrieval response validation', () => {
  it('accepts the validated backend response contract', () => {
    expect(
      decodeCorroborationOpportunity(record),
    ).toEqual(record)
  })

  it('accepts an empty opportunity list', () => {
    expect(
      decodeCorroborationOpportunities({
        opportunities: [],
      }),
    ).toEqual({ opportunities: [] })
  })

  it('accepts an authorised opportunity list', () => {
    expect(
      decodeCorroborationOpportunities({
        opportunities: [record],
      }),
    ).toEqual({ opportunities: [record] })
  })

  it('accepts a non-financial request without an amount', () => {
    const input = {
      ...record,
      requestType: 'information',
      amountMinor: null,
      currency: null,
    }

    expect(
      decodeCorroborationOpportunity(input),
    ).toEqual(input)
  })

  it.each(
    Object.keys(record),
  )('rejects missing field %s', field => {
    const input: Record<string, unknown> = { ...record }

    delete input[field]

    expect(
      () => decodeCorroborationOpportunity(input),
    ).toThrow()
  })

  it.each([
    ['eligible', false],
    ['eligible', 'true'],
    ['eligible', 1],
    ['requestId', ''],
    ['requestId', '../private'],
    ['requesterId', 'usr_sender'],
    ['expectedSenderId', null],
    ['requestType', ''],
    ['amountMinor', -1],
    ['amountMinor', 0],
    ['amountMinor', 1.5],
    ['amountMinor', '10000'],
    ['amountMinor', Number.MAX_SAFE_INTEGER + 1],
    ['amountMinor', null],
    ['currency', null],
    ['currency', 'lkr'],
    ['currency', 'INVALID'],
    ['createdAt', 'invalid'],
    ['createdAt', '2026-02-30T10:00:00Z'],
    ['createdAt', '2026-12-09T17:39:05'],
    ['expiresAt', record.createdAt],
    ['expiresAt', '2026-12-09T17:30:00Z'],
    ['policyVersion', 0],
    ['policyVersion', -1],
    ['policyVersion', '1'],
    ['policyVersion', 1.5],
  ])('rejects invalid %s: %s', (field, value) => {
    expect(
      () => decodeCorroborationOpportunity({
        ...record,
        [field as string]: value,
      }),
    ).toThrow()
  })

  it.each([
    'destinationAccount',
    'privateKey',
    'witness',
    'challengeSecret',
    'accessToken',
    'description',
    'requestHash',
    'challengeCommitment',
  ])('rejects unexpected field %s', field => {
    expect(
      () => decodeCorroborationOpportunity({
        ...record,
        [field]: 'unexpected',
      }),
    ).toThrow()
  })

  it.each(
    [null, false, 42, '', [], {}].map(value => [value]),
  )('rejects invalid opportunity object %#', value => {
    expect(
      () => decodeCorroborationOpportunity(value),
    ).toThrow()
  })

  it.each(
    [null, false, 42, '', [], {}].map(value => [value]),
  )('rejects invalid list envelope %#', value => {
    expect(
      () => decodeCorroborationOpportunities(value),
    ).toThrow()
  })

  it('rejects duplicate request identifiers', () => {
    expect(
      () => decodeCorroborationOpportunities({
        opportunities: [record, record],
      }),
    ).toThrow()
  })

  it('rejects non-array opportunities', () => {
    expect(
      () => decodeCorroborationOpportunities({
        opportunities: {},
      }),
    ).toThrow()
  })

  it('rejects unexpected envelope fields', () => {
    expect(
      () => decodeCorroborationOpportunities({
        opportunities: [record],
        privateData: 'unexpected',
      }),
    ).toThrow()
  })

  it('rejects an entire list containing invalid data', () => {
    expect(
      () => decodeCorroborationOpportunities({
        opportunities: [
          record,
          { ...record, eligible: false },
        ],
      }),
    ).toThrow()
  })
})

describe('authenticated corroboration query service', () => {
  it('uses the authenticated GET opportunities endpoint', async () => {
    const signal = new AbortController().signal

    const request = vi.fn(
      async (
        _path: string,
        decode: (input: unknown) => unknown,
        _options: unknown,
      ) => decode({ opportunities: [record] }),
    )

    const service = createCorroborationQueryService(
      { request } as unknown as ApiClient,
    )

    await expect(
      service.getOpportunities(signal),
    ).resolves.toEqual({
      opportunities: [record],
    })

    expect(request).toHaveBeenCalledWith(
      '/api/corroboration/opportunities',
      expect.any(Function),
      {
        method: 'GET',
        authenticated: true,
        expectedStatus: 200,
        signal,
      },
    )
  })

  it('uses the authenticated GET review endpoint', async () => {
    const signal = new AbortController().signal

    const request = vi.fn(
      async (
        _path: string,
        decode: (input: unknown) => unknown,
        _options: unknown,
      ) => decode(record),
    )

    const service = createCorroborationQueryService(
      { request } as unknown as ApiClient,
    )

    await expect(
      service.getReview(record.requestId, signal),
    ).resolves.toEqual(record)

    expect(request).toHaveBeenCalledWith(
      `/api/corroboration/requests/${record.requestId}/review`,
      expect.any(Function),
      {
        method: 'GET',
        authenticated: true,
        expectedStatus: 200,
        signal,
      },
    )
  })

  it('rejects a review belonging to another request', async () => {
    const request = vi.fn(
      async (
        _path: string,
        decode: (input: unknown) => unknown,
      ) => decode({
        ...record,
        requestId: 'req_different',
      }),
    )

    const service = createCorroborationQueryService(
      { request } as unknown as ApiClient,
    )

    await expect(
      service.getReview(record.requestId),
    ).rejects.toThrow()
  })

  it('rejects invalid identifiers before sending a request', () => {
    const request = vi.fn()

    const service = createCorroborationQueryService(
      { request } as unknown as ApiClient,
    )

    expect(
      () => service.getReview('../private'),
    ).toThrow()

    expect(request).not.toHaveBeenCalled()
  })

  it('does not convert dependency failures into an empty list', async () => {
    const error = new Error('DEPENDENCY_UNAVAILABLE')

    const request = vi.fn().mockRejectedValue(error)

    const service = createCorroborationQueryService(
      { request } as unknown as ApiClient,
    )

    await expect(
      service.getOpportunities(),
    ).rejects.toBe(error)
  })

  it('does not convert an access refusal into a successful review', async () => {
    const error = new Error('CORROBORATION_INELIGIBLE')

    const request = vi.fn().mockRejectedValue(error)

    const service = createCorroborationQueryService(
      { request } as unknown as ApiClient,
    )

    await expect(
      service.getReview(record.requestId),
    ).rejects.toBe(error)
  })
})
