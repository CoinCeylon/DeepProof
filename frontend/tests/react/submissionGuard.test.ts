import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  acquireSubmissionGuard,
  hasSubmissionGuard,
} from '../../src/utils/submissionGuard'

beforeEach(() => {
  vi.restoreAllMocks()
  window.localStorage.clear()
})

describe('Persistent submission guard', () => {
  it('allows the first submission', () => {
    expect(hasSubmissionGuard('sender', 'challenge')).toBe(false)
    expect(acquireSubmissionGuard('sender', 'challenge')).toBe(true)
  })

  it('blocks subsequent submissions', () => {
    expect(acquireSubmissionGuard('sender', 'challenge')).toBe(true)
    expect(acquireSubmissionGuard('sender', 'challenge')).toBe(false)
  })

  it('retains the stored guard', () => {
    acquireSubmissionGuard('sender', 'challenge')
    expect(hasSubmissionGuard('sender', 'challenge')).toBe(true)
  })

  it('isolates different users', () => {
    acquireSubmissionGuard('sender-1', 'challenge')
    expect(hasSubmissionGuard('sender-2', 'challenge')).toBe(false)
  })

  it('isolates different challenges', () => {
    acquireSubmissionGuard('sender', 'challenge-1')
    expect(hasSubmissionGuard('sender', 'challenge-2')).toBe(false)
  })

  it('fails closed when storage cannot be read', () => {
    const spy = vi.spyOn(Storage.prototype, 'getItem')
      .mockImplementation(() => {
        throw new Error('Storage unavailable')
      })

    try {
      expect(hasSubmissionGuard('sender', 'challenge')).toBe(true)
      expect(acquireSubmissionGuard('sender', 'challenge')).toBe(false)
    } finally {
      spy.mockRestore()
    }
  })

  it('fails closed when storage cannot be written', () => {
    const spy = vi.spyOn(Storage.prototype, 'setItem')
      .mockImplementation(() => {
        throw new Error('Storage unavailable')
      })

    try {
      expect(acquireSubmissionGuard('sender', 'challenge')).toBe(false)
    } finally {
      spy.mockRestore()
    }
  })
})
