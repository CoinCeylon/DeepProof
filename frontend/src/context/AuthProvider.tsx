import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react'

import type { ReactNode } from 'react'

import { AuthContext } from './AuthContext'

import type { AuthContextValue } from './AuthContext'

import {
  ApiError,
  createApiClient,
} from '../services/apiClient'

import {
  getDemoIdentity,
  revokeDemoSession,
  selectDemoSession,
} from '../services/authService'

import type {
  AuthIdentity,
  AuthStatus,
  SessionSelection,
} from '../types/auth'

// 1. Provider properties and internal session model.

interface AuthProviderProps {
  children: ReactNode
}

interface InternalSession {
  identity: AuthIdentity
  accessToken: string
  expiresAt: number
}

// 2. Authentication provider.

export function AuthProvider({
  children,
}: AuthProviderProps) {
  const sessionRef = useRef<InternalSession | null>(null)

  const operationRef = useRef<AbortController | null>(null)

  const [initialController] = useState(
    () => new AbortController(),
  )

  const sessionControllerRef = useRef(initialController)

  const [identity, setIdentity] =
    useState<AuthIdentity | null>(null)

  const [status, setStatus] =
    useState<AuthStatus>('signed-out')

  const [sessionVersion, setSessionVersion] =
    useState(0)

  const [sessionSignal, setSessionSignal] =
    useState(initialController.signal)

  // 3. Session scope management.

  const rotateSessionScope = useCallback(() => {
    sessionControllerRef.current.abort()

    const controller = new AbortController()

    sessionControllerRef.current = controller

    setSessionSignal(controller.signal)
    setSessionVersion(previous => previous + 1)
  }, [])

  const clearSession = useCallback(() => {
    sessionRef.current = null

    rotateSessionScope()

    setIdentity(null)
    setStatus('signed-out')
  }, [rotateSessionScope])

  // 4. Concurrent session operation protection.

  const beginOperation = useCallback(() => {
    if (operationRef.current !== null) {
      throw new ApiError({
        status: 409,
        code: 'SESSION_OPERATION_IN_PROGRESS',
        message: 'A session operation is already in progress.',
      })
    }

    const controller = new AbortController()

    operationRef.current = controller

    return controller
  }, [])

  const finishOperation = useCallback(
    (controller: AbortController) => {
      if (operationRef.current === controller) {
        operationRef.current = null
      }
    },
    [],
  )

  // 5. Session-scoped API client with stale response protection.

  const apiClient = useMemo(
    (): ReturnType<typeof createApiClient> => ({
      async request(path, decode, options = {}) {
        const current = sessionRef.current
        const scope = sessionControllerRef.current.signal

        const signal = options.signal
          ? AbortSignal.any([scope, options.signal])
          : scope

        signal.throwIfAborted()

        const client = createApiClient(() => {
          if (
            !current ||
            sessionRef.current !== current ||
            Date.now() >= current.expiresAt
          ) {
            return null
          }

          return current.accessToken
        })

        try {
          const result = await client.request(path, decode, {
            ...options,
            signal,
          })

          signal.throwIfAborted()

          if (sessionRef.current !== current) {
            throw new DOMException(
              'Session changed.',
              'AbortError',
            )
          }

          if (
            options.authenticated !== false &&
            current &&
            Date.now() >= current.expiresAt
          ) {
            clearSession()

            throw new ApiError({
              status: 401,
              code: 'SESSION_EXPIRED',
              message: 'The session has expired.',
            })
          }

          return result
        } catch (error) {
          if (
            options.authenticated !== false &&
            current &&
            sessionRef.current === current &&
            !signal.aborted &&
            error instanceof ApiError &&
            error.info.status === 401
          ) {
            clearSession()
          }

          throw error
        }
      },
    }),
    [clearSession],
  )

  // 6. Identity selection and session establishment.

  const selectIdentity = useCallback(
    async (selection: SessionSelection): Promise<void> => {
      if (
        !selection.userId.trim() ||
        !selection.deviceId.trim()
      ) {
        throw new ApiError({
          status: 422,
          code: 'INVALID_IDENTITY_SELECTION',
          message: 'Select a valid user and device.',
        })
      }

      const controller = beginOperation()

      const previousToken =
        sessionRef.current?.accessToken ?? null

      const startedAt = Date.now()

      sessionRef.current = null

      rotateSessionScope()

      setIdentity(null)
      setStatus('switching')

      try {
        const response = await selectDemoSession(
          selection,
          previousToken,
          controller.signal,
        )

        controller.signal.throwIfAborted()

        const nextIdentity: AuthIdentity = {
          userId: response.userId,
          deviceId: response.deviceId,
          simulated: true,
        }

        // Validate the expiration duration and calculated timestamp.

        const durationMs = response.expiresIn * 1000

        const expiresAt = startedAt + durationMs

        if (
          !Number.isSafeInteger(durationMs) ||
          !Number.isSafeInteger(expiresAt)
    ) {
      throw new ApiError({
        status: 200,
        code: 'INVALID_RESPONSE',
        message: 'The service returned an invalid session expiry.',
      })
    }

        if (Date.now() >= expiresAt) {
          throw new ApiError({
            status: 401,
            code: 'SESSION_EXPIRED',
            message: 'The session has expired.',
          })
        }

        sessionRef.current = {
          identity: nextIdentity,
          accessToken: response.accessToken,
          expiresAt,
        }

        rotateSessionScope()

        setIdentity(nextIdentity)
        setStatus('authenticated')
      } catch (error) {
        if (!controller.signal.aborted) {
          clearSession()
        }

        throw error
      } finally {
        finishOperation(controller)
      }
    },
    [
      beginOperation,
      finishOperation,
      rotateSessionScope,
      clearSession,
    ],
  )

  // 7. Identity refresh and session validation.

  const refreshIdentity = useCallback(
    async (): Promise<AuthIdentity> => {
      const current = sessionRef.current

      if (
        !current ||
        Date.now() >= current.expiresAt
      ) {
        if (current) {
          clearSession()
        }

        throw new ApiError({
          status: 401,
          code: 'AUTHENTICATION_REQUIRED',
          message: 'Please select an authenticated session.',
        })
      }

      const signal = sessionControllerRef.current.signal

      try {
        const result = await getDemoIdentity(
          current.accessToken,
          signal,
        )

        signal.throwIfAborted()

        if (sessionRef.current !== current) {
          throw new DOMException(
            'Session changed.',
            'AbortError',
          )
        }

        // Reject responses received after session expiry.

        if (Date.now() >= current.expiresAt) {
          clearSession()

          throw new ApiError({
            status: 401,
            code: 'SESSION_EXPIRED',
            message: 'The session has expired.',
          })
        }

        if (
          result.userId !== current.identity.userId ||
          result.deviceId !== current.identity.deviceId
        ) {
          clearSession()

          throw new ApiError({
            status: 401,
            code: 'SESSION_IDENTITY_MISMATCH',
            message: 'The session identity could not be verified.',
          })
        }

        return result
      } catch (error) {
        if (
          sessionRef.current === current &&
          error instanceof ApiError &&
          (
            error.info.status === 401 ||
            error.info.status === 403
          )
        ) {
          clearSession()
        }

        throw error
      }
    },
    [clearSession],
  )

  // 8. Session revocation and sign-out.

  const signOut = useCallback(
    async (): Promise<void> => {
      const controller = beginOperation()

      const token =
        sessionRef.current?.accessToken ?? null

      sessionRef.current = null

      rotateSessionScope()

      setIdentity(null)
      setStatus('signing-out')

      try {
        if (token) {
          await revokeDemoSession(
            token,
            controller.signal,
          )
        }
      } finally {
        if (!controller.signal.aborted) {
          setStatus('signed-out')
        }

        finishOperation(controller)
      }
    },
    [
      beginOperation,
      finishOperation,
      rotateSessionScope,
    ],
  )

  // 9. Safe automatic session expiry.

  useEffect(() => {
    if (status !== 'authenticated') {
      return
    }

    const current = sessionRef.current

    if (!current) {
      return
    }

    const MAX_TIMEOUT_MS = 2_147_483_647

    let timer: number | undefined

    const scheduleExpiry = () => {
      // Never expire a replacement session.

      if (sessionRef.current !== current) {
        return
      }

      const remaining = current.expiresAt - Date.now()

      if (remaining <= 0) {
        clearSession()
        return
      }

      timer = window.setTimeout(
        scheduleExpiry,
        Math.min(remaining, MAX_TIMEOUT_MS),
      )
    }

    // Schedule the initial check asynchronously.

    timer = window.setTimeout(
      scheduleExpiry,
      Math.max(
        0,
        Math.min(
          current.expiresAt - Date.now(),
          MAX_TIMEOUT_MS,
        ),
      ),
    )

    return () => {
      if (timer !== undefined) {
        window.clearTimeout(timer)
      }
    }
  }, [status, sessionVersion, clearSession])

  // 10. StrictMode compatibility and provider cleanup.

  useEffect(() => {
    // Restore an active session scope after StrictMode
    // performs its additional effect cleanup cycle.

    if (sessionControllerRef.current.signal.aborted) {
      rotateSessionScope()
    }

    return () => {
      operationRef.current?.abort()
      operationRef.current = null

      sessionControllerRef.current.abort()

      sessionRef.current = null
    }
  }, [rotateSessionScope])

  // 11. Authentication context value.

  const value = useMemo<AuthContextValue>(
    () => ({
      identity,
      status,
      isAuthenticated:
        status === 'authenticated' && identity !== null,
      sessionVersion,
      sessionSignal,
      apiClient,
      selectIdentity,
      refreshIdentity,
      signOut,
    }),
    [
      identity,
      status,
      sessionVersion,
      sessionSignal,
      apiClient,
      selectIdentity,
      refreshIdentity,
      signOut,
    ],
  )

  // 12. Authentication context provider.

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  )
}