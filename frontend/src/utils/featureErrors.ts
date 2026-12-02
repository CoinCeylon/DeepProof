import { ApiError } from '../services/apiClient'
import type { ApiErrorInfo } from '../types/api'

export function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'name' in error &&
    error.name === 'AbortError'
  )
}

export function toFeatureError(
  error: unknown,
): ApiErrorInfo {
  if (error instanceof ApiError) {
    const { status, code } = error.info

    if (status === 401) {
      return {
        status,
        code,
        message: 'Your session is unavailable. Please sign in again.',
      }
    }

    if (status === 0) {
      return {
        status,
        code,
        message: 'Unable to reach the service. Check your connection.',
      }
    }

    if (status >= 500) {
      return {
        status,
        code,
        message: 'The service is temporarily unavailable.',
      }
    }

    return error.info
  }

  return {
    status: 0,
    code: 'UNEXPECTED_ERROR',
    message: 'Something went wrong. Please try again.',
  }
}

export function isMutationOutcomeUncertain(
  error: ApiErrorInfo,
): boolean {
  return error.status === 0 ||
    error.status >= 500 ||
    error.code === 'INVALID_RESPONSE' ||
    error.code === 'UNEXPECTED_STATUS'
}
