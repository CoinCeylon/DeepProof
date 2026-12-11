import type { ApiClient } from './apiClient'

import {
  executeCorroborationWorkflow,
} from './corroborationSubmissionWorkflow'

import type {
  CorroborationWorkflowContext,
  CorroborationWorkflowStage,
} from './corroborationSubmissionWorkflow'

import {
  getCorroborationAttempt,
  reserveCorroborationAttempt,
  markCorroborationUncertain,
  recordCorroborationAcceptance,
} from './corroborationAttemptGuard'

import {
  recoverCorroborationAcceptance,
} from './corroborationAcceptanceApi'

import type {
  CorroborationAcceptance,
} from './corroborationAcceptanceContract'

export type CorroborationControllerResult =
  | Readonly<{ status: 'not-submitted' }>
  | Readonly<{ status: 'uncertain' }>
  | Readonly<{ status: 'unavailable' }>
  | Readonly<{
      status: 'accepted'
      acceptance: CorroborationAcceptance
    }>

export interface CorroborationControllerOptions {
  readonly signal: AbortSignal

  // Checks the original authenticated account and
  // request scope without imposing the submission deadline.
  readonly assertCurrent: () => void

  // Checks current eligibility, credential readiness
  // and the submission context before reservation.
  readonly assertSubmissionCurrent: () => void

  readonly onStage?: (
    stage: CorroborationWorkflowStage,
  ) => void
}

export interface CorroborationRecoveryScope {
  readonly requestId: string
  readonly userId: string
  readonly deviceId: string
  readonly memberId: string
  readonly circleId: string
}

const activeOperations =
  new WeakMap<AbortSignal, Set<string>>()

function acquire(
  signal: AbortSignal,
  requestId: string,
): (() => void) | undefined {
  signal.throwIfAborted()

  let operations = activeOperations.get(signal)

  if (!operations) {
    operations = new Set()
    activeOperations.set(signal, operations)

    const captured = operations

    signal.addEventListener(
      'abort',
      () => {
        captured.clear()
        activeOperations.delete(signal)
      },
      { once: true },
    )
  }

  if (operations.has(requestId)) {
    return undefined
  }

  operations.add(requestId)

  const captured = operations

  return () => {
    captured.delete(requestId)
  }
}

function checkCurrent(
  options: Pick<
    CorroborationControllerOptions,
    'signal' | 'assertCurrent'
  >,
): void {
  options.signal.throwIfAborted()
  options.assertCurrent()
  options.signal.throwIfAborted()
}

function matchesScope(
  scope: CorroborationRecoveryScope,
  expected: CorroborationRecoveryScope,
): boolean {
  return (
    scope.requestId === expected.requestId &&
    scope.userId === expected.userId &&
    scope.deviceId === expected.deviceId &&
    scope.memberId === expected.memberId &&
    scope.circleId === expected.circleId
  )
}

