import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useDirectDecision } from '../../src/hooks/useDirectDecision'

const mocks = vi.hoisted(() => ({
  getReview: vi.fn(),
  getStatus: vi.fn(),
  submit: vi.fn(),
  auth: {
    identity: {
      userId: 'sender-1',
      deviceId: 'device-1',
      simulated: true,
    },
    sessionVersion: 1,
    sessionSignal: new AbortController().signal,
    apiClient: {},
  },
}))

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: () => mocks.auth,
}))

vi.mock('../../src/services/decisionStatusService', () => ({ getDecisionStatus: mocks.getStatus }))

vi.mock('../../src/services/decisionService', () => ({
  createDecisionService: () => ({
    getReview: mocks.getReview,
    submit: mocks.submit,
  }),
}))

const challengeId =
  'ch_87654321-4321-4321-8321-cba987654321'

const requestId =
  'req_12345678-1234-4234-8234-123456789abc'

function reviewFixture() {
  return {
    requestId,
    challengeId,
    requestHash: 'a'.repeat(64),
    challengeState: 'issued',
    requestStatus: 'delivered',
    isExpectedSender: true,
    policyVersion: 1,
    expiresAt: '2026-12-02T10:10:00Z',
    requestDetails: {
      expectedSenderId: 'sender-1',
      requesterId: 'requester-1',
    },
  }
}

function accepted(decision: 'CONFIRMED' | 'REJECTED') {
  return {
    success: true,
    requestId,
    decision,
    status: decision === 'CONFIRMED'
      ? 'confirmed'
      : 'rejected',
    signedAt: '2026-12-02T10:01:00Z',
    signature: 'example-signature',
    deviceId: 'device-1',
  }
}

beforeEach(() => {
  window.localStorage.clear()
  vi.resetAllMocks()
  mocks.auth.sessionVersion = 1
  mocks.auth.sessionSignal = new AbortController().signal
  mocks.getReview.mockResolvedValue(reviewFixture())
  mocks.getStatus.mockResolvedValue({ requestId, challengeId, state: 'PENDING', decision: null })
})

