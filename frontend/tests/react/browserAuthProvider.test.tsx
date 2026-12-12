import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ReactNode } from 'react'

import { AuthProvider } from '../../src/context/AuthProvider'
import { useAuth } from '../../src/hooks/useAuth'

const CONTEXT = 'a'.repeat(64)
const ROTATED = 'b'.repeat(64)

const DEVICE_ID =
  'dev_12345678-1234-1234-1234-123456789abc'

const USER_ID = 'user-alex'

function session(
  overrides: Record<string, unknown> = {},
) {
  return {
    userId: USER_ID,
    fullName: 'Alex Morgan',
    email: 'alex@example.com',
    emailVerified: false,
    deviceId: null,
    circleId: null,
    memberId: null,
    membershipStatus: null,
    deviceStatus: null,
    circleTrustStatus: null,
    verificationAccessGranted: false,
    simulated: false,
    deviceRecognitionAvailable: false,
    sessionContext: CONTEXT,
    sessionExpiresAt:
      new Date(Date.now() + 3600000).toISOString().replace('Z', '000Z'),
    expiresIn: 3599,
    ...overrides,
  }
}

function device() {
  return {
    deviceId: DEVICE_ID,
    ownerId: USER_ID,
    deviceName: 'Alex Laptop',
    deviceType: 'laptop',
    status: 'SUSPENDED',
    registeredAt: '2026-12-08T10:00:00.000000Z',
    lastUsed: null,
    compromisedAt: null,
  }
}

function response(value: unknown, status = 200) {
  return new Response(JSON.stringify(value), {
    status,
    headers: {
      'Content-Type': 'application/json',
    },
  })
}

function failure(status: number, code: string) {
  return response({
    detail: {
      code,
      message: code,
    },
  }, status)
}

function wrapper({ children }: { children: ReactNode }) {
  return (
    <AuthProvider browserAuthentication={true}>
      {children}
    </AuthProvider>
  )
}

function setup() {
  const fetcher = vi.fn(
    async (
      _input: RequestInfo | URL,
      _init?: RequestInit,
    ): Promise<Response> => {
      throw new Error('Unexpected HTTP request.')
    },
  )

  vi.stubGlobal('fetch', fetcher)

  return fetcher
}

function request(
  fetcher: ReturnType<typeof setup>,
  index: number,
) {
  const call = fetcher.mock.calls[index]

  if (!call || !call[1]) {
    throw new Error(`Missing request ${index}.`)
  }

  return {
    path: call[0],
    method: call[1].method,
    body: call[1].body,
    credentials: call[1].credentials,
    headers: new Headers(call[1].headers),
  }
}