export async function submitControlledCorroboration(
  apiClient: ApiClient,
  context: CorroborationWorkflowContext,
  options: CorroborationControllerOptions,
): Promise<CorroborationControllerResult> {
  const snapshot = Object.freeze({ ...context })

  let release: (() => void) | undefined
  let reservedKey: string | undefined

  try {
    checkCurrent(options)

    release = acquire(
      options.signal,
      snapshot.requestId,
    )

    if (!release) {
      return { status: 'unavailable' }
    }

    const existing = getCorroborationAttempt(
      options.signal,
      snapshot.requestId,
    )

    if (existing) {
      // Never start a replacement submission.
      return { status: 'unavailable' }
    }

    options.assertSubmissionCurrent()

    const result = await executeCorroborationWorkflow(
      apiClient,
      snapshot,
      {
        signal: options.signal,

        assertCurrent: () => {
          checkCurrent(options)

          if (reservedKey === undefined) {
            options.assertSubmissionCurrent()
          }
        },

        reserveAttempt: attempt => {
          checkCurrent(options)
          options.assertSubmissionCurrent()

          if (!matchesScope(snapshot, attempt.expectation)) {
            throw new Error('Corroboration scope mismatch.')
          }

          reserveCorroborationAttempt(
            options.signal,
            attempt,
          )

          reservedKey = attempt.idempotencyKey
        },

        ...(options.onStage
          ? { onStage: options.onStage }
          : {}),
      },
    )

    checkCurrent(options)

    if (
      result.status === 'accepted' &&
      reservedKey !== undefined
    ) {
      recordCorroborationAcceptance(
        options.signal,
        snapshot.requestId,
        reservedKey,
        result.acceptance,
      )

      const stored = getCorroborationAttempt(
        options.signal,
        snapshot.requestId,
      )

      if (
        stored?.status !== 'accepted' ||
        !matchesScope(snapshot, stored.scope)
      ) {
        throw new Error('Validated acceptance unavailable.')
      }

      checkCurrent(options)

      return {
        status: 'accepted',
        acceptance: stored.acceptance,
      }
    }

    if (reservedKey !== undefined) {
      markCorroborationUncertain(
        options.signal,
        snapshot.requestId,
        reservedKey,
      )

      return { status: 'uncertain' }
    }

    return { status: 'not-submitted' }
  } catch {
    if (reservedKey !== undefined) {
      if (!options.signal.aborted) {
        try {
          markCorroborationUncertain(
            options.signal,
            snapshot.requestId,
            reservedKey,
          )
        } catch {
          // Never remove the original reservation.
        }
      }

      return { status: 'uncertain' }
    }

    return { status: 'not-submitted' }
  } finally {
    release?.()
  }
}

export async function recoverControlledCorroboration(
  apiClient: ApiClient,
  scope: CorroborationRecoveryScope,
  options: Pick<
    CorroborationControllerOptions,
    'signal' | 'assertCurrent'
  >,
): Promise<CorroborationControllerResult> {
  const snapshot = Object.freeze({ ...scope })

  let release: (() => void) | undefined

  try {
    checkCurrent(options)

    release = acquire(
      options.signal,
      snapshot.requestId,
    )

    if (!release) {
      return { status: 'unavailable' }
    }

    const existing = getCorroborationAttempt(
      options.signal,
      snapshot.requestId,
    )

    if (!existing) {
      return { status: 'unavailable' }
    }

    if (existing.status === 'accepted') {
      const payload =
        existing.acceptance.evidence.signedPayload

      if (
        !matchesScope(snapshot, existing.scope) ||
        payload.requestId !== snapshot.requestId ||
        payload.deviceId !== snapshot.deviceId ||
        payload.corroboratorId !== snapshot.memberId
      ) {
        return { status: 'unavailable' }
      }

      checkCurrent(options)

      return {
        status: 'accepted',
        acceptance: existing.acceptance,
      }
    }

    const attempt = existing.attempt

    if (!matchesScope(snapshot, attempt.expectation)) {
      return { status: 'unavailable' }
    }

    const acceptance =
      await recoverCorroborationAcceptance(
        apiClient,
        attempt.expectation,
        attempt.idempotencyKey,
        options.signal,
      )

    checkCurrent(options)

    recordCorroborationAcceptance(
      options.signal,
      snapshot.requestId,
      attempt.idempotencyKey,
      acceptance,
    )

    const stored = getCorroborationAttempt(
      options.signal,
      snapshot.requestId,
    )

    if (
      stored?.status !== 'accepted' ||
      !matchesScope(snapshot, stored.scope)
    ) {
      throw new Error('Validated recovery unavailable.')
    }

    checkCurrent(options)

    return {
      status: 'accepted',
      acceptance: stored.acceptance,
    }
  } catch {
    // Missing evidence, network errors and refusal
    // do not establish that a new submission is safe.
    return { status: 'uncertain' }
  } finally {
    release?.()
  }
}
