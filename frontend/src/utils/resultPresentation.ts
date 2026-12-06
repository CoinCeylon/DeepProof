import type { WaitingStatusResponse } from '../types/request'

export function getResultPresentation(
  status: WaitingStatusResponse,
) {
  if (status.requestStatus === 'cancelled') {
    return {
      kind: 'cancelled',
      title: 'Cancelled',
      description: 'No verification outcome issued.',
      guidance: 'Cancellation is not authorisation. No further responses can be submitted.',
    } as const
  }

  if (!status.isFinal) {
    return null
  }

  const outcome: string | null = status.outcome

  switch (outcome) {
    case 'DIRECTLY_AUTHORISED':
      return {
        kind: 'authorised',
        title: 'Directly Authorised',
        description: 'Direct sender authorisation was accepted under the applicable policy.',
        guidance: 'Review the details and receipt before acting.',
      } as const

    case 'REJECTED':
      return {
        kind: 'rejected',
        title: 'Rejected',
        description: 'The signed sender rejection was accepted under the applicable policy.',
        guidance: 'Do not act on the instruction. Contact the sender through a trusted channel.',
      } as const

    case 'CORROBORATED_NOT_AUTHORISED':
    case 'NOT_DIRECTLY_AUTHORISED':
      return {
        kind: 'corroborated',
        title: 'Not Directly Authorised',
        description: 'No direct response was accepted before expiry. The required corroboration threshold was met without a blocking concern.',
        guidance: 'Obtain a fresh direct response before acting.',
      } as const

    case 'UNVERIFIED':
      return {
        kind: 'unverified',
        title: 'Unverified',
        description: status.reasonCode === 'CONCERN_BLOCKS'
          ? 'An accepted blocking concern prevented verification.'
          : status.reasonCode === 'INSUFFICIENT_EVIDENCE' ? 'Insufficient eligible corroboration was received before expiry.' : 'The applicable verification requirements were not satisfied.',
        guidance: 'Do not rely on this request as authorisation.',
      } as const

    default:
      return null
  }
}

export function getDirectResponseLabel(
  status: WaitingStatusResponse,
): string {
  const result = getResultPresentation(status)

  switch (result?.kind) {
    case 'authorised':
      return 'Sender confirmation accepted'

    case 'rejected':
      return 'Sender rejection accepted'

    case 'corroborated':
    case 'unverified':
      return 'No direct response accepted'

    case 'cancelled':
      return 'No direct response accepted. Request cancelled.'

    default:
      return status.challengeState === 'issued' &&
        !status.isFinal &&
        (
          status.requestStatus === 'created' ||
          status.requestStatus === 'delivered'
        )
        ? 'Awaiting sender response'
        : 'Response status unavailable'
  }
}


export function getCorroborationGuidance(
  status: WaitingStatusResponse,
): string {
  const result = getResultPresentation(status)

  switch (result?.kind) {
    case 'authorised':
      return 'Corroboration is supporting information only and remains separate from direct authorisation.'

    case 'rejected':
      return 'Corroboration cannot override an accepted direct rejection.'

    case 'corroborated':
      return 'The supporting threshold was met. This does not constitute direct authorisation.'

    case 'unverified':
      return status.reasonCode === 'CONCERN_BLOCKS'
        ? 'Blocking concern: Yes. An accepted concern prevented verification.'
        : 'Corroboration does not constitute direct authorisation.'

    case 'cancelled':
      return 'Previously accepted corroboration evidence is preserved. No further responses are accepted.'

    default:
      return 'Corroboration does not constitute direct authorisation.'
  }
}
