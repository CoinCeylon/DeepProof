import {
  decodeCorroborationAcceptance,
} from './corroborationAcceptanceContract'

import type {
  CorroborationPendingAttempt,
} from './corroborationSubmissionWorkflow'

import type {
  CorroborationAcceptance,
} from './corroborationAcceptanceContract'

export type CorroborationAttemptState =
  | Readonly<{
      status: 'pending'
      attempt: CorroborationPendingAttempt
    }>
  | Readonly<{
      status: 'uncertain'
      attempt: CorroborationPendingAttempt
    }>
  | Readonly<{
      status: 'accepted'
      acceptance: CorroborationAcceptance
      scope: Readonly<{
        requestId: string
        userId: string
        deviceId: string
        memberId: string
        circleId: string
      }>
    }>

type SessionAttempts = Map<string, CorroborationAttemptState>

const sessions = new WeakMap<AbortSignal, SessionAttempts>()

function requireSession(signal: AbortSignal): SessionAttempts {
  signal.throwIfAborted()

  let attempts = sessions.get(signal)

  if (!attempts) {
    attempts = new Map()
    sessions.set(signal, attempts)

    signal.addEventListener(
      'abort',
      () => {
        attempts?.clear()
        sessions.delete(signal)
      },
      { once: true },
    )
  }

  return attempts
}

function requireRequestId(requestId: string): void {
  if (
    typeof requestId !== 'string' ||
    !/^req_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?![\s\S])/.test(requestId)
  ) {
    throw new Error('Invalid corroboration request.')
  }
}

export function getCorroborationAttempt(
  signal: AbortSignal,
  requestId: string,
): CorroborationAttemptState | undefined {
  requireRequestId(requestId)

  return requireSession(signal).get(requestId)
}

export function reserveCorroborationAttempt(
  signal: AbortSignal,
  attempt: CorroborationPendingAttempt,
): void {
  const requestId = attempt.expectation.requestId

  requireRequestId(requestId)

  if (
    typeof attempt.idempotencyKey !== 'string' ||
    !/^[A-Za-z0-9._~-]{16,128}(?![\s\S])/.test(attempt.idempotencyKey)
  ) {
    throw new Error('Invalid corroboration attempt key.')
  }

  const attempts = requireSession(signal)

  if (attempts.has(requestId)) {
    throw new Error('A corroboration attempt already exists.')
  }

  const snapshot = Object.freeze({
    idempotencyKey: attempt.idempotencyKey,
    expectation: Object.freeze({
      ...attempt.expectation,
      proof: Object.freeze({
        ...attempt.expectation.proof,
      }),
    }),
  })

  signal.throwIfAborted()

  attempts.set(
    requestId,
    Object.freeze({
      status: 'pending',
      attempt: snapshot,
    }),
  )
}

export function markCorroborationUncertain(
  signal: AbortSignal,
  requestId: string,
  idempotencyKey: string,
): void {
  const current = getCorroborationAttempt(signal, requestId)

  if (
    !current ||
    current.status === 'accepted' ||
    current.attempt.idempotencyKey !== idempotencyKey
  ) {
    throw new Error('Corroboration attempt mismatch.')
  }

  requireSession(signal).set(
    requestId,
    Object.freeze({
      status: 'uncertain',
      attempt: current.attempt,
    }),
  )
}

export function recordCorroborationAcceptance(
  signal: AbortSignal,
  requestId: string,
  idempotencyKey: string,
  acceptance: CorroborationAcceptance,
): void {
  const current = getCorroborationAttempt(signal, requestId)

  if (
    !current ||
    current.status === 'accepted' ||
    current.attempt.idempotencyKey !== idempotencyKey ||
    acceptance.requestId !== requestId ||
    acceptance.response !== current.attempt.expectation.response ||
    acceptance.success !== true
  ) {
    throw new Error('Corroboration acceptance mismatch.')
  }

  const expectation = current.attempt.expectation

  const validated = decodeCorroborationAcceptance(
    acceptance,
    expectation,
  )

  const scope = Object.freeze({
    requestId: expectation.requestId,
    userId: expectation.userId,
    deviceId: expectation.deviceId,
    memberId: expectation.memberId,
    circleId: expectation.circleId,
  })

  signal.throwIfAborted()

  requireSession(signal).set(
    requestId,
    Object.freeze({
      status: 'accepted',
      acceptance: validated,
      scope,
    }),
  )
}
