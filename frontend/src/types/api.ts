/**
 * DeepProof - Shared API contracts.
 *
 * Used by the shared API client and authentication
 * integration.
 */

// Application-defined backend errors

export interface ApplicationErrorDetail {
  code: string
  message: string
  fieldErrors?: Record<string, string | string[]>
}

export interface ApplicationErrorResponse {
  detail: ApplicationErrorDetail
}

// FastAPI validation errors

export interface ValidationErrorItem {
  loc: Array<string | number>
  msg: string
  type: string
}

export interface ValidationErrorResponse {
  detail: ValidationErrorItem[]
}

// Generic HTTP errors

export interface GenericErrorResponse {
  detail: string
}

export type ApiErrorResponse =
  | ApplicationErrorResponse
  | ValidationErrorResponse
  | GenericErrorResponse

// Normalised frontend error

export interface ApiErrorInfo {
  status: number
  code: string
  message: string
  fieldErrors?: Record<string, string[]>
}

// Shared API request options

export interface ApiRequestOptions {
  signal?: AbortSignal
}

// Authentication token provider

export type AccessTokenProvider = () =>
  | string
  | null
  | Promise<string | null>