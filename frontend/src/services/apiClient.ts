import type {
  AccessTokenProvider,
  ApiErrorInfo,
  ApiRequestOptions,
} from '../types/api'

export class ApiError extends Error {
  readonly info: ApiErrorInfo

  constructor(info: ApiErrorInfo) {
    super(info.message)
    this.name = 'ApiError'
    this.info = info
  }
}

type Decoder<T> = (value: unknown) => T

interface RequestOptions extends ApiRequestOptions {
  method?: 'GET' | 'POST' | 'DELETE' | 'PUT' | 'PATCH'
  body?: unknown
  authenticated?: boolean
  expectedStatus?: number
}

function record(value: unknown): Record<string, unknown> | null {
  return typeof value === 'object' &&
    value !== null &&
    !Array.isArray(value)
    ? value as Record<string, unknown>
    : null
}

function normaliseError(status: number, value: unknown): ApiError {
  const detail = record(value)?.detail
  const application = record(detail)

  const info: ApiErrorInfo = {
    status,
    code: `HTTP_${status}`,
    message: status >= 500
      ? 'The service is unavailable.'
      : 'The request could not be completed.',
  }

  if (application && typeof application.code === 'string') {
    info.code = application.code

    if (status < 500 && typeof application.message === 'string') {
      info.message = application.message
    }

    const fields = record(application.fieldErrors)

    if (fields && status < 500) {
      info.fieldErrors = Object.fromEntries(
        Object.entries(fields).flatMap(([key, val]) => {
          if (typeof val === 'string') {
            return [[key, [val]]]
          }

          if (
            Array.isArray(val) &&
            val.every(v => typeof v === 'string')
          ) {
            return [[key, val]]
          }

          return []
        }),
      )
    }
  } else if (Array.isArray(detail) && status === 422) {
    info.code = 'VALIDATION_ERROR'
    info.message = 'Please check the submitted fields.'

    const fields = new Map<string, string[]>()

    for (const item of detail) {
      const entry = record(item)

      if (!entry || !Array.isArray(entry.loc)) {
        continue
      }

      const key = entry.loc
        .filter(v => typeof v === 'string' || typeof v === 'number')
        .slice(1)
        .join('.') || '_form'

      fields.set(key, [
        ...(fields.get(key) ?? []),
        'Invalid value.',
      ])
    }

    info.fieldErrors = Object.fromEntries(fields)
  }

  return new ApiError(info)
}

export function createApiClient(
  getAccessToken: AccessTokenProvider,
  fetcher: typeof fetch = fetch,
) {
  return {
    async request<T>(
      path: string,
      decode: Decoder<T>,
      options: RequestOptions = {},
    ): Promise<T> {
      if (
        !path.startsWith('/api/') ||
        path.includes('\\') ||
        path.includes('#') ||
        Array.from(path).some(
            character => character.charCodeAt(0) <= 32,
        )
    ) {
        throw new Error('Invalid API path.')
    }

      const url = new URL(path, 'https://deepproof.invalid')

      if (
        url.origin !== 'https://deepproof.invalid' ||
        !url.pathname.startsWith('/api/')
      ) {
        throw new Error('Invalid API path.')
      }

      const headers = new Headers({
        Accept: 'application/json',
      })

      options.signal?.throwIfAborted()

      if (options.authenticated !== false) {
        const token = await getAccessToken()

        options.signal?.throwIfAborted()

        if (!token || /\s/.test(token)) {
          throw new ApiError({
            status: 401,
            code: 'AUTHENTICATION_REQUIRED',
            message: 'Please select an authenticated session.',
          })
        }

        headers.set('Authorization', `Bearer ${token}`)
      }

      const init: RequestInit = {
        method: options.method ?? 'GET',
        headers,
        redirect: 'error',
        cache: 'no-store',
        credentials: 'omit',
      }

      if (options.signal) {
        init.signal = options.signal
      }

      if (options.body !== undefined) {
        headers.set('Content-Type', 'application/json')
        init.body = JSON.stringify(options.body)
      }

      let response: Response
      let raw: string

      try {
        response = await fetcher(path, init)
        raw = await response.text()

        options.signal?.throwIfAborted()
      } catch (error) {
        if (
          options.signal?.aborted ||
          (error instanceof Error && error.name === 'AbortError')
        ) {
          throw error
        }

        throw new ApiError({
          status: 0,
          code: 'NETWORK_ERROR',
          message: 'Unable to reach the service.',
        })
      }

      let value: unknown = undefined

      if (raw) {
        try {
          value = JSON.parse(raw)
        } catch {
          // Invalid JSON is handled during response validation.
        }
      }

      if (!response.ok) {
        throw normaliseError(response.status, value)
      }

      if (
        options.expectedStatus !== undefined &&
        response.status !== options.expectedStatus
      ) {
        throw new ApiError({
          status: response.status,
          code: 'UNEXPECTED_STATUS',
          message: 'Unexpected service response.',
        })
      }

      try {
        if (raw && value === undefined) {
          throw new Error('Invalid JSON')
        }

        return decode(value)
      } catch {
        throw new ApiError({
          status: response.status,
          code: 'INVALID_RESPONSE',
          message: 'The service returned an invalid response.',
        })
      }
    },
  }
}

export type ApiClient = ReturnType<typeof createApiClient>
