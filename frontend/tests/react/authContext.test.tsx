import { StrictMode } from 'react'

import {
  renderHook,
} from '@testing-library/react'

import {
  describe,
  expect,
  it,
} from 'vitest'

import type { ReactNode } from 'react'

import {
  AuthProvider,
} from '../../src/context/AuthProvider'

import {
  useAuth,
} from '../../src/hooks/useAuth'

function wrapper({
  children,
}: {
  children: ReactNode
}) {
  return (
    <AuthProvider>
      {children}
    </AuthProvider>
  )
}

function strictWrapper({
  children,
}: {
  children: ReactNode
}) {
  return (
    <StrictMode>
      <AuthProvider>
        {children}
      </AuthProvider>
    </StrictMode>
  )
}

describe('Authentication context', () => {
  it('starts with no authenticated identity', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    expect(result.current.identity).toBeNull()
  })

  it('starts in the signed-out state', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    expect(result.current.status).toBe(
      'signed-out',
    )
  })

  it('starts unauthenticated', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    expect(
      result.current.isAuthenticated,
    ).toBe(false)
  })

  it('starts with session version zero', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    expect(
      result.current.sessionVersion,
    ).toBe(0)
  })

  it('provides a valid session signal', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    expect(
      result.current.sessionSignal,
    ).toBeInstanceOf(AbortSignal)
  })

  it('starts with an active session signal', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    expect(
      result.current.sessionSignal.aborted,
    ).toBe(false)
  })

  it('exposes the shared API client', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    expect(
      result.current.apiClient.request,
    ).toBeTypeOf('function')
  })

  it('exposes identity selection', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    expect(
      result.current.selectIdentity,
    ).toBeTypeOf('function')
  })

  it('exposes identity refresh', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    expect(
      result.current.refreshIdentity,
    ).toBeTypeOf('function')
  })

  it('exposes sign-out', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    expect(
      result.current.signOut,
    ).toBeTypeOf('function')
  })

  it('does not expose access tokens', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    expect(result.current).not.toHaveProperty(
      'accessToken',
    )

    expect(result.current).not.toHaveProperty(
      'sessionRef',
    )

    expect(result.current).not.toHaveProperty(
      'expiresAt',
    )
  })

  it('preserves the API client across rerenders', () => {
    const { result, rerender } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    const originalClient =
      result.current.apiClient

    rerender()

    expect(
      result.current.apiClient,
    ).toBe(originalClient)
  })

  it('preserves the session scope across rerenders', () => {
    const { result, rerender } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    const originalSignal =
      result.current.sessionSignal

    const originalVersion =
      result.current.sessionVersion

    rerender()

    expect(
      result.current.sessionSignal,
    ).toBe(originalSignal)

    expect(
      result.current.sessionVersion,
    ).toBe(originalVersion)

    expect(originalSignal.aborted).toBe(false)
  })

  it('keeps separate providers isolated', () => {
    const first = renderHook(
      () => useAuth(),
      { wrapper },
    )

    const second = renderHook(
      () => useAuth(),
      { wrapper },
    )

    expect(
      first.result.current.sessionSignal,
    ).not.toBe(
      second.result.current.sessionSignal,
    )

    expect(
      first.result.current.apiClient,
    ).not.toBe(
      second.result.current.apiClient,
    )

    const firstSignal =
      first.result.current.sessionSignal

    const secondSignal =
      second.result.current.sessionSignal

    first.unmount()

    expect(firstSignal.aborted).toBe(true)

    expect(secondSignal.aborted).toBe(false)
  })
})

describe('useAuth provider requirement', () => {
  it('rejects usage outside AuthProvider', () => {
    expect(() => {
      renderHook(() => useAuth())
    }).toThrow(
      'useAuth must be used within an AuthProvider.',
    )
  })
})

describe('Authentication context lifecycle', () => {
  it('aborts the session signal on unmount', () => {
    const { result, unmount } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    const signal = result.current.sessionSignal

    expect(signal.aborted).toBe(false)

    unmount()

    expect(signal.aborted).toBe(true)
  })

  it('maintains signed-out state in StrictMode', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper: strictWrapper },
    )

    expect(result.current.identity).toBeNull()

    expect(result.current.status).toBe(
      'signed-out',
    )

    expect(
      result.current.isAuthenticated,
    ).toBe(false)
  })

  it('maintains an active session signal in StrictMode', () => {
    const { result } = renderHook(
      () => useAuth(),
      { wrapper: strictWrapper },
    )

    expect(
      result.current.sessionSignal.aborted,
    ).toBe(false)
  })

  it('aborts the active StrictMode scope on unmount', () => {
    const { result, unmount } = renderHook(
      () => useAuth(),
      { wrapper: strictWrapper },
    )

    const signal = result.current.sessionSignal

    expect(signal.aborted).toBe(false)

    unmount()

    expect(signal.aborted).toBe(true)
  })
})

describe('Root-level StrictMode compatibility', () => {
  it('maintains an active session scope under root StrictMode', () => {
    const { result, unmount } = renderHook(
      () => useAuth(),
      {
        wrapper,
        reactStrictMode: true,
      },
    )

    expect(result.current.identity).toBeNull()

    expect(result.current.status).toBe(
      'signed-out',
    )

    expect(
      result.current.isAuthenticated,
    ).toBe(false)

    const signal = result.current.sessionSignal

    expect(signal.aborted).toBe(false)

    unmount()

    expect(signal.aborted).toBe(true)
  })
})