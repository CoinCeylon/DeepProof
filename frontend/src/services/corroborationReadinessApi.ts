import type { ApiClient } from './apiClient'

export type CorroborationResponse =
  | 'SUPPORTS_REQUEST'
  | 'RAISES_CONCERN'

export type CorroborationEligibility = Readonly<{
  eligible: true
}>

export type CorroborationReadiness = Readonly<{
  ready: true
}>

function validateRequestId(value: string): string {
  if (
    typeof value !== 'string' ||
    !/^req_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)
  ) {
    throw new Error('Invalid corroboration request reference.')
  }

  return value
}

function validateResponse(
  value: CorroborationResponse,
): CorroborationResponse {
  if (
    value !== 'SUPPORTS_REQUEST' &&
    value !== 'RAISES_CONCERN'
  ) {
    throw new Error('Invalid corroboration response.')
  }

  return value
}

function validatePositiveFlag(
  value: unknown,
  field: 'eligible' | 'ready',
): void {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    throw new Error('Invalid corroboration service response.')
  }

  const record = value as Record<string, unknown>

  if (
    Object.keys(record).length !== 1 ||
    !Object.prototype.hasOwnProperty.call(record, field) ||
    record[field] !== true
  ) {
    throw new Error('Invalid corroboration service response.')
  }
}

export function decodeCorroborationEligibility(
  value: unknown,
): CorroborationEligibility {
  validatePositiveFlag(value, 'eligible')

  return Object.freeze({ eligible: true as const })
}

export function decodeCorroborationReadiness(
  value: unknown,
): CorroborationReadiness {
  validatePositiveFlag(value, 'ready')

  return Object.freeze({ ready: true as const })
}

export async function checkCorroborationEligibility(
  apiClient: ApiClient,
  requestId: string,
  response: CorroborationResponse,
  signal?: AbortSignal,
): Promise<CorroborationEligibility> {
  const id = validateRequestId(requestId)
  const decision = validateResponse(response)

  return apiClient.request<CorroborationEligibility>(
    `/api/midnight/requests/${encodeURIComponent(id)}/eligibility`,
    decodeCorroborationEligibility,
    {
      method: 'POST',
      body: { response: decision },
      authenticated: true,
      expectedStatus: 200,
      ...(signal !== undefined ? { signal } : {}),
    },
  )
}

export async function checkCorroborationReadiness(
  apiClient: ApiClient,
  requestId: string,
  response: CorroborationResponse,
  signal?: AbortSignal,
): Promise<CorroborationReadiness> {
  const id = validateRequestId(requestId)
  const decision = validateResponse(response)

  return apiClient.request<CorroborationReadiness>(
    `/api/midnight/requests/${encodeURIComponent(id)}/readiness`,
    decodeCorroborationReadiness,
    {
      method: 'POST',
      body: { response: decision },
      authenticated: true,
      expectedStatus: 200,
      ...(signal !== undefined ? { signal } : {}),
    },
  )
}