describe('Person 3 direct decision workflow', () => {
  it('loads an eligible sender review', async () => {
    const { result } = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(result.current.canRespond).toBe(true)
    })
  })

  it.each(['CONFIRMED', 'REJECTED'] as const)(
    'accepts %s and prevents another response',
    async decision => {
      mocks.submit.mockResolvedValue(accepted(decision))

      const { result } = renderHook(
        () => useDirectDecision(challengeId),
      )

      await waitFor(() => {
        expect(result.current.canRespond).toBe(true)
      })

      await act(async () => {
        await result.current.submit(decision)
      })

      expect(result.current.result?.decision).toBe(decision)
      expect(result.current.canRespond).toBe(false)

      await act(async () => {
        await result.current.submit(decision)
      })

      expect(mocks.submit).toHaveBeenCalledTimes(1)
    },
  )

  it('prevents simultaneous duplicate submissions', async () => {
    mocks.submit.mockResolvedValue(accepted('CONFIRMED'))

    const { result } = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(result.current.canRespond).toBe(true)
    })

    await act(async () => {
      await Promise.all([
        result.current.submit('CONFIRMED'),
        result.current.submit('CONFIRMED'),
      ])
    })

    expect(mocks.submit).toHaveBeenCalledTimes(1)
  })

  it.each([
    ['cancelled', 'cancelled'],
    ['expired', 'expired'],
    ['confirmed', 'used'],
    ['rejected', 'used'],
    ['created', 'issued'],
  ])('blocks responses for %s', async (requestStatus, challengeState) => {
    mocks.getReview.mockResolvedValue({
      ...reviewFixture(),
      requestStatus,
      challengeState,
    })

    const { result } = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(result.current.loading).toBe(false)
    })

    expect(result.current.canRespond).toBe(false)

    await act(async () => {
      await result.current.submit('CONFIRMED')
    })

    expect(mocks.submit).not.toHaveBeenCalled()
  })

  it('blocks an ineligible sender', async () => {
    mocks.getReview.mockResolvedValue({
      ...reviewFixture(),
      isExpectedSender: false,
    })

    const { result } = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(result.current.loading).toBe(false)
    })

    expect(result.current.canRespond).toBe(false)
  })

  it('blocks a mismatched sender identity', async () => {
    const review = reviewFixture()

    review.requestDetails.expectedSenderId = 'another-user'

    mocks.getReview.mockResolvedValue(review)

    const { result } = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(result.current.loading).toBe(false)
    })

    expect(result.current.canRespond).toBe(false)
  })

  it('fails closed when decision acceptance fails', async () => {
    mocks.submit.mockRejectedValue(
      new Error('DECISION_ALREADY_ACCEPTED'),
    )

    const { result } = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(result.current.canRespond).toBe(true)
    })

    await act(async () => {
      await result.current.submit('CONFIRMED')
    })

    expect(result.current.blocked).toBe(true)
    expect(result.current.result).toBeNull()
    expect(result.current.canRespond).toBe(false)
  })

  it('fails closed when review retrieval fails', async () => {
    mocks.getReview.mockRejectedValue(
      new Error('Request unavailable'),
    )

    const { result } = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(result.current.loading).toBe(false)
    })

    expect(result.current.review).toBeNull()
    expect(result.current.canRespond).toBe(false)
    expect(result.current.error).toBe('Request unavailable')
  })

  it('discards an old review after a session change', async () => {
    let resolveOld!: (value: unknown) => void

    mocks.getReview.mockImplementationOnce(
      () => new Promise(resolve => {
        resolveOld = resolve
      }),
    )

    const { result, rerender } = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(mocks.getReview).toHaveBeenCalledTimes(1)
    })

    mocks.auth.sessionVersion = 2
    mocks.auth.sessionSignal = new AbortController().signal

    mocks.getReview.mockResolvedValue({
      ...reviewFixture(),
      isExpectedSender: false,
    })

    rerender()

    await waitFor(() => {
      expect(result.current.loading).toBe(false)
    })

    await act(async () => {
      resolveOld(reviewFixture())
    })

    expect(result.current.canRespond).toBe(false)
    expect(result.current.review?.isExpectedSender).toBe(false)
  })
})


describe('Persistent direct submission protection', () => {
  it('blocks resubmission after successful acceptance and remount', async () => {
    mocks.submit.mockResolvedValue(accepted('CONFIRMED'))

    const first = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(first.result.current.canRespond).toBe(true)
    })

    await act(async () => {
      await first.result.current.submit('CONFIRMED')
    })

    first.unmount()

    const second = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(second.result.current.loading).toBe(false)
    })

    expect(second.result.current.blocked).toBe(true)
    expect(second.result.current.canRespond).toBe(false)

    await act(async () => {
      await second.result.current.submit('CONFIRMED')
    })

    expect(mocks.submit).toHaveBeenCalledTimes(1)
  })

  it('retains protection after an uncertain submission', async () => {
    mocks.submit.mockRejectedValue(
      new Error('Network failure'),
    )

    const first = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(first.result.current.canRespond).toBe(true)
    })

    await act(async () => {
      await first.result.current.submit('REJECTED')
    })

    first.unmount()

    const second = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(second.result.current.loading).toBe(false)
    })

    expect(second.result.current.blocked).toBe(true)
    expect(second.result.current.canRespond).toBe(false)

    await act(async () => {
      await second.result.current.submit('REJECTED')
    })

    expect(mocks.submit).toHaveBeenCalledTimes(1)
  })

  it('retains protection when navigation interrupts submission', async () => {
    let resolveSubmission!: (value: unknown) => void

    mocks.submit.mockImplementationOnce(
      () => new Promise(resolve => {
        resolveSubmission = resolve
      }),
    )

    const first = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(first.result.current.canRespond).toBe(true)
    })

    act(() => {
      void first.result.current.submit('CONFIRMED')
    })

    await waitFor(() => {
      expect(mocks.submit).toHaveBeenCalledTimes(1)
    })

    first.unmount()

    const second = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(second.result.current.loading).toBe(false)
    })

    expect(second.result.current.blocked).toBe(true)
    expect(second.result.current.canRespond).toBe(false)

    await act(async () => {
      resolveSubmission(accepted('CONFIRMED'))
    })

    expect(mocks.submit).toHaveBeenCalledTimes(1)
  })
})

