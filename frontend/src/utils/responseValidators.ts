import type {
  RequestChannel,
  RequestStatus,
  ChallengeState,
  VerificationOutcome,
} from '../types/common'

import type {
  CreateRequestResponse,
  RequestSummaryResponse,
  MyRequestsResponse,
  StoredRequest,
  RequestDetailsResponse,
  WaitingStatusResponse,
  EarlyCorroborationResponse,
  RequestCancellationResponse,
} from '../types/request'

import type {
  ChallengeSummaryResponse,
  CreatedChallengeResponse,
  ChallengeInboxItem,
  ChallengeInboxResponse,
  ChallengeDetailsResponse,
} from '../types/challenge'

import { parseUtcTimestamp } from './time'

type Data = Record<string, unknown>

function object(value: unknown): Data {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    throw new Error('Expected an object.')
  }

  return value as Data
}

function string(value: unknown): string {
  if (
    typeof value !== 'string' ||
    value.trim().length === 0
  ) {
    throw new Error('Expected a non-empty string.')
  }

  return value
}

function integer(
  value: unknown,
  minimum = 0,
): number {
  if (
    typeof value !== 'number' ||
    !Number.isSafeInteger(value) ||
    value < minimum
  ) {
    throw new Error('Invalid integer.')
  }

  return value
}

function boolean(value: unknown): boolean {
  if (typeof value !== 'boolean') {
    throw new Error('Expected a boolean.')
  }

  return value
}

function nullable<T>(
  value: unknown,
  decode: (input: unknown) => T,
): T | null {
  return value === null ? null : decode(value)
}

function array<T>(
  value: unknown,
  decode: (input: unknown) => T,
): T[] {
  if (!Array.isArray(value)) {
    throw new Error('Expected an array.')
  }

  return value.map(decode)
}

function oneOf<T extends string>(
  value: unknown,
  allowed: readonly T[],
): T {
  if (
    typeof value !== 'string' ||
    !allowed.includes(value as T)
  ) {
    throw new Error('Unexpected enumeration value.')
  }

  return value as T
}

function timestamp(value: unknown): string {
  const result = string(value)

  parseUtcTimestamp(result)

  return result
}

function hash(value: unknown): string {
  const result = string(value)

  if (!/^[0-9a-f]{64}$/.test(result)) {
    throw new Error('Invalid SHA-256 hash.')
  }

  return result
}

const UUID_PATTERN =
  '[0-9a-f]{8}-[0-9a-f]{4}-' +
  '[0-9a-f]{4}-[0-9a-f]{4}-' +
  '[0-9a-f]{12}'

export function validateRequestId(value: unknown): string {
  const result = string(value)

  if (!new RegExp(`^req_${UUID_PATTERN}$`).test(result)) {
    throw new Error('Invalid request ID.')
  }

  return result
}

export function validateChallengeId(value: unknown): string {
  const result = string(value)

  if (!new RegExp(`^ch_${UUID_PATTERN}$`).test(result)) {
    throw new Error('Invalid challenge ID.')
  }

  return result
}

function channel(value: unknown): RequestChannel {
  return oneOf(value, [
    'voice',
    'video',
    'text',
    'email',
  ] as const)
}

function requestStatus(value: unknown): RequestStatus {
  return oneOf(value, [
    'created',
    'delivered',
    'confirmed',
    'rejected',
    'expired',
    'cancelled',
  ] as const)
}

function challengeState(value: unknown): ChallengeState {
  return oneOf(value, [
    'issued',
    'used',
    'expired',
    'cancelled',
  ] as const)
}

// Validate authoritative request and challenge state pairs.

function validateLifecyclePair(
  status: RequestStatus,
  state: ChallengeState,
): void {
  const expectedStates: Record<RequestStatus, ChallengeState> = {
    created: 'issued',
    delivered: 'issued',
    confirmed: 'used',
    rejected: 'used',
    expired: 'expired',
    cancelled: 'cancelled',
  }

  if (expectedStates[status] !== state) {
    throw new Error(
      'Inconsistent request and challenge lifecycle states.',
    )
  }
}

function outcome(value: unknown): VerificationOutcome {
  return oneOf(value, [
    'DIRECTLY_AUTHORISED',
    'REJECTED',
    'CORROBORATED_NOT_AUTHORISED',
    'UNVERIFIED',
  ] as const)
}

