import { describe, expect, it } from 'vitest'
import { decodeDecisionStatus } from '../../src/services/decisionStatusService'
const base = { requestId: 'req_12345678-1234-4234-8234-123456789abc', challengeId: 'ch_87654321-4321-4321-8321-cba987654321' }
describe('decision status contract', () => {
  it.each(['PENDING', 'CANCELLED', 'EXPIRED', 'CLOSED'])('accepts %s', state => {
    expect(decodeDecisionStatus({ ...base, state, decision: null }).state).toBe(state)
  })
  it('rejects accepted without evidence', () => {
    expect(() => decodeDecisionStatus({ ...base, state: 'ACCEPTED', decision: null })).toThrow()
  })
  it('rejects unexpected decision on pending', () => {
    expect(() => decodeDecisionStatus({ ...base, state: 'PENDING', decision: {} })).toThrow()
  })
})

describe('Accepted historical decision validation', () => {
  const evidence = {
    value: 'CONFIRMED',
    deviceId: 'device-1',
    signedAt: '2026-12-02T10:01:00Z',
    receivedAt: '2026-12-02T10:01:01Z',
    acceptedAt: '2026-12-02T10:01:02Z',
  }

  it.each(['CONFIRMED', 'REJECTED'])(
    'decodes accepted %s evidence',
    value => {
      const status = decodeDecisionStatus({
        ...base,
        state: 'ACCEPTED',
        decision: { ...evidence, value },
      })

      expect(status.state).toBe('ACCEPTED')
      expect(status.decision?.decision).toBe(value)
      expect(status.decision?.requestId).toBe(base.requestId)
      expect(status.decision?.deviceId).toBe('device-1')
    },
  )

  it('rejects receivedAt before signedAt', () => {
    expect(() => decodeDecisionStatus({
      ...base,
      state: 'ACCEPTED',
      decision: {
        ...evidence,
        receivedAt: '2026-12-02T10:00:59Z',
      },
    })).toThrow()
  })

  it('rejects acceptedAt before receivedAt', () => {
    expect(() => decodeDecisionStatus({
      ...base,
      state: 'ACCEPTED',
      decision: {
        ...evidence,
        acceptedAt: '2026-12-02T10:01:00Z',
      },
    })).toThrow()
  })

  it('rejects invalid decision values', () => {
    expect(() => decodeDecisionStatus({
      ...base,
      state: 'ACCEPTED',
      decision: { ...evidence, value: 'UNKNOWN' },
    })).toThrow()
  })

  it('rejects an empty device identifier', () => {
    expect(() => decodeDecisionStatus({
      ...base,
      state: 'ACCEPTED',
      decision: { ...evidence, deviceId: '' },
    })).toThrow()
  })

  it('rejects malformed timestamps', () => {
    expect(() => decodeDecisionStatus({
      ...base,
      state: 'ACCEPTED',
      decision: { ...evidence, signedAt: 'invalid' },
    })).toThrow()
  })

  it('rejects unknown lifecycle states', () => {
    expect(() => decodeDecisionStatus({
      ...base,
      state: 'UNKNOWN',
      decision: null,
    })).toThrow()
  })
})