async function signedOut(
  fetcher: ReturnType<typeof setup>,
) {
  fetcher.mockResolvedValueOnce(
    failure(401, 'UNAUTHENTICATED'),
  )

  const hook = renderHook(() => useAuth(), {
    wrapper,
  })

  await waitFor(() => {
    expect(hook.result.current.status)
      .toBe('signed-out')
  })

  return hook
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('Browser AuthProvider integration', () => {
  it('restores an authoritative browser session', async () => {
    const fetcher = setup()

    fetcher.mockResolvedValueOnce(
      response(session()),
    )

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('authenticated')
    })

    expect(result.current.identity?.userId)
      .toBe(USER_ID)

    expect(result.current.identity)
      .not.toHaveProperty('sessionContext')

    expect(result.current.identity)
      .not.toHaveProperty('accessToken')

    const sent = request(fetcher, 0)

    expect(sent.path).toBe('/api/auth/session')
    expect(sent.credentials).toBe('same-origin')

    expect(sent.headers.get('X-DeepProof-Browser'))
      .toBe('1')

    expect(sent.headers.has('Authorization'))
      .toBe(false)

    expect(
      sent.headers.has('X-DeepProof-Session-Context'),
    ).toBe(false)
  })

  it('remains signed out when no cookie session exists', async () => {
    const fetcher = setup()
    const { result } = await signedOut(fetcher)

    expect(result.current.identity).toBeNull()
    expect(result.current.isAuthenticated).toBe(false)
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('rejects an expired restored session', async () => {
    const fetcher = setup()

    fetcher.mockResolvedValueOnce(
      response(session({
        sessionExpiresAt:
          new Date(Date.now() - 1000).toISOString().replace('Z', '000Z'),
      })),
    )

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('signed-out')
    })

    expect(result.current.identity).toBeNull()
  })

  it('rejects simulated restoration', async () => {
    const fetcher = setup()

    fetcher.mockResolvedValueOnce(
      response(session({ simulated: true })),
    )

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('signed-out')
    })

    expect(result.current.identity).toBeNull()
  })

  it('rejects exposed bearer credentials', async () => {
    const fetcher = setup()

    fetcher.mockResolvedValueOnce(
      response(session({
        accessToken: 'unexpected-secret',
      })),
    )

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('signed-out')
    })
  })

  it('logs in without registering a new device automatically', async () => {
    const fetcher = setup()
    const { result } = await signedOut(fetcher)

    fetcher.mockResolvedValueOnce(
      response(session()),
    )

    await act(async () => {
      await result.current.loginAccount({
        email: 'alex@example.com',
        password: 'test-password',
      })
    })

    expect(result.current.status)
      .toBe('authenticated')

    expect(result.current.identity?.deviceId)
      .toBeNull()

    expect(fetcher).toHaveBeenCalledTimes(2)

    const sent = request(fetcher, 1)

    expect(sent.path).toBe('/api/auth/login')
    expect(sent.method).toBe('POST')
    expect(sent.headers.has('Authorization'))
      .toBe(false)
  })

  it('automatically binds a recognised returning device', async () => {
    const fetcher = setup()
    const { result } = await signedOut(fetcher)

    const initial = session({
      deviceRecognitionAvailable: true,
    })

    fetcher
      .mockResolvedValueOnce(response(initial))
      .mockResolvedValueOnce(response({
        sessionContext: ROTATED,
        sessionExpiresAt: initial.sessionExpiresAt,
        expiresAt: initial.sessionExpiresAt,
        expiresIn: 3598,
        verificationAccessGranted: false,
        device: device(),
      }))
      .mockResolvedValueOnce(response(session({
        deviceId: DEVICE_ID,
        deviceStatus: 'SUSPENDED',
        circleTrustStatus: 'NOT_APPROVED',
        sessionContext: ROTATED,
        sessionExpiresAt: initial.sessionExpiresAt,
        deviceRecognitionAvailable: true,
      })))

    await act(async () => {
      await result.current.loginAccount({
        email: 'alex@example.com',
        password: 'test-password',
      })
    })

    expect(result.current.status)
      .toBe('authenticated')

    expect(result.current.identity?.deviceId)
      .toBe(DEVICE_ID)

    expect(fetcher).toHaveBeenCalledTimes(4)

    const bind = request(fetcher, 2)

    expect(bind.path)
      .toBe('/api/account/devices/bind')

    expect(bind.body).toBe('{}')

    expect(
      bind.headers.get('X-DeepProof-Session-Context'),
    ).toBe(CONTEXT)

    expect(
      request(fetcher, 3).headers.get(
        'X-DeepProof-Session-Context',
      ),
    ).toBe(ROTATED)
  })

  it('does not retry a rejected recognised-device binding', async () => {
    const fetcher = setup()
    const { result } = await signedOut(fetcher)

    fetcher
      .mockResolvedValueOnce(response(session({
        deviceRecognitionAvailable: true,
      })))
      .mockResolvedValueOnce(
        failure(403, 'INVALID_DEVICE_CREDENTIAL'),
      )

    await act(async () => {
      await expect(
        result.current.loginAccount({
          email: 'alex@example.com',
          password: 'test-password',
        }),
      ).rejects.toBeDefined()
    })

    expect(result.current.isAuthenticated)
      .toBe(false)

    expect(fetcher).toHaveBeenCalledTimes(3)
  })

  it('rejects cross-account identity after binding', async () => {
    const fetcher = setup()
    const { result } = await signedOut(fetcher)

    const initial = session({
      deviceRecognitionAvailable: true,
    })

    fetcher
      .mockResolvedValueOnce(response(initial))
      .mockResolvedValueOnce(response({
        sessionContext: ROTATED,
        sessionExpiresAt: initial.sessionExpiresAt,
        expiresAt: initial.sessionExpiresAt,
        expiresIn: 3598,
        verificationAccessGranted: false,
        device: device(),
      }))
      .mockResolvedValueOnce(response(session({
        userId: 'different-user',
        deviceId: DEVICE_ID,
        deviceStatus: 'SUSPENDED',
        sessionContext: ROTATED,
      })))

    await act(async () => {
      await expect(
        result.current.loginAccount({
          email: 'alex@example.com',
          password: 'test-password',
        }),
      ).rejects.toBeDefined()
    })

    expect(result.current.identity).toBeNull()
    expect(fetcher).toHaveBeenCalledTimes(4)
  })

  it('uses the active context for protected API requests', async () => {
    const fetcher = setup()

    fetcher.mockResolvedValueOnce(
      response(session()),
    )

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('authenticated')
    })

    fetcher.mockResolvedValueOnce(
      response({ success: true }),
    )

    await act(async () => {
      await result.current.apiClient.request(
        '/api/account/identity',
        value => value,
      )
    })

    const sent = request(fetcher, 1)

    expect(
      sent.headers.get('X-DeepProof-Session-Context'),
    ).toBe(CONTEXT)

    expect(sent.headers.has('Authorization'))
      .toBe(false)

    expect(sent.credentials).toBe('same-origin')
  })

  it.each([
    [401, 'UNAUTHENTICATED'],
    [409, 'SESSION_CONTEXT_CHANGED'],
  ] as const)(
    'invalidates the session after HTTP %s %s',
    async (status, code) => {
      const fetcher = setup()

      fetcher.mockResolvedValueOnce(
        response(session()),
      )

      const { result } = renderHook(
        () => useAuth(),
        { wrapper },
      )

      await waitFor(() => {
        expect(result.current.status)
          .toBe('authenticated')
      })

      fetcher.mockResolvedValueOnce(
        failure(status, code),
      )

      await act(async () => {
        await expect(
          result.current.apiClient.request(
            '/api/account/identity',
            value => value,
          ),
        ).rejects.toBeDefined()
      })

      expect(result.current.identity).toBeNull()

      expect(result.current.status)
        .toBe('signed-out')

      // No context-free bootstrap or mutation retry.
      expect(fetcher).toHaveBeenCalledTimes(2)
    },
  )

  it('logs out using the authoritative browser context', async () => {
    const fetcher = setup()

    fetcher.mockResolvedValueOnce(
      response(session()),
    )

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('authenticated')
    })

    fetcher.mockResolvedValueOnce(
      response({ signedOut: true }),
    )

    await act(async () => {
      await result.current.signOut()
    })

    expect(result.current.status)
      .toBe('signed-out')

    expect(result.current.identity).toBeNull()

    const sent = request(fetcher, 1)

    expect(sent.method).toBe('DELETE')
    expect(sent.path).toBe('/api/auth/session')

    expect(
      sent.headers.get('X-DeepProof-Session-Context'),
    ).toBe(CONTEXT)
  })

  it('does not install a restoration response after unmount', async () => {
    const fetcher = setup()

    let resolveResponse:
      ((value: Response) => void) | undefined

    fetcher.mockImplementationOnce(
      () => new Promise<Response>(resolve => {
        resolveResponse = resolve
      }),
    )

    const hook = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(fetcher).toHaveBeenCalledTimes(1)
    })

    const call = fetcher.mock.calls[0]

    if (!call || !call[1]) {
      throw new Error('Missing restoration request.')
    }

    const signal = call[1].signal

    hook.unmount()

    expect(signal?.aborted).toBe(true)

    await act(async () => {
      resolveResponse?.(response(session()))
    })

    expect(fetcher).toHaveBeenCalledTimes(1)
  })
})