function amount(value: unknown): number | null {
  return nullable(value, input => integer(input, 1))
}

function description(value: unknown): string {
  const result = string(value)

  if (Array.from(result).length > 280) {
    throw new Error('Invalid request description.')
  }

  return result
}

function challengeSummary(
  value: unknown,
): ChallengeSummaryResponse {
  const data = object(value)

  const issuedAt = timestamp(data.issuedAt)
  const expiresAt = timestamp(data.expiresAt)

  if (
    parseUtcTimestamp(expiresAt) -
    parseUtcTimestamp(issuedAt) !== 600_000
  ) {
    throw new Error('Invalid challenge lifetime.')
  }

  return {
    challengeId: validateChallengeId(data.challengeId),
    issuedAt,
    expiresAt,
    state: challengeState(data.state),
  }
}

function createdChallenge(
  value: unknown,
): CreatedChallengeResponse {
  const challenge = challengeSummary(value)

  if (challenge.state !== 'issued') {
    throw new Error('New challenge must be issued.')
  }

  return {
    ...challenge,
    state: 'issued',
  }
}

export function decodeCreateRequest(
  value: unknown,
): CreateRequestResponse {
  const data = object(value)

  const createdAt = timestamp(data.createdAt)
  const challenge = createdChallenge(data.challenge)

  if (createdAt !== challenge.issuedAt) {
    throw new Error('Request and challenge time mismatch.')
  }

  return {
    requestId: validateRequestId(data.requestId),
    requestHash: hash(data.requestHash),
    policyVersion: integer(data.policyVersion, 1),
    status: oneOf(data.status, ['delivered'] as const),
    createdAt,
    challenge,
  }
}

function requestSummary(
  value: unknown,
): RequestSummaryResponse {
  const data = object(value)

  return {
    requestId: validateRequestId(data.requestId),
    requestHash: hash(data.requestHash),
    circleId: string(data.circleId),
    expectedSenderId: string(data.expectedSenderId),
    requestType: string(data.requestType),
    channel: channel(data.channel),
    amountMinor: amount(data.amountMinor),
    currency: nullable(data.currency, string),
    createdAt: timestamp(data.createdAt),
    status: requestStatus(data.status),
    policyVersion: integer(data.policyVersion, 1),
  }
}

export function decodeMyRequests(
  value: unknown,
): MyRequestsResponse {
  const data = object(value)

  return {
    requests: array(data.requests, requestSummary),
  }
}

function storedRequest(value: unknown): StoredRequest {
  const data = object(value)

  const summary = requestSummary(value)

  const requesterId = string(data.requesterId)

  if (requesterId === summary.expectedSenderId) {
    throw new Error('Invalid request identities.')
  }

  return {
    ...summary,
    schemaVersion: oneOf(
      data.schemaVersion,
      ['1.1'] as const,
    ),
    requesterId,
    recipientName: nullable(data.recipientName, string),
    destinationAccount: nullable(
      data.destinationAccount,
      string,
    ),
    description: description(data.description),
    earlyCorroborationRequestedAt: nullable(
      data.earlyCorroborationRequestedAt,
      timestamp,
    ),
  }
}


// Decode authoritative request and challenge details.

export function decodeRequestDetails(
  value: unknown,
): RequestDetailsResponse {
  const data = object(value)

  // 1. Decode both persisted records.

  const request = storedRequest(data.request)
  const challenge = challengeSummary(data.challenge)

  // 2. Validate original issuance timestamps.

  if (request.createdAt !== challenge.issuedAt) {
    throw new Error(
      'Request and challenge time mismatch.',
    )
  }

  // 3. Validate lifecycle consistency.

  validateLifecyclePair(
    request.status,
    challenge.state,
  )

  // 4. Return validated details.

  return {
    request,
    challenge,
  }
}


// Decode authoritative waiting and terminal lifecycle status.

