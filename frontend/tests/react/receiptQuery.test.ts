import { describe, expect, it, vi } from 'vitest'

import {
  createReceiptQueryService,
  decodeReceiptHistory,
  decodeReceiptHistoryItem,
  validateReceiptPage,
} from '../../src/services/receiptQuery'

import type {
  ApiClient,
} from '../../src/services/apiClient'

const REQUEST_ID =
  'req_12345678-1234-4234-8234-123456789abc'

const RECEIPT_ID =
  'rcpt_12345678-1234-4234-8234-123456789abc'

function record(
  overrides: Record<string, unknown> = {},
) {
  return {
    requestId: REQUEST_ID,
    receiptId: RECEIPT_ID,
    outcome: 'DIRECTLY_AUTHORISED',
    reasonCode: 'SENDER_CONFIRMED',
    policyVersion: 1,
    finalisedAt: '2026-12-09T10:00:00Z',
    receiptAvailable: true,
    cardanoStatus: 'CONFIRMED',
    ...overrides,
  }
}

describe('receipt history validation', () => {
  it('accepts an empty history', () => {
    expect(
      decodeReceiptHistory({ receipts: [] }),
    ).toEqual({ receipts: [] })
  })

  it('preserves the original receipt information', () => {
    const source = record()

    expect(
      decodeReceiptHistoryItem(source),
    ).toEqual(source)
  })

  it.each([
    ['DIRECTLY_AUTHORISED', 'SENDER_CONFIRMED'],
    ['REJECTED', 'SENDER_REJECTED'],
    ['CORROBORATED_NOT_AUTHORISED', 'THRESHOLD_MET'],
    ['UNVERIFIED', 'CORROBORATION_CONFLICT'],
    ['UNVERIFIED', 'CORROBORATION_CONCERN'],
    ['UNVERIFIED', 'THRESHOLD_NOT_MET'],
    ['UNVERIFIED', 'NO_CORROBORATION'],
  ])('preserves %s / %s', (outcome, reasonCode) => {
    expect(
      decodeReceiptHistoryItem(
        record({ outcome, reasonCode }),
      ).outcome,
    ).toBe(outcome)
  })

  it.each([
    'PENDING',
    'CONFIRMED',
    'FAILED',
  ])('preserves registration %s', cardanoStatus => {
    expect(
      decodeReceiptHistoryItem(
        record({ cardanoStatus }),
      ).cardanoStatus,
    ).toBe(cardanoStatus)
  })

  it('preserves outcome when receipt is unavailable', () => {
    const result = decodeReceiptHistoryItem(
      record({
        receiptId: null,
        receiptAvailable: false,
        cardanoStatus: 'UNAVAILABLE',
      }),
    )

    expect(result.receiptId).toBeNull()
    expect(result.receiptAvailable).toBe(false)
    expect(result.outcome).toBe('DIRECTLY_AUTHORISED')
  })

  it.each([
    { requestId: 'invalid' },
    { receiptId: 'invalid' },
    { receiptId: null },
    { outcome: 'CANCELLED' },
    { outcome: 'confirmed' },
    { reasonCode: 'NO_CORROBORATION' },
    { policyVersion: 0 },
    { policyVersion: -1 },
    { policyVersion: 1.5 },
    { policyVersion: '1' },
    { policyVersion: Number.MAX_SAFE_INTEGER + 1 },
    { finalisedAt: 'invalid' },
    { finalisedAt: '2026-02-30T10:00:00Z' },
    { finalisedAt: '2026-12-09T10:00:00' },
    { receiptAvailable: 'true' },
    { receiptAvailable: false },
    { cardanoStatus: 'UNKNOWN' },
    {
      receiptId: null,
      receiptAvailable: false,
      cardanoStatus: 'CONFIRMED',
    },
    { privateSessionReference: 'unexpected' },
  ])('rejects invalid fields: %j', overrides => {
    expect(() =>
      decodeReceiptHistoryItem(record(overrides)),
    ).toThrow()
  })

  it('rejects missing fields', () => {
    const source: Record<string, unknown> = record()

    delete source.reasonCode

    expect(() =>
      decodeReceiptHistoryItem(source),
    ).toThrow()
  })

  it.each([
    null,
    [],
    {},
    { receipts: null },
    { receipts: {} },
    { receipts: [], extra: true },
    { receipts: Array.from({ length: 21 }, () => record()) },
  ])('rejects malformed history: %j', value => {
    expect(() => decodeReceiptHistory(value)).toThrow()
  })

  it('rejects duplicate request IDs', () => {
    expect(() =>
      decodeReceiptHistory({
        receipts: [record(), record()],
      }),
    ).toThrow()
  })

  it('rejects duplicate receipt IDs', () => {
    expect(() =>
      decodeReceiptHistory({
        receipts: [
          record(),
          record({
            requestId:
              'req_12345678-1234-4234-8234-123456789abb',
          }),
        ],
      }),
    ).toThrow()
  })

  it('rejects incorrect chronological order', () => {
    expect(() =>
      decodeReceiptHistory({
        receipts: [
          record(),
          record({
            requestId:
              'req_12345678-1234-4234-8234-123456789abb',
            receiptId:
              'rcpt_12345678-1234-4234-8234-123456789abb',
            finalisedAt: '2026-12-10T10:00:00Z',
          }),
        ],
      }),
    ).toThrow()
  })

  it('freezes validated response data', () => {
    const result = decodeReceiptHistory({
      receipts: [record()],
    })

    expect(Object.isFrozen(result)).toBe(true)
    expect(Object.isFrozen(result.receipts)).toBe(true)
    expect(Object.isFrozen(result.receipts[0])).toBe(true)
  })
})

