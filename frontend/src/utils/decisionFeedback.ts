export type DecisionFeedbackKind =
  | 'expired'
  | 'cancelled'
  | 'already-recorded'
  | 'used'
  | 'closed'
  | 'untrusted'
  | 'unauthorised'
  | 'uncertain'
  | 'unavailable'

export interface DecisionFailure {
  kind: DecisionFeedbackKind
  title: string
  description: string
}

export function getDecisionFailure(
  code: string | null,
  requestStatus?: string,
  challengeState?: string,
  uncertain = false,
): DecisionFailure {
  if (requestStatus === 'closed') {
    return {
      kind: 'closed',
      title: 'Request closed',
      description:
        'This request is no longer accepting direct responses.',
    }
  }

  if (code === 'DECISION_ALREADY_ACCEPTED') {
    return {
      kind: 'already-recorded',
      title: 'Decision already recorded',
      description:
        'This request can no longer accept another direct response.',
    }
  }

  if (code === 'DEVICE_NOT_TRUSTED') {
    return {
      kind: 'untrusted',
      title: 'Device not trusted',
      description:
        'This device is not eligible to submit a signed response.',
    }
  }

  if (code === 'ACCESS_DENIED' ||
      code === 'UNAUTHORISED_SENDER' ||
      code === 'MEMBERSHIP_CONTEXT_MISMATCH') {
    return {
      kind: 'unauthorised',
      title: 'Response not permitted',
      description:
        'Your current identity is not permitted to respond to this request.',
    }
  }

  if (code === 'CHALLENGE_EXPIRED' ||
      code === 'REQUEST_EXPIRED' ||
      requestStatus === 'expired' ||
      challengeState === 'expired') {
    return {
      kind: 'expired',
      title: 'Request expired',
      description:
        'The verification deadline has passed. A response can no longer be submitted.',
    }
  }

  if (requestStatus === 'cancelled' ||
      challengeState === 'cancelled') {
    return {
      kind: 'cancelled',
      title: 'Request cancelled',
      description:
        'This request has been cancelled. No further response can be submitted.',
    }
  }

  if (requestStatus === 'confirmed' ||
      requestStatus === 'rejected') {
    return {
      kind: 'already-recorded',
      title: 'Decision already recorded',
      description:
        'This request can no longer accept another direct response.',
    }
  }

  if (code === 'CHALLENGE_ALREADY_USED' ||
      challengeState === 'used') {
    return {
      kind: 'used',
      title: 'Challenge already used',
      description:
        'This verification challenge can no longer accept a response.',
    }
  }

  if (uncertain) {
    return {
      kind: 'uncertain',
      title: 'Submission status unknown',
      description:
        'We could not confirm whether your response was recorded. Do not submit another response until its status has been verified.',
    }
  }

  return {
    kind: 'unavailable',
    title: 'Request unavailable',
    description:
      'This request is not currently available for a direct response.',
  }
}
