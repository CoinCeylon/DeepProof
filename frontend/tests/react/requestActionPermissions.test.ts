import { describe, expect, it } from 'vitest'

import {
  decodeWaitingStatus,
} from '../../src/utils/responseValidators'

const REQUEST_ID =
  'req_12345678-1234-4234-8234-123456789abc'

function waiting(
  overrides: Record<string, unknown> = {},
): Record<string, unknown> {
  return {
    requestId: REQUEST_ID,
    requestStatus: 'delivered',
    challengeState: 'issued',
    serverTime: '2026-12-09T10:00:00Z',
    expiresAt: '2026-12-09T10:10:00Z',
    corroborationAvailableAt: '2026-12-09T10:05:00Z',
    corroborationAvailable: false,
    earlyCorroborationRequestedAt: null,
    corroborationCount: 0,
    supportingCount: 0,
    concernCount: 0,
    requiredCorroborations: 2,
    policyVersion: 1,
    outcome: 'UNVERIFIED',
    reasonCode: 'AWAITING_RESPONSES',
    isFinal: false,
    canCancel: false,
    canRequestEarlyCorroboration: false,
    ...overrides,
  }
}

describe('Authoritative request action permissions', () => {
  it.each([
    [false, false],
    [true, false],
    [false, true],
    [true, true],
  ])(
    'preserves independent permissions: cancel=%s early=%s',
    (canCancel, canRequestEarlyCorroboration) => {
      const result = decodeWaitingStatus(
        waiting({
          canCancel,
          canRequestEarlyCorroboration,
        }),
      )

      expect(result.canCancel).toBe(canCancel)

      expect(result.canRequestEarlyCorroboration)
        .toBe(canRequestEarlyCorroboration)
    },
  )

  it('fails closed when both permissions are absent', () => {
    const payload = waiting()

    delete payload.canCancel
    delete payload.canRequestEarlyCorroboration

    const result = decodeWaitingStatus(payload)

    expect(result.canCancel).toBe(false)

    expect(result.canRequestEarlyCorroboration)
      .toBe(false)
  })

  it('does not infer cancellation from early permission', () => {
    const payload = waiting({
      canRequestEarlyCorroboration: true,
    })

    delete payload.canCancel

    const result = decodeWaitingStatus(payload)

    expect(result.canCancel).toBe(false)

    expect(result.canRequestEarlyCorroboration)
      .toBe(true)
  })

  it('does not infer early permission from cancellation', () => {
    const payload = waiting({
      canCancel: true,
    })

    delete payload.canRequestEarlyCorroboration

    const result = decodeWaitingStatus(payload)

    expect(result.canCancel).toBe(true)

    expect(result.canRequestEarlyCorroboration)
      .toBe(false)
  })

  describe.each([
    'canCancel',
    'canRequestEarlyCorroboration',
  ])('Malformed permission: %s', (field) => {
    it.each([
      'true',
      'false',
      1,
      0,
      null,
      {},
      [],
    ])('rejects nonboolean value %j', (value) => {
      expect(() =>
        decodeWaitingStatus(
          waiting({
            [field]: value,
          }),
        ),
      ).toThrow()
    })
  })

  describe.each([
    'canCancel',
    'canRequestEarlyCorroboration',
  ])('Lifecycle consistency: %s', (field) => {
    it.each([
      [
        'exact expiry',
        {
          serverTime: '2026-12-09T10:10:00Z',
        },
      ],
      [
        'after expiry',
        {
          serverTime: '2026-12-09T10:11:00Z',
        },
      ],
      [
        'final outcome',
        {
          isFinal: true,
        },
      ],
      [
        'wrong provisional reason',
        {
          reasonCode: 'REQUEST_CANCELLED',
        },
      ],
      [
        'missing provisional outcome',
        {
          outcome: null,
        },
      ],
      [
        'cancelled lifecycle',
        {
          requestStatus: 'cancelled',
          challengeState: 'cancelled',
          isFinal: true,
          outcome: null,
          reasonCode: 'REQUEST_CANCELLED',
        },
      ],
      [
        'confirmed lifecycle',
        {
          requestStatus: 'confirmed',
          challengeState: 'used',
          isFinal: true,
          outcome: 'CONFIRMED',
        },
      ],
      [
        'rejected lifecycle',
        {
          requestStatus: 'rejected',
          challengeState: 'used',
          isFinal: true,
          outcome: 'REJECTED',
        },
      ],
      [
        'expired lifecycle',
        {
          requestStatus: 'expired',
          challengeState: 'expired',
          isFinal: true,
        },
      ],
      [
        'contradictory challenge state',
        {
          challengeState: 'used',
        },
      ],
    ] as const)(
      'rejects permission during %s',
      (_label, overrides) => {
        expect(() =>
          decodeWaitingStatus(
            waiting({
              ...overrides,
              [field]: true,
            }),
          ),
        ).toThrow()
      },
    )
  })

  describe('Early corroboration permission', () => {
    it.each([
      [
        'already available',
        {
          corroborationAvailable: true,
        },
      ],
      [
        'already requested',
        {
          earlyCorroborationRequestedAt:
            '2026-12-09T09:59:00Z',
        },
      ],
      [
        'exact normal unlock',
        {
          serverTime: '2026-12-09T10:05:00Z',
        },
      ],
      [
        'after normal unlock',
        {
          serverTime: '2026-12-09T10:06:00Z',
        },
      ],
    ] as const)(
      'rejects early permission when %s',
      (_label, overrides) => {
        expect(() =>
          decodeWaitingStatus(
            waiting({
              ...overrides,
              canRequestEarlyCorroboration: true,
            }),
          ),
        ).toThrow()
      },
    )

    it('permits cancellation after normal corroboration unlock', () => {
      const result = decodeWaitingStatus(
        waiting({
          serverTime: '2026-12-09T10:06:00Z',
          corroborationAvailable: true,
          canCancel: true,
          canRequestEarlyCorroboration: false,
        }),
      )

      expect(result.canCancel).toBe(true)

      expect(result.canRequestEarlyCorroboration)
        .toBe(false)
    })

    it('does not treat accepted corroboration alone as cancellation refusal', () => {
      const result = decodeWaitingStatus(
        waiting({
          serverTime: '2026-12-09T10:06:00Z',
          corroborationAvailable: true,
          corroborationCount: 1,
          supportingCount: 1,
          canCancel: true,
        }),
      )

      expect(result.canCancel).toBe(true)
    })
  })

  it('preserves a terminal cancelled status with both permissions denied', () => {
    const result = decodeWaitingStatus(
      waiting({
        requestStatus: 'cancelled',
        challengeState: 'cancelled',
        outcome: null,
        reasonCode: 'REQUEST_CANCELLED',
        isFinal: true,
      }),
    )

    expect(result.requestStatus).toBe('cancelled')

    expect(result.challengeState).toBe('cancelled')

    expect(result.outcome).toBeNull()

    expect(result.canCancel).toBe(false)

    expect(result.canRequestEarlyCorroboration)
      .toBe(false)
  })
})