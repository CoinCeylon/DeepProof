import type { ApiClient } from './apiClient'
import type {
  CorroborationResponse,
} from './corroborationReadinessApi'

export interface CorroborationProofExpectation {
  readonly requestId: string
  readonly circleId: string
  readonly policyVersion: number
  readonly response: CorroborationResponse
}

export interface CorroborationProof {
  readonly proof: string
  readonly circle_id: string
  readonly action: 'CORROBORATE'
  readonly request_id: string
  readonly request_hash: string
  readonly challenge_id: string
  readonly challenge_commitment: string
  readonly policy_version: number
  readonly response: CorroborationResponse
}

const MAX_PROOF_BYTES = 65536
const MAX_ENCODED_LENGTH = 87384

const fields = [
  'proof',
  'circle_id',
  'action',
  'request_id',
  'request_hash',
  'challenge_id',
  'challenge_commitment',
  'policy_version',
  'response',
] as const

function invalid(): never {
  throw new Error('Invalid corroboration proof response.')
}

function identifier(value: unknown): string {
  if (
    typeof value !== 'string' ||
    value.length === 0 ||
    value.trim() !== value
  ) {
    return invalid()
  }

  return value
}

function requestIdentifier(value: unknown): string {
  const id = identifier(value)

  if (
    !/^req_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(id)
  ) {
    return invalid()
  }

  return id
}

function digest(value: unknown): string {
  if (
    typeof value !== 'string' ||
    !/^[0-9a-f]{64}$/.test(value)
  ) {
    return invalid()
  }

  return value
}

function version(value: unknown): number {
  if (
    typeof value !== 'number' ||
    !Number.isSafeInteger(value) ||
    value < 1
  ) {
    return invalid()
  }

  return value
}

function responseValue(
  value: unknown,
): CorroborationResponse {
  if (
    value !== 'SUPPORTS_REQUEST' &&
    value !== 'RAISES_CONCERN'
  ) {
    return invalid()
  }

  return value
}

function canonicalProof(value: unknown): string {
  if (
    typeof value !== 'string' ||
    value.length === 0 ||
    value.length > MAX_ENCODED_LENGTH ||
    value.length % 4 !== 0 ||
    !/^[A-Za-z0-9+/]+={0,2}$/.test(value)
  ) {
    return invalid()
  }

  try {
    const raw = atob(value)

    if (
      raw.length === 0 ||
      raw.length > MAX_PROOF_BYTES ||
      btoa(raw) !== value
    ) {
      return invalid()
    }
  } catch {
    return invalid()
  }

  return value
}

function validateExpectation(
  expected: CorroborationProofExpectation,
): CorroborationProofExpectation {
  return Object.freeze({
    requestId: requestIdentifier(expected.requestId),
    circleId: identifier(expected.circleId),
    policyVersion: version(expected.policyVersion),
    response: responseValue(expected.response),
  })
}

export function decodeCorroborationProof(
  input: unknown,
  expectation: CorroborationProofExpectation,
): CorroborationProof {
  const expected = validateExpectation(expectation)

  if (
    typeof input !== 'object' ||
    input === null ||
    Array.isArray(input)
  ) {
    return invalid()
  }

  const value = input as Record<string, unknown>

  if (
    Object.keys(value).length !== fields.length ||
    fields.some(
      key => !Object.prototype.hasOwnProperty.call(value, key),
    )
  ) {
    return invalid()
  }

  const requestId = requestIdentifier(value.request_id)
  const circleId = identifier(value.circle_id)
  const policyVersion = version(value.policy_version)
  const response = responseValue(value.response)

  if (
    value.action !== 'CORROBORATE' ||
    requestId !== expected.requestId ||
    circleId !== expected.circleId ||
    policyVersion !== expected.policyVersion ||
    response !== expected.response
  ) {
    return invalid()
  }

  return Object.freeze({
    proof: canonicalProof(value.proof),
    circle_id: circleId,
    action: 'CORROBORATE' as const,
    request_id: requestId,
    request_hash: digest(value.request_hash),
    challenge_id: identifier(value.challenge_id),
    challenge_commitment: digest(value.challenge_commitment),
    policy_version: policyVersion,
    response,
  })
}

/**
 * Generates a backend-verified Midnight proof.
 * This does not submit or accept a corroboration response.
 * Client validation is structural, not cryptographic.
 */
export async function generateCorroborationProof(
  apiClient: ApiClient,
  expectation: CorroborationProofExpectation,
  signal?: AbortSignal,
): Promise<CorroborationProof> {
  const expected = validateExpectation(expectation)

  signal?.throwIfAborted()

  const proof = await apiClient.request<CorroborationProof>(
    `/api/midnight/requests/${encodeURIComponent(expected.requestId)}/proof`,
    input => decodeCorroborationProof(input, expected),
    {
      method: 'POST',
      body: { response: expected.response },
      authenticated: true,
      expectedStatus: 200,
      ...(signal !== undefined ? { signal } : {}),
    },
  )

  signal?.throwIfAborted()

  return proof
}