describe('receipt history pagination', () => {
  it.each([
    [1, 0],
    [20, 0],
    [20, 1000000],
  ])('accepts limit %s offset %s', (limit, offset) => {
    expect(() =>
      validateReceiptPage(limit, offset),
    ).not.toThrow()
  })

  it.each([
    [0, 0],
    [21, 0],
    [1.5, 0],
    [20, -1],
    [20, 1000001],
    [20, 1.5],
    [NaN, 0],
    [Infinity, 0],
  ])('rejects limit %s offset %s', (limit, offset) => {
    expect(() =>
      validateReceiptPage(limit, offset),
    ).toThrow()
  })
})

describe('authenticated receipt query service', () => {
  it('uses the shared authenticated API client', async () => {
    const request = vi.fn().mockResolvedValue({
      receipts: [],
    })

    const service = createReceiptQueryService({
      request,
    } as unknown as ApiClient)

    const signal = new AbortController().signal

    await service.getHistory(10, 20, signal)

    expect(request).toHaveBeenCalledWith(
      '/api/receipts?limit=10&offset=20',
      decodeReceiptHistory,
      {
        method: 'GET',
        authenticated: true,
        expectedStatus: 200,
        signal,
      },
    )
  })

  it('rejects invalid pagination before transport', async () => {
    const request = vi.fn()

    const service = createReceiptQueryService({
      request,
    } as unknown as ApiClient)

    await expect(
      service.getHistory(21, 0),
    ).rejects.toThrow()

    expect(request).not.toHaveBeenCalled()
  })

  it('does not request after session cancellation', async () => {
    const request = vi.fn()

    const service = createReceiptQueryService({
      request,
    } as unknown as ApiClient)

    const controller = new AbortController()
    controller.abort()

    await expect(
      service.getHistory(20, 0, controller.signal),
    ).rejects.toThrow()

    expect(request).not.toHaveBeenCalled()
  })

  it('rejects a response after cancellation', async () => {
    const controller = new AbortController()

    const request = vi.fn().mockImplementation(async () => {
      controller.abort()

      return { receipts: [] }
    })

    const service = createReceiptQueryService({
      request,
    } as unknown as ApiClient)

    await expect(
      service.getHistory(20, 0, controller.signal),
    ).rejects.toThrow()
  })

  it('rejects a response exceeding requested page size', async () => {
    const request = vi.fn().mockResolvedValue({
      receipts: [record(), record()],
    })

    const service = createReceiptQueryService({
      request,
    } as unknown as ApiClient)

    await expect(
      service.getHistory(1, 0),
    ).rejects.toThrow()
  })

  it('propagates transport failures without fake data', async () => {
    const request = vi.fn().mockRejectedValue(
      new Error('Access denied'),
    )

    const service = createReceiptQueryService({
      request,
    } as unknown as ApiClient)

    await expect(
      service.getHistory(),
    ).rejects.toThrow('Access denied')
  })
})


describe('independent receipt and registration availability', () => {
  it('preserves an available receipt with unavailable registration', () => {
    const source = record({
      receiptAvailable: true,
      cardanoStatus: 'UNAVAILABLE',
    })

    expect(decodeReceiptHistoryItem(source)).toEqual(source)
  })

  it('does not discard the original receipt ID', () => {
    const result = decodeReceiptHistoryItem(
      record({
        cardanoStatus: 'UNAVAILABLE',
      }),
    )

    expect(result.receiptId).toBe(RECEIPT_ID)
    expect(result.receiptAvailable).toBe(true)
    expect(result.outcome).toBe('DIRECTLY_AUTHORISED')
  })

  it('preserves an unavailable receipt without inventing an ID', () => {
    const result = decodeReceiptHistoryItem(
      record({
        receiptId: null,
        receiptAvailable: false,
        cardanoStatus: 'UNAVAILABLE',
      }),
    )

    expect(result.receiptId).toBeNull()
    expect(result.receiptAvailable).toBe(false)
  })
})