describe('Authoritative submission reconciliation', () => {
  function historicalDecision() {
    return {
      requestId,
      challengeId,
      state: 'ACCEPTED',
      decision: {
        requestId,
        decision: 'CONFIRMED',
        deviceId: 'device-1',
        signedAt: '2026-12-02T10:01:00Z',
        receivedAt: '2026-12-02T10:01:01Z',
        acceptedAt: '2026-12-02T10:01:02Z',
      },
    }
  }

  it('recovers an accepted decision after network failure', async () => {
    mocks.submit.mockRejectedValue(new Error('Network failure'))

    const { result } = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(result.current.canRespond).toBe(true)
    })

    mocks.getStatus.mockResolvedValue(historicalDecision())

    await act(async () => {
      await result.current.submit('CONFIRMED')
    })

    expect(mocks.getStatus).toHaveBeenCalledTimes(2)
    expect(result.current.status?.state).toBe('ACCEPTED')
    expect(result.current.status?.decision?.decision).toBe('CONFIRMED')
    expect(result.current.canRespond).toBe(false)
  })

  it.each(['PENDING', 'CANCELLED', 'EXPIRED', 'CLOSED'])(
    'retains protection after reconciliation returns %s',
    async state => {
      mocks.submit.mockRejectedValue(new Error('Network failure'))

      const { result } = renderHook(
        () => useDirectDecision(challengeId),
      )

      await waitFor(() => {
        expect(result.current.canRespond).toBe(true)
      })

      mocks.getStatus.mockResolvedValue({
        requestId,
        challengeId,
        state,
        decision: null,
      })

      await act(async () => {
        await result.current.submit('CONFIRMED')
      })

      expect(result.current.status?.state).toBe(state)
      expect(result.current.blocked).toBe(true)
      expect(result.current.canRespond).toBe(false)

      await act(async () => {
        await result.current.submit('REJECTED')
      })

      expect(mocks.submit).toHaveBeenCalledTimes(1)
    },
  )

  it('retains protection when reconciliation also fails', async () => {
    mocks.submit.mockRejectedValue(new Error('Network failure'))

    const { result } = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(result.current.canRespond).toBe(true)
    })

    mocks.getStatus.mockRejectedValue(new Error('Unavailable'))

    await act(async () => {
      await result.current.submit('CONFIRMED')
    })

    expect(result.current.blocked).toBe(true)
    expect(result.current.canRespond).toBe(false)
    expect(result.current.result).toBeNull()
  })

  it('rejects reconciliation for a different request', async () => {
    mocks.submit.mockRejectedValue(new Error('Network failure'))

    const { result } = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(result.current.canRespond).toBe(true)
    })

    mocks.getStatus.mockResolvedValue({
      ...historicalDecision(),
      requestId: 'req_00000000-0000-4000-8000-000000000001',
    })

    await act(async () => {
      await result.current.submit('CONFIRMED')
    })

    expect(result.current.status).toBeNull()
    expect(result.current.blocked).toBe(true)
    expect(result.current.canRespond).toBe(false)
  })

  it('loads historical acceptance without an actionable review', async () => {
    mocks.getStatus.mockResolvedValue(historicalDecision())

    const { result } = renderHook(
      () => useDirectDecision(challengeId),
    )

    await waitFor(() => {
      expect(result.current.loading).toBe(false)
    })

    expect(result.current.status?.state).toBe('ACCEPTED')
    expect(result.current.canRespond).toBe(false)
    expect(mocks.getReview).not.toHaveBeenCalled()
    expect(mocks.submit).not.toHaveBeenCalled()
  })
})