export function decodeWaitingStatus(
  value: unknown,
): WaitingStatusResponse {
  const data = object(value)

  // 1. Validate response fields.

  const result: WaitingStatusResponse = {
    requestId: validateRequestId(data.requestId),
    requestStatus: requestStatus(data.requestStatus),
    challengeState: challengeState(data.challengeState),
    serverTime: timestamp(data.serverTime),
    expiresAt: timestamp(data.expiresAt),
    corroborationAvailableAt: timestamp(
      data.corroborationAvailableAt,
    ),
    corroborationAvailable: boolean(
      data.corroborationAvailable,
    ),
    earlyCorroborationRequestedAt: nullable(
      data.earlyCorroborationRequestedAt,
      timestamp,
    ),
    corroborationCount: integer(data.corroborationCount),
    supportingCount: integer(data.supportingCount),
    concernCount: integer(data.concernCount),
    requiredCorroborations: integer(
      data.requiredCorroborations,
      1,
    ),
    policyVersion: integer(data.policyVersion, 1),
    outcome: nullable(data.outcome, outcome),
    reasonCode: string(data.reasonCode),
    isFinal: boolean(data.isFinal),
  }

  // 2. Validate lifecycle consistency.

  validateLifecyclePair(
    result.requestStatus,
    result.challengeState,
  )

  // 3. Validate corroboration counts.

  if (
    result.supportingCount + result.concernCount !==
    result.corroborationCount
  ) {
    throw new Error('Inconsistent corroboration counts.')
  }

  // 4. Validate terminal cancellation.

  if (result.requestStatus === 'cancelled') {
    if (
      result.challengeState !== 'cancelled' ||
      result.outcome !== null ||
      result.reasonCode !== 'REQUEST_CANCELLED' ||
      result.isFinal !== true ||
      result.corroborationAvailable !== false
    ) {
      throw new Error('Invalid cancelled request status.')
    }

    return result
  }

  // 5. Reject cancellation fields on other lifecycle states.

  if (
    result.challengeState === 'cancelled' ||
    result.outcome === null ||
    result.reasonCode === 'REQUEST_CANCELLED'
  ) {
    throw new Error(
      'Invalid cancellation fields for a non-cancelled request.',
    )
  }

  // 6. Validate provisional verification outcomes.

  if (
    !result.isFinal &&
    (
      result.outcome !== 'UNVERIFIED' ||
      result.reasonCode !== 'AWAITING_RESPONSES'
    )
  ) {
    throw new Error('Invalid provisional outcome.')
  }

  return result
}


// Decode authoritative cancellation metadata.

export function decodeRequestCancellation(
  value: unknown,
): RequestCancellationResponse {
  const data = object(value)

  return {
    requestId: validateRequestId(data.requestId),
    cancelledAt: timestamp(data.cancelledAt),
    cancelledBy: string(data.cancelledBy),
    cancellationPolicyDecisionId: string(
      data.cancellationPolicyDecisionId,
    ),
  }
}

export function decodeEarlyCorroboration(
  value: unknown,
): EarlyCorroborationResponse {
  const data = object(value)

  if (data.corroborationAvailable !== true) {
    throw new Error('Invalid corroboration response.')
  }

  return {
    requestId: validateRequestId(data.requestId),
    earlyCorroborationRequestedAt: timestamp(
      data.earlyCorroborationRequestedAt,
    ),
    corroborationAvailable: true,
    corroborationAvailableAt: timestamp(
      data.corroborationAvailableAt,
    ),
    expiresAt: timestamp(data.expiresAt),
  }
}

function inboxItem(value: unknown): ChallengeInboxItem {
  const data = object(value)

  const challenge = createdChallenge(value)

  return {
    ...challenge,
    requestId: validateRequestId(data.requestId),
    requesterId: string(data.requesterId),
    requesterName: string(data.requesterName),
    requestType: string(data.requestType),
    amountMinor: amount(data.amountMinor),
    currency: nullable(data.currency, string),
    policyVersion: integer(data.policyVersion, 1),
  }
}

export function decodeChallengeInbox(
  value: unknown,
): ChallengeInboxResponse {
  const data = object(value)

  return {
    challenges: array(data.challenges, inboxItem),
  }
}

export function decodeChallengeDetails(
  value: unknown,
): ChallengeDetailsResponse {
  const data = object(value)

  const item = inboxItem(value)

  const expectedSenderId = string(data.expectedSenderId)

  if (expectedSenderId === item.requesterId) {
    throw new Error('Invalid challenge identities.')
  }

  return {
    ...item,
    expectedSenderId,
    channel: channel(data.channel),
    description: description(data.description),
    recipientName: nullable(data.recipientName, string),
    destinationAccount: nullable(
      data.destinationAccount,
      string,
    ),
    requestHash: hash(data.requestHash),
  }
}
