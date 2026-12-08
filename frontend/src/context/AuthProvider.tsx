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

import type {
  AccountRegisteredDevice,
} from '../types/accountFoundation'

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
  AccountAuthIdentity,
  AuthStatus,
  SessionSelection,
} from '../types/auth'

import {
  createAccountLifecycleService,
} from '../services/accountLifecycleApi'

import type {
  AccountLoginInput,
  DeviceRegistrationInput,
  DeviceRegistrationResponse,
  DeviceBindingResponse,
} from '../services/accountLifecycleApi'

// 1. Provider properties and internal session model.

interface AuthProviderProps {
  children: ReactNode
}

interface InternalSession {
  identity: AuthIdentity
  accessToken: string
  expiresAt: number
}

interface DeviceRecognitionRecord {
  userId: string
  deviceId: string
  credential: string
}

// 2. Authentication provider.

export function AuthProvider({
  children,
}: AuthProviderProps) {
  const sessionRef = useRef<InternalSession | null>(null)

  const recognitionRef =
    useRef<DeviceRecognitionRecord | null>(null)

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

  const installSession = useCallback(
    (
      nextIdentity: AuthIdentity,
      accessToken: string,
      expiresAt: number,
    ): void => {
      if (
        !accessToken ||
        accessToken.length > 256 ||
        /[\s\x00-\x1f\x7f]/.test(accessToken) ||
        !Number.isSafeInteger(expiresAt)
      ) {
        throw new ApiError({
          status: 200,
          code: 'INVALID_RESPONSE',
          message: 'The service returned an invalid session.',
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
        accessToken,
        expiresAt,
      }

      rotateSessionScope()

      setIdentity(nextIdentity)
      setStatus('authenticated')
    },
    [rotateSessionScope],
  )

  const accountServiceForToken = useCallback(
    (accessToken: string | null) =>
      createAccountLifecycleService(
        createApiClient(() => accessToken),
      ),
    [],
  )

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
            if (current.identity.simulated === true) {
              clearSession()
            } else {
              try {
                const latest = await accountServiceForToken(current.accessToken)
                  .getSession(current.identity.userId, scope)
                if (sessionRef.current === current && !scope.aborted) {
                  if (latest.deviceId !== current.identity.deviceId) {
                    recognitionRef.current = null
                    clearSession()
                  } else if (JSON.stringify(latest) !== JSON.stringify(current.identity)) {
                    installSession(latest, current.accessToken, current.expiresAt)
                  }
                }
              } catch (validationError) {
                if (sessionRef.current === current && !scope.aborted &&
                    validationError instanceof ApiError && validationError.info.status === 401) {
                  recognitionRef.current = null
                  clearSession()
                }
              }
            }
          }

          throw error
        }
      },
    }),
    [clearSession, accountServiceForToken, installSession],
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

      if (sessionRef.current?.identity.simulated === false) {
        finishOperation(controller)
        throw new ApiError({ status: 409, code: 'SIGN_OUT_REQUIRED', message: 'Sign out before changing authentication mode.' })
      }
      recognitionRef.current = null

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

  const loginAccount = useCallback(
    async (
      input: AccountLoginInput,
      externalSignal?: AbortSignal,
    ): Promise<void> => {
      externalSignal?.throwIfAborted()
      if (sessionRef.current) {
        throw new ApiError({ status: 409, code: 'SIGN_OUT_REQUIRED', message: 'Sign out before logging in again.' })
      }

      const controller = beginOperation()

      const signal = externalSignal
        ? AbortSignal.any([
            controller.signal,
            externalSignal,
          ])
        : controller.signal

      const startedAt = Date.now()

      sessionRef.current = null
      rotateSessionScope()

      setIdentity(null)
      setStatus('switching')

      try {
        const response =
          await accountServiceForToken(null).login(
            input,
            signal,
          )

        signal.throwIfAborted()

        const nextIdentity: AccountAuthIdentity =
          await accountServiceForToken(
            response.accessToken,
          ).getSession(response.userId, signal)

        signal.throwIfAborted()

        if (nextIdentity.simulated !== false) {
          throw new ApiError({
            status: 200,
            code: 'INVALID_RESPONSE',
            message: 'Invalid account identity.',
          })
        }

        if (
          recognitionRef.current &&
          recognitionRef.current.userId !==
            nextIdentity.userId
        ) {
          recognitionRef.current = null
        }

        installSession(
          nextIdentity,
          response.accessToken,
          startedAt + response.expiresIn * 1000,
        )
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
      accountServiceForToken,
      installSession,
      clearSession,
    ],
  )

  const rotateAccountDeviceSession = useCallback(
    async (
      action: (
        current: InternalSession,
        signal: AbortSignal,
      ) => Promise<
        DeviceRegistrationResponse | DeviceBindingResponse
      >,
      externalSignal?: AbortSignal,
    ): Promise<AccountRegisteredDevice> => {
      externalSignal?.throwIfAborted()

      const current = sessionRef.current

      if (
        !current ||
        current.identity.simulated !== false ||
        Date.now() >= current.expiresAt
      ) {
        throw new ApiError({
          status: 401,
          code: 'ACCOUNT_SESSION_REQUIRED',
          message: 'An active account session is required.',
        })
      }

      const controller = beginOperation()

      /*
       * Device session rotation is provider-owned once started.
       * Component unmounting must not interrupt installation
       * of an already-issued replacement session.
       */
      const signal = controller.signal

      rotateSessionScope()
      sessionRef.current = null
      setIdentity(null)
      setStatus('switching')

      let receivedResponse:
        | DeviceRegistrationResponse
        | DeviceBindingResponse
        | null = null

      try {
        const response = await action(current, signal)

        receivedResponse = response

        const device: AccountRegisteredDevice =
          'device' in response
            ? response.device
            : {
                deviceId: response.deviceId,
                ownerId: response.ownerId,
                deviceName: response.deviceName,
                deviceType: response.deviceType,
                status: response.status,
                registeredAt: response.registeredAt,
                lastUsed: response.lastUsed,
                compromisedAt: response.compromisedAt,
              }

        if (
          'deviceRecognitionCredential' in response &&
          !controller.signal.aborted
        ) {
          recognitionRef.current = {
            userId: current.identity.userId,
            deviceId: device.deviceId,
            credential:
              response.deviceRecognitionCredential,
          }
        }

        signal.throwIfAborted()

        const nextIdentity =
          await accountServiceForToken(
            response.accessToken,
          ).getSession(
            current.identity.userId,
            signal,
          )

        signal.throwIfAborted()

        if (nextIdentity.deviceId !== device.deviceId) {
          throw new ApiError({
            status: 200,
            code: 'INVALID_RESPONSE',
            message: 'Device session identity mismatch.',
          })
        }

        installSession(
          nextIdentity,
          response.accessToken,
          Math.min(
            current.expiresAt,
            Date.parse(response.expiresAt),
          ),
        )

        return device
      } catch (error) {
        if (!controller.signal.aborted) {
          let recovered = false

          try {
            const candidateToken =
              receivedResponse?.accessToken ??
              current.accessToken

            const candidateExpiry =
              receivedResponse === null
                ? current.expiresAt
                : Math.min(
                    current.expiresAt,
                    Date.parse(receivedResponse.expiresAt),
                  )

            const expectedDeviceId =
              receivedResponse === null
                ? current.identity.deviceId
                : 'device' in receivedResponse
                  ? receivedResponse.device.deviceId
                  : receivedResponse.deviceId

            const latest =
              await accountServiceForToken(
                candidateToken,
              ).getSession(
                current.identity.userId,
                controller.signal,
              )

            controller.signal.throwIfAborted()

            if (
              latest.simulated === false &&
              latest.userId === current.identity.userId &&
              latest.deviceId === expectedDeviceId
            ) {
              installSession(
                latest,
                candidateToken,
                candidateExpiry,
              )

              recovered = true
            }
          } catch {
            // No authoritative replacement session
            // could be established.
          }

          if (
            !recovered &&
            !controller.signal.aborted
          ) {
            clearSession()
          }
        }

        // Never automatically repeat a device mutation.
        // The caller must reconcile onboarding status.
        throw error
      } finally {
        finishOperation(controller)
      }
    },
    [
      beginOperation,
      finishOperation,
      rotateSessionScope,
      accountServiceForToken,
      installSession,
      clearSession,
    ],
  )

  const registerAccountDevice = useCallback(
    (
      input: DeviceRegistrationInput,
      signal?: AbortSignal,
    ): Promise<AccountRegisteredDevice> =>
      rotateAccountDeviceSession(
        (current, operationSignal) =>
          accountServiceForToken(
            current.accessToken,
          ).registerDevice(
            current.identity.userId,
            input,
            operationSignal,
          ),
        signal,
      ),
    [
      rotateAccountDeviceSession,
      accountServiceForToken,
    ],
  )

  const bindAccountDevice = useCallback(
    async (
      deviceId: string,
      signal?: AbortSignal,
    ): Promise<AccountRegisteredDevice> => {
      const current = sessionRef.current
      const recognition = recognitionRef.current

      if (
        !current ||
        current.identity.simulated !== false ||
        !recognition ||
        recognition.userId !== current.identity.userId ||
        recognition.deviceId !== deviceId
      ) {
        throw new ApiError({
          status: 409,
          code: 'DEVICE_RECOGNITION_UNAVAILABLE',
          message:
            'A valid device recognition credential is unavailable.',
        })
      }

      return rotateAccountDeviceSession(
        (session, operationSignal) =>
          accountServiceForToken(
            session.accessToken,
          ).bindDevice(
            session.identity.userId,
            deviceId,
            recognition.credential,
            operationSignal,
          ),
        signal,
      )
    },
    [
      rotateAccountDeviceSession,
      accountServiceForToken,
    ],
  )

  const invalidateSession = useCallback(() => {
    operationRef.current?.abort()
    operationRef.current = null
    recognitionRef.current = null
    clearSession()
  }, [clearSession])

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
        const result: AuthIdentity =
          current.identity.simulated === true
            ? await getDemoIdentity(
                current.accessToken,
                signal,
              )
            : await accountServiceForToken(
                current.accessToken,
              ).getSession(
                current.identity.userId,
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

        if (result.simulated === false) {
          if (JSON.stringify(result) !== JSON.stringify(current.identity)) {
            installSession(result, current.accessToken, current.expiresAt)
          }
        }

        return result
      } catch (error) {
        if (
          sessionRef.current === current &&
          error instanceof ApiError &&
          (
            error.info.status === 401 ||
            (current.identity.simulated === true && error.info.status === 403)
          )
        ) {
          clearSession()
        }

        throw error
      }
    },
    [clearSession, accountServiceForToken, installSession],
  )

  // 8. Session revocation and sign-out.

  const signOut = useCallback(
    async (): Promise<void> => {
      const controller = beginOperation()

      const current = sessionRef.current
      const token = current?.accessToken ?? null

      sessionRef.current = null

      rotateSessionScope()

      setIdentity(null)
      setStatus('signing-out')

      try {
        if (token && current?.identity.simulated === false) {
          await accountServiceForToken(token).logout(controller.signal)
        } else if (token) {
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
      accountServiceForToken,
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
      recognitionRef.current = null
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
      loginAccount,
      registerAccountDevice,
      bindAccountDevice,
      invalidateSession,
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
      loginAccount,
      registerAccountDevice,
      bindAccountDevice,
      invalidateSession,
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