describe('Browser interrupted-session restoration', () => {
  it('resumes an unbound recognised session without registering again', async () => {
    const fetcher = setup()

    const initial = session({
      deviceRecognitionAvailable: true,
    })

    fetcher
      .mockResolvedValueOnce(response(initial))
      .mockResolvedValueOnce(response({
        sessionContext: ROTATED,
        sessionExpiresAt: initial.sessionExpiresAt,
        expiresAt: initial.sessionExpiresAt,
        expiresIn: 3598,
        verificationAccessGranted: false,
        device: device(),
      }))
      .mockResolvedValueOnce(response(session({
        deviceId: DEVICE_ID,
        deviceStatus: 'SUSPENDED',
        circleTrustStatus: 'NOT_APPROVED',
        sessionContext: ROTATED,
        sessionExpiresAt: initial.sessionExpiresAt,
        deviceRecognitionAvailable: true,
      })))

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('authenticated')
    })

    expect(result.current.identity?.deviceId)
      .toBe(DEVICE_ID)

    expect(fetcher).toHaveBeenCalledTimes(3)

    expect(request(fetcher, 1).path)
      .toBe('/api/account/devices/bind')

    expect(
      request(fetcher, 1).headers.get(
        'X-DeepProof-Session-Context',
      ),
    ).toBe(CONTEXT)

    expect(
      request(fetcher, 2).headers.get(
        'X-DeepProof-Session-Context',
      ),
    ).toBe(ROTATED)
  })

  it('does not bind an already bound restored session again', async () => {
    const fetcher = setup()

    fetcher.mockResolvedValueOnce(
      response(session({
        deviceId: DEVICE_ID,
        deviceStatus: 'SUSPENDED',
        circleTrustStatus: 'NOT_APPROVED',
        deviceRecognitionAvailable: true,
      })),
    )

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('authenticated')
    })

    expect(result.current.identity?.deviceId)
      .toBe(DEVICE_ID)

    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('fails closed when restored device recognition is rejected', async () => {
    const fetcher = setup()

    fetcher
      .mockResolvedValueOnce(response(session({
        deviceRecognitionAvailable: true,
      })))
      .mockResolvedValueOnce(
        failure(403, 'INVALID_DEVICE_CREDENTIAL'),
      )

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('signed-out')
    })

    expect(result.current.identity).toBeNull()

    expect(result.current.isAuthenticated)
      .toBe(false)

    expect(fetcher).toHaveBeenCalledTimes(2)
  })
})


