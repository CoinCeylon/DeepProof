import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  acquireCreationGuard,
  clearCreationGuard,
  hasPendingCreation,
} from '../../src/utils/requestCreationGuard'

beforeEach(() => {
  vi.restoreAllMocks()
  window.localStorage.clear()
})

describe('Persistent request creation protection', () => {
  it('allows the first submission', () => {
    expect(hasPendingCreation('user', 'circle')).toBe(false)
    expect(acquireCreationGuard('user', 'circle')).toBe(true)
  })

  it('blocks repeated submissions', () => {
    expect(acquireCreationGuard('user', 'circle')).toBe(true)
    expect(acquireCreationGuard('user', 'circle')).toBe(false)
  })

  it('persists independently of component state', () => {
    acquireCreationGuard('user', 'circle')
    expect(hasPendingCreation('user', 'circle')).toBe(true)
  })

  it('isolates accounts', () => {
    acquireCreationGuard('user-a', 'circle')
    expect(hasPendingCreation('user-b', 'circle')).toBe(false)
  })

  it('isolates circles', () => {
    acquireCreationGuard('user', 'circle-a')
    expect(hasPendingCreation('user', 'circle-b')).toBe(false)
  })

  it('clears a confirmed submission', () => {
    acquireCreationGuard('user', 'circle')
    expect(clearCreationGuard('user', 'circle')).toBe(true)
    expect(hasPendingCreation('user', 'circle')).toBe(false)
    expect(acquireCreationGuard('user', 'circle')).toBe(true)
  })

  it('does not clear another account guard', () => {
    acquireCreationGuard('user-a', 'circle')
    acquireCreationGuard('user-b', 'circle')
    clearCreationGuard('user-a', 'circle')
    expect(hasPendingCreation('user-b', 'circle')).toBe(true)
  })

  it('fails closed when storage reads fail', () => {
    vi.spyOn(Storage.prototype, 'getItem')
      .mockImplementation(() => {
        throw new Error('Storage unavailable')
      })

    expect(hasPendingCreation('user', 'circle')).toBe(true)
    expect(acquireCreationGuard('user', 'circle')).toBe(false)
  })

  it('fails closed when storage writes fail', () => {
    vi.spyOn(Storage.prototype, 'setItem')
      .mockImplementation(() => {
        throw new Error('Storage unavailable')
      })

    expect(acquireCreationGuard('user', 'circle')).toBe(false)
  })

  it('reports unsuccessful guard removal', () => {
    acquireCreationGuard('user', 'circle')

    vi.spyOn(Storage.prototype, 'removeItem')
      .mockImplementation(() => {
        throw new Error('Storage unavailable')
      })

    expect(clearCreationGuard('user', 'circle')).toBe(false)
    expect(hasPendingCreation('user', 'circle')).toBe(true)
  })

  it('does not store request contents or credentials', () => {
    acquireCreationGuard('user', 'circle')

    expect(window.localStorage.length).toBe(1)

    const storageKey = window.localStorage.key(0)
    expect(storageKey).not.toBeNull()
    expect(window.localStorage.getItem(storageKey!)).toBe('1')
  })
})
