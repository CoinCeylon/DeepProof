import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useRequestEvidence } from '../../src/hooks/useRequestEvidence'

const mocks = vi.hoisted(() => ({
  auth: {
    identity: {
      userId: 'user-a',
      deviceId: 'device-a',
      simulated: false,
    },
    isAuthenticated: true,
    sessionVersion: 1,
    sessionSignal: new AbortController().signal,
  },
  getRequestEvidence: vi.fn(),
}))

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: () => mocks.auth,
}))

const service = {
  getRequestEvidence: mocks.getRequestEvidence,
}

vi.mock('../../src/hooks/useRequestService', () => ({
  useRequestService: () => service,
}))

const requestA = 'req_12345678-1234-4234-8234-123456789abc'
const requestB = 'req_87654321-4321-4321-8321-abcdef123456'

function evidence(marker: string) {
  return {
    simulated: false,
    directResponse: 'Confirmed',
    requestIntegrity: marker,
    digitalSignature: 'Verified',
    deviceTrustAtSigning: 'Verified',
    deviceTrustAtAcceptance: 'Verified',
    currentDeviceTrust: 'Verified',
    midnightDirect: 'Not required',
    midnightCorroboration: 'Not applicable',
    proofMode: 'Not applicable',
    receiptAvailability: 'Available',
    cardanoRegistration: 'Confirmed',
    network: 'preprod',
  }
}

function deferred<T>() {
  let resolve!: (value: T) => void

  const promise = new Promise<T>((yes) => {
    resolve = yes
  })

  return { promise, resolve }
}

