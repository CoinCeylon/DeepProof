import {
  decodeCorroborationProof,
} from './corroborationProofApi'

import type {
  CorroborationProof,
} from './corroborationProofApi'

export interface CorroborationAcceptanceExpectation {
  readonly proof: CorroborationProof
  readonly memberId: string
  readonly deviceId: string
  readonly requesterId: string
  readonly expectedSenderId: string
  readonly expiresAt: string
}

export interface AcceptedCorroborationPayload {
  readonly version: 1
  readonly requestId: string
  readonly requestHash: string
  readonly requesterId: string
  readonly expectedSenderId: string
  readonly corroboratorId: string
  readonly deviceId: string
  readonly decision: 'CORROBORATED'
  readonly response: CorroborationProof['response']
  readonly challengeId: string
  readonly challengeCommitment: string
  readonly policyVersion: number
  readonly expiresAt: string
  readonly signedAt: string
}

export interface CorroborationAcceptance {
  readonly success: true
  readonly submissionId: string
  readonly requestId: string
  readonly decision: 'CORROBORATED'
  readonly response: CorroborationProof['response']
  readonly evidence: Readonly<{
    signedPayload: AcceptedCorroborationPayload
    signature: string
    verified: true
    eligible: true
    receivedAt: string
    acceptedAt: string
    policyDecisionId: string
  }>
}

function invalid(): never {
  throw new Error('Invalid corroboration acceptance response.')
}

function record(
  input: unknown,
  fields: readonly string[],
): Record<string, unknown> {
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

  return value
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

function timestamp(value: unknown): string {
  if (
    typeof value !== 'string' ||
    !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(value)
  ) {
    return invalid()
  }

  const time = Date.parse(value)

  if (
    !Number.isFinite(time) ||
    new Date(time).toISOString() !==
      value.replace(/Z$/, '.000Z')
  ) {
    return invalid()
  }

  return value
}

function signature(value: unknown): string {
  if (
    typeof value !== 'string' ||
    value.length !== 88 ||
    !/^[A-Za-z0-9+/]{86}==$/.test(value)
  ) {
    return invalid()
  }

  try {
    const bytes = atob(value)

    if (bytes.length !== 64 || btoa(bytes) !== value) {
      return invalid()
    }
  } catch {
    return invalid()
  }

  return value
}

export function decodeCorroborationAcceptance(
  input: unknown,
  expectation: CorroborationAcceptanceExpectation,
): CorroborationAcceptance {
  const proof = decodeCorroborationProof(
    expectation.proof,
    {
      requestId: expectation.proof.request_id,
      circleId: expectation.proof.circle_id,
      policyVersion: expectation.proof.policy_version,
      response: expectation.proof.response,
    },
  )

  const memberId = identifier(expectation.memberId)
  const deviceId = identifier(expectation.deviceId)
  const requesterId = identifier(expectation.requesterId)
  const expectedSenderId = identifier(expectation.expectedSenderId)

  const expiry = Date.parse(expectation.expiresAt)

  if (
    !Number.isFinite(expiry) ||
    requesterId === expectedSenderId
  ) {
    return invalid()
  }

  const result = record(input, [
    'success',
    'submissionId',
    'requestId',
    'decision',
    'response',
    'evidence',
  ])

  const submissionId = identifier(result.submissionId)

  if (
    !/^sub_[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(submissionId) ||
    result.success !== true ||
    result.requestId !== proof.request_id ||
    result.decision !== 'CORROBORATED' ||
    result.response !== proof.response
  ) {
    return invalid()
  }

  const evidence = record(result.evidence, [
    'signedPayload',
    'signature',
    'verified',
    'eligible',
    'receivedAt',
    'acceptedAt',
    'policyDecisionId',
  ])

  if (
    evidence.verified !== true ||
    evidence.eligible !== true
  ) {
    return invalid()
  }

  const payload = record(evidence.signedPayload, [
    'version',
    'requestId',
    'requestHash',
    'requesterId',
    'expectedSenderId',
    'corroboratorId',
    'deviceId',
    'decision',
    'response',
    'challengeId',
    'challengeCommitment',
    'policyVersion',
    'expiresAt',
    'signedAt',
  ])

  const expectedFields = {
    version: 1,
    requestId: proof.request_id,
    requestHash: proof.request_hash,
    requesterId,
    expectedSenderId,
    corroboratorId: memberId,
    deviceId,
    decision: 'CORROBORATED',
    response: proof.response,
    challengeId: proof.challenge_id,
    challengeCommitment: proof.challenge_commitment,
    policyVersion: proof.policy_version,
  }

  for (const [key, value] of Object.entries(expectedFields)) {
    if (payload[key] !== value) {
      return invalid()
    }
  }

  const expiresAt = timestamp(payload.expiresAt)
  const signedAt = timestamp(payload.signedAt)
  const receivedAt = timestamp(evidence.receivedAt)
  const acceptedAt = timestamp(evidence.acceptedAt)

  if (
    Date.parse(expiresAt) !== expiry ||
    Date.parse(signedAt) > Date.parse(receivedAt) ||
    Date.parse(receivedAt) > Date.parse(acceptedAt) ||
    Date.parse(acceptedAt) >= expiry
  ) {
    return invalid()
  }

  const signedPayload: AcceptedCorroborationPayload =
    Object.freeze({
      version: 1,
      requestId: proof.request_id,
      requestHash: proof.request_hash,
      requesterId,
      expectedSenderId,
      corroboratorId: memberId,
      deviceId,
      decision: 'CORROBORATED',
      response: proof.response,
      challengeId: proof.challenge_id,
      challengeCommitment: proof.challenge_commitment,
      policyVersion: proof.policy_version,
      expiresAt,
      signedAt,
    })

  return Object.freeze({
    success: true,
    submissionId,
    requestId: proof.request_id,
    decision: 'CORROBORATED',
    response: proof.response,
    evidence: Object.freeze({
      signedPayload,
      signature: signature(evidence.signature),
      verified: true,
      eligible: true,
      receivedAt,
      acceptedAt,
      policyDecisionId: identifier(
        evidence.policyDecisionId,
      ),
    }),
  })
}
