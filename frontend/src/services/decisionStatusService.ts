import type { ApiClient } from './apiClient'
import { validateChallengeId, validateRequestId } from '../utils/responseValidators'
import { parseUtcTimestamp } from '../utils/time'
import type { DirectDecision } from '../types/decision'

export interface RecordedDecision {
  requestId: string
  decision: DirectDecision
  deviceId: string
  signedAt: string
  receivedAt: string
  acceptedAt: string
}
export type DecisionStatus = { requestId: string; challengeId: string } & (
  { state: 'ACCEPTED'; decision: RecordedDecision } |
  { state: 'PENDING' | 'CANCELLED' | 'EXPIRED' | 'CLOSED'; decision: null }
)
function obj(v: unknown): Record<string, unknown> {
  if (!v || typeof v !== 'object' || Array.isArray(v)) throw new Error('Invalid status response')
  return v as Record<string, unknown>
}
function str(v: unknown): string {
  if (typeof v !== 'string' || !v.trim()) throw new Error('Invalid status field')
  return v
}
export function decodeDecisionStatus(v: unknown): DecisionStatus {
  const r = obj(v)
  const requestId = validateRequestId(r.requestId)
  const challengeId = validateChallengeId(r.challengeId)
  if (r.state === 'ACCEPTED') {
    const d = obj(r.decision)
    if (d.value !== 'CONFIRMED' && d.value !== 'REJECTED') throw new Error('Invalid decision')
    const signedAt = str(d.signedAt), receivedAt = str(d.receivedAt), acceptedAt = str(d.acceptedAt)
    if (!(parseUtcTimestamp(signedAt) <= parseUtcTimestamp(receivedAt) && parseUtcTimestamp(receivedAt) <= parseUtcTimestamp(acceptedAt))) throw new Error('Invalid timestamp order')
    return { requestId, challengeId, state: r.state, decision: { requestId, decision: d.value, deviceId: str(d.deviceId), signedAt, receivedAt, acceptedAt } }
  }
  if ((r.state === 'PENDING' || r.state === 'CANCELLED' || r.state === 'EXPIRED' || r.state === 'CLOSED') && r.decision === null) return { requestId, challengeId, state: r.state, decision: null }
  throw new Error('Invalid status response')
}
export function getDecisionStatus(client: ApiClient, challengeId: string, signal: AbortSignal) {
  validateChallengeId(challengeId)
  return client.request(`/api/challenges/${encodeURIComponent(challengeId)}/decision-status`, value => {
    const status = decodeDecisionStatus(value)
    if (status.challengeId !== challengeId) throw new Error('Challenge binding mismatch')
    return status
  }, { expectedStatus: 200, signal })
}