describe('Request evidence isolation', () => {
  beforeEach(() => {
    mocks.getRequestEvidence.mockReset()

    mocks.auth = {
      identity: {
        userId: 'user-a',
        deviceId: 'device-a',
        simulated: false,
      },
      isAuthenticated: true,
      sessionVersion: 1,
      sessionSignal: new AbortController().signal,
    }
  })

  it('loads evidence for a real authenticated identity', async () => {
    mocks.getRequestEvidence.mockResolvedValue(
      evidence('Verified'),
    )

    const { result } = renderHook(() =>
      useRequestEvidence(requestA, true, 'revision-1'),
    )

    await waitFor(() => {
      expect(result.current.evidence?.requestIntegrity)
        .toBe('Verified')
    })

    expect(mocks.getRequestEvidence).toHaveBeenCalledWith(
      requestA,
      expect.any(AbortSignal),
    )
  })

  it.each([
    'disabled',
    'unauthenticated',
    'simulated',
    'aborted',
  ])('blocks retrieval when %s', async (condition) => {
    let enabled = true

    if (condition === 'disabled') enabled = false

    if (condition === 'unauthenticated') {
      mocks.auth.isAuthenticated = false
    }

    if (condition === 'simulated') {
      mocks.auth.identity.simulated = true
    }

    if (condition === 'aborted') {
      const controller = new AbortController()
      controller.abort()
      mocks.auth.sessionSignal = controller.signal
    }

    const { result } = renderHook(() =>
      useRequestEvidence(requestA, enabled, 'revision-1'),
    )

    await act(async () => {
      await Promise.resolve()
    })

    expect(result.current.evidence).toBeUndefined()
    expect(mocks.getRequestEvidence).not.toHaveBeenCalled()
  })

  it.each([
    'account',
    'device',
    'session-version',
    'session-signal',
    'request',
    'revision',
    'logout',
    'disabled',
    'simulated',
  ])('clears old evidence after %s changes', async (change) => {
    mocks.getRequestEvidence.mockResolvedValueOnce(
      evidence('OLD_EVIDENCE'),
    )

    const next = deferred<ReturnType<typeof evidence>>()

    mocks.getRequestEvidence.mockReturnValue(next.promise)

    const { result, rerender } = renderHook(
      ({ id, enabled, revision }) =>
        useRequestEvidence(id, enabled, revision),
      {
        initialProps: {
          id: requestA,
          enabled: true,
          revision: 'revision-1',
        },
      },
    )

    await waitFor(() => {
      expect(result.current.evidence?.requestIntegrity)
        .toBe('OLD_EVIDENCE')
    })

    let id = requestA
    let enabled = true
    let revision = 'revision-1'

    switch (change) {
      case 'account':
        mocks.auth.identity = {
          ...mocks.auth.identity,
          userId: 'user-b',
        }
        break

      case 'device':
        mocks.auth.identity = {
          ...mocks.auth.identity,
          deviceId: 'device-b',
        }
        break

      case 'session-version':
        mocks.auth.sessionVersion += 1
        break

      case 'session-signal':
        mocks.auth.sessionSignal =
          new AbortController().signal
        break

      case 'request':
        id = requestB
        break

      case 'revision':
        revision = 'revision-2'
        break

      case 'logout':
        mocks.auth.isAuthenticated = false
        break

      case 'disabled':
        enabled = false
        break

      case 'simulated':
        mocks.auth.identity.simulated = true
        break
    }

    rerender({ id, enabled, revision })

    expect(result.current.evidence).toBeUndefined()

    await act(async () => {
      next.resolve(evidence('NEW_EVIDENCE'))
    })

    if (['logout', 'disabled', 'simulated'].includes(change)) {
      expect(result.current.evidence).toBeUndefined()
    } else {
      await waitFor(() => {
        expect(result.current.evidence?.requestIntegrity)
          .toBe('NEW_EVIDENCE')
      })
    }
  })

  it('discards a delayed response after logout', async () => {
    const controller = new AbortController()
    mocks.auth.sessionSignal = controller.signal

    const old = deferred<ReturnType<typeof evidence>>()

    mocks.getRequestEvidence.mockReturnValue(old.promise)

    const { result, rerender } = renderHook(() =>
      useRequestEvidence(requestA, true, 'revision-1'),
    )

    await waitFor(() => {
      expect(mocks.getRequestEvidence).toHaveBeenCalled()
    })

    const signal = mocks.getRequestEvidence.mock.calls[0]?.[1]

    act(() => {
      controller.abort()
      mocks.auth.isAuthenticated = false
      mocks.auth.sessionVersion += 1
    })

    rerender()

    expect(signal.aborted).toBe(true)

    await act(async () => {
      old.resolve(evidence('STALE_EVIDENCE'))
    })

    expect(result.current.evidence).toBeUndefined()
  })

  it('discards delayed evidence after request navigation', async () => {
    const old = deferred<ReturnType<typeof evidence>>()
    const next = deferred<ReturnType<typeof evidence>>()

    mocks.getRequestEvidence.mockImplementation((id: string) =>
      id === requestA ? old.promise : next.promise,
    )

    const { result, rerender } = renderHook(
      ({ id }) => useRequestEvidence(id, true, 'revision-1'),
      { initialProps: { id: requestA } },
    )

    await waitFor(() => {
      expect(mocks.getRequestEvidence).toHaveBeenCalledWith(
        requestA,
        expect.any(AbortSignal),
      )
    })

    rerender({ id: requestB })

    await waitFor(() => {
      expect(mocks.getRequestEvidence).toHaveBeenCalledWith(
        requestB,
        expect.any(AbortSignal),
      )
    })

    await act(async () => {
      next.resolve(evidence('CURRENT_REQUEST'))
    })

    await waitFor(() => {
      expect(result.current.evidence?.requestIntegrity)
        .toBe('CURRENT_REQUEST')
    })

    await act(async () => {
      old.resolve(evidence('STALE_REQUEST'))
    })

    expect(result.current.evidence?.requestIntegrity)
      .toBe('CURRENT_REQUEST')
  })

  it('clears outdated evidence after refresh failure', async () => {
    mocks.getRequestEvidence.mockResolvedValueOnce(
      evidence('OLD_EVIDENCE'),
    )

    const { result } = renderHook(() =>
      useRequestEvidence(requestA, true, 'revision-1'),
    )

    await waitFor(() => {
      expect(result.current.evidence?.requestIntegrity)
        .toBe('OLD_EVIDENCE')
    })

    mocks.getRequestEvidence.mockRejectedValue(
      new Error('Evidence unavailable'),
    )

    act(() => {
      result.current.refresh()
    })

    await waitFor(() => {
      expect(result.current.state.status).toBe('error')
    })

    expect(result.current.evidence).toBeUndefined()
  })
})
