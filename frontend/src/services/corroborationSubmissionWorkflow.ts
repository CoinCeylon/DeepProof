import type { ApiClient } from './apiClient'

import {
  checkCorroborationEligibility,
  checkCorroborationReadiness,
} from './corroborationReadinessApi'

import {
  generateCorroborationProof,
} from './corroborationProofApi'

import {
  createCorroborationIdempotencyKey,
  submitCorroborationAcceptance,
} from './corroborationAcceptanceApi'

import type {
  CorroborationSubmissionExpectation,
} from './corroborationAcceptanceApi'

import type {
  CorroborationAcceptance,
} from './corroborationAcceptanceContract'

export type CorroborationWorkflowContext =
  Readonly<Omit<CorroborationSubmissionExpectation, 'proof'>>

export type CorroborationWorkflowStage =
  | 'checking-eligibility'
  | 'checking-readiness'
  | 'generating-proof'
  | 'submitting-response'

export type CorroborationWorkflowResult =
  | Readonly<{
      status: 'accepted'
      acceptance: CorroborationAcceptance
    }>
  | Readonly<{
      status: 'not-submitted'
    }>
  | Readonly<{
      status: 'uncertain'
    }>

export interface CorroborationPendingAttempt {
  readonly expectation: CorroborationSubmissionExpectation
  readonly idempotencyKey: string
}

export interface CorroborationWorkflowOptions {
  readonly signal: AbortSignal

  // Must establish that the original account, device,
  // membership, credential and request context remain current.
  readonly assertCurrent: () => void

  // Must reserve the attempt before acceptance transport.
  // A failure here prevents submission.
  readonly reserveAttempt: (
    attempt: CorroborationPendingAttempt,
  ) => void

  readonly onStage?: (
    stage: CorroborationWorkflowStage,
  ) => void
}

function validateContext(
  input: CorroborationWorkflowContext,
): CorroborationWorkflowContext {
  const context = Object.freeze({
    requestId: input.requestId,
    userId: input.userId,
    deviceId: input.deviceId,
    memberId: input.memberId,
    circleId: input.circleId,
    requesterId: input.requesterId,
    expectedSenderId: input.expectedSenderId,
    policyVersion: input.policyVersion,
    expiresAt: input.expiresAt,
    response: input.response,
  })

  const identifiers = [
    context.requestId,
    context.userId,
    context.deviceId,
    context.memberId,
    context.circleId,
    context.requesterId,
    context.expectedSenderId,
  ]

  if (
    identifiers.some(
      value =>
        typeof value !== 'string' ||
        value.length === 0 ||
        value.trim() !== value,
    ) ||
    !/^req_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(
      context.requestId,
    ) ||
    context.userId === context.requesterId ||
    context.userId === context.expectedSenderId ||
    context.requesterId === context.expectedSenderId ||
    !Number.isSafeInteger(context.policyVersion) ||
    context.policyVersion < 1 ||
    !Number.isFinite(Date.parse(context.expiresAt)) ||
    (
      context.response !== 'SUPPORTS_REQUEST' &&
      context.response !== 'RAISES_CONCERN'
    )
  ) {
    throw new Error('Invalid corroboration workflow context.')
  }

  return context
}

/**
 * Coordinates the existing authenticated backend operations.
 *
 * Does not independently establish eligibility, verify a
 * cryptographic proof, or determine the final request outcome.
 *
 * Once acceptance transport may have started, failures are
 * treated conservatively as uncertain. No automatic replay.
 *
 * Production callers must supply a session-scoped reservation
 * and authoritative reconciliation mechanism.
 */
export async function executeCorroborationWorkflow(
  apiClient: ApiClient,
  input: CorroborationWorkflowContext,
  options: CorroborationWorkflowOptions,
): Promise<CorroborationWorkflowResult> {
  let acceptanceStarted = false

  try {
    const context = validateContext(input)

    function assertCurrent() {
      options.signal.throwIfAborted()
      options.assertCurrent()
      options.signal.throwIfAborted()

      if (Date.parse(context.expiresAt) <= Date.now()) {
        throw new Error('Corroboration window expired.')
      }
    }

    function stage(value: CorroborationWorkflowStage) {
      assertCurrent()
      options.onStage?.(value)
      assertCurrent()
    }

    stage('checking-eligibility')

    await checkCorroborationEligibility(
      apiClient,
      context.requestId,
      context.response,
      options.signal,
    )

    stage('checking-readiness')

    await checkCorroborationReadiness(
      apiClient,
      context.requestId,
      context.response,
      options.signal,
    )

    stage('generating-proof')

    const proof = await generateCorroborationProof(
      apiClient,
      {
        requestId: context.requestId,
        circleId: context.circleId,
        policyVersion: context.policyVersion,
        response: context.response,
      },
      options.signal,
    )

    assertCurrent()

    const expectation = Object.freeze({
      ...context,
      proof,
    })

    const idempotencyKey =
      createCorroborationIdempotencyKey()

    stage('submitting-response')

    options.reserveAttempt(
      Object.freeze({
        expectation,
        idempotencyKey,
      }),
    )

    // After reservation, never release the attempt merely
    // because an exception or cancellation occurs.
    acceptanceStarted = true

    assertCurrent()

    const acceptance =
      await submitCorroborationAcceptance(
        apiClient,
        expectation,
        idempotencyKey,
        options.signal,
      )

    // Do not reject a persisted acceptance merely because
    // the deadline passed while its response was in transit.
    options.signal.throwIfAborted()
    options.assertCurrent()
    options.signal.throwIfAborted()

    return Object.freeze({
      status: 'accepted' as const,
      acceptance,
    })
  } catch {
    return Object.freeze(
      acceptanceStarted
        ? { status: 'uncertain' as const }
        : { status: 'not-submitted' as const },
    )
  }
}