describe('Browser session security regression', () => {
  it('clears protected identity when server logout fails', async () => {
    const fetcher = setup()

    fetcher
      .mockResolvedValueOnce(response(session()))
      .mockRejectedValueOnce(
        new TypeError('Network unavailable'),
      )

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('authenticated')
    })

    const previousSignal = result.current.sessionSignal

    await act(async () => {
      await expect(result.current.signOut())
        .rejects.toBeDefined()
    })

    expect(result.current.status).toBe('signed-out')
    expect(result.current.identity).toBeNull()
    expect(result.current.isAuthenticated).toBe(false)
    expect(previousSignal.aborted).toBe(true)

    expect(request(fetcher, 1).method).toBe('DELETE')

    expect(
      request(fetcher, 1).headers.get(
        'X-DeepProof-Session-Context',
      ),
    ).toBe(CONTEXT)
  })

  it('automatically invalidates an expired browser session', async () => {
    const fetcher = setup()

    fetcher.mockResolvedValueOnce(response(session({
      expiresIn: 1,
      sessionExpiresAt: new Date(
        Date.now() + 1000,
      ).toISOString().replace('Z', '000Z'),
    })))

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('authenticated')
    })

    const previousSignal = result.current.sessionSignal

    await waitFor(() => {
      expect(result.current.status)
        .toBe('signed-out')
    }, { timeout: 3000 })

    expect(result.current.identity).toBeNull()
    expect(result.current.isAuthenticated).toBe(false)
    expect(previousSignal.aborted).toBe(true)
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('rejects a refresh response received after the original expiry', async () => {
    const fetcher = setup()

    fetcher.mockResolvedValueOnce(response(session()))

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('authenticated')
    })

    const originalNow = Date.now()

    fetcher.mockImplementationOnce(async () => {
      vi.spyOn(Date, 'now')
        .mockReturnValue(originalNow + 3600001)

      return response(session())
    })

    try {
      await act(async () => {
        await expect(result.current.refreshIdentity())
          .rejects.toBeDefined()
      })

      expect(result.current.status).toBe('signed-out')
      expect(result.current.identity).toBeNull()
      expect(result.current.isAuthenticated).toBe(false)
    } finally {
      vi.restoreAllMocks()
    }
  })
})

import { beforeEach as logoutBeforeEach, afterEach as logoutAfterEach } from 'vitest'

logoutBeforeEach(() => {
  window.sessionStorage.clear()
})

logoutAfterEach(() => {
  window.sessionStorage.clear()
})

describe('Interrupted browser logout recovery', () => {
  const marker = 'deepproof.browser.logout-pending.v1'

  it('blocks automatic restoration after an interrupted logout', async () => {
    const fetcher = setup()

    fetcher
      .mockResolvedValueOnce(response(session()))
      .mockRejectedValueOnce(
        new TypeError('Network unavailable'),
      )

    const first = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(first.result.current.status)
        .toBe('authenticated')
    })

    await act(async () => {
      await expect(first.result.current.signOut())
        .rejects.toBeDefined()
    })

    expect(window.sessionStorage.getItem(marker))
      .toBe('1')

    expect(first.result.current.identity).toBeNull()

    first.unmount()

    const second = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(second.result.current.status)
        .toBe('signed-out')
    })

    expect(second.result.current.identity).toBeNull()
    expect(fetcher).toHaveBeenCalledTimes(2)
  })

  it('does not restore a session while logout is pending', async () => {
    window.sessionStorage.setItem(marker, '1')

    const fetcher = setup()

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('signed-out')
    })

    expect(result.current.identity).toBeNull()
    expect(result.current.isAuthenticated).toBe(false)
    expect(fetcher).not.toHaveBeenCalled()
  })

  it('clears the logout marker after successful server logout', async () => {
    const fetcher = setup()

    fetcher
      .mockResolvedValueOnce(response(session()))
      .mockResolvedValueOnce(response({
        signedOut: true,
      }))

    const { result } = renderHook(
      () => useAuth(),
      { wrapper },
    )

    await waitFor(() => {
      expect(result.current.status)
        .toBe('authenticated')
    })

    await act(async () => {
      await result.current.signOut()
    })

    expect(result.current.status).toBe('signed-out')
    expect(window.sessionStorage.getItem(marker))
      .toBeNull()
  })
})
