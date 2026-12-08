import type {
  RequestDetailsResponse,
  WaitingStatusResponse,
} from '../types/request'

export const mockRequestDetails: RequestDetailsResponse = {
  request: {
    schemaVersion: '1.1',
    requestId: 'req_mock_001',
    requestHash: 'a'.repeat(64),
    circleId: 'mock-circle-001',
    requesterId: 'mock-requester-001',
    expectedSenderId: 'mock-user-001',
    channel: 'voice',
    requestType: 'financial_request',
    amountMinor: 2500000,
    currency: 'LKR',
    recipientName: 'Example Recipient',
    destinationAccount: 'DEMO-001',
    description: 'Please verify the requested bank transfer of LKR 25,000.',
    policyVersion: 1,
    createdAt: '2026-12-04T04:30:00Z',
    status: 'delivered',
    earlyCorroborationRequestedAt: null,
  },
  challenge: {
    challengeId: 'ch_mock_001',
    issuedAt: '2026-12-04T04:30:00Z',
    expiresAt: '2026-12-04T04:40:00Z',
    state: 'issued',
  },
}

export const mockWaitingStatus: WaitingStatusResponse = {
  requestId: 'req_mock_001',
  requestStatus: 'delivered',
  challengeState: 'issued',
  serverTime: '2026-12-04T04:30:00Z',
  expiresAt: '2026-12-04T04:40:00Z',
  corroborationAvailableAt: '2026-12-04T04:35:00Z',
  corroborationAvailable: false,
  earlyCorroborationRequestedAt: null,
  corroborationCount: 0,
  supportingCount: 0,
  concernCount: 0,
  requiredCorroborations: 2,
  policyVersion: 1,
  outcome: null,
  reasonCode: 'AWAITING_VERIFICATION',
  isFinal: false,
}


export const previewScenarios = {
  waiting: '10 - Awaiting Verification',
  authorised: '14A - Directly Authorised',
  rejected: '14B - Rejected',
  corroborated: '14C - Not Directly Authorised',
  unverified: '14D - Blocking Concern',
  insufficient: '14D - Insufficient Evidence',
  cancelled: '14E - Cancelled',
} as const

export type PreviewScenario = keyof typeof previewScenarios

const finalStatus = {
  ...mockWaitingStatus,
  serverTime: '2026-12-04T04:40:00Z',
  corroborationAvailable: false,
  isFinal: true,
}

const scenarioStatuses: Record<
  PreviewScenario,
  WaitingStatusResponse
> = {
  waiting: mockWaitingStatus,

  authorised: {
    ...finalStatus,
    serverTime: '2026-12-04T04:37:00Z',
    requestStatus: 'confirmed',
    challengeState: 'used',
    outcome: 'DIRECTLY_AUTHORISED',
    reasonCode: 'DIRECT_CONFIRMATION',
    corroborationCount: 1,
    supportingCount: 1,
  },

  rejected: {
    ...finalStatus,
    serverTime: '2026-12-04T04:34:00Z',
    requestStatus: 'rejected',
    challengeState: 'used',
    outcome: 'REJECTED',
    reasonCode: 'DIRECT_REJECTION',
  },

  corroborated: {
    ...finalStatus,
    requestStatus: 'expired',
    challengeState: 'expired',
    outcome: 'CORROBORATED_NOT_AUTHORISED',
    reasonCode: 'CORROBORATION_THRESHOLD_MET',
    corroborationCount: 2,
    supportingCount: 2,
  },

  unverified: {
    ...finalStatus,
    requestStatus: 'expired',
    challengeState: 'expired',
    outcome: 'UNVERIFIED',
    reasonCode: 'CONCERN_BLOCKS',
    corroborationCount: 2,
    supportingCount: 1,
    concernCount: 1,
  },

  insufficient: {
    ...finalStatus,
    requestStatus: 'expired',
    challengeState: 'expired',
    outcome: 'UNVERIFIED',
    reasonCode: 'INSUFFICIENT_EVIDENCE',
    corroborationCount: 1,
    supportingCount: 1,
  },

  cancelled: {
    ...finalStatus,
    serverTime: '2026-12-04T04:38:00Z',
    requestStatus: 'cancelled',
    challengeState: 'cancelled',
    outcome: null,
    reasonCode: 'REQUEST_CANCELLED',
    corroborationCount: 1,
    supportingCount: 1,
  },
}

export function getPreviewScenario(
  scenario: PreviewScenario,
) {
  const receiptRequestIds: Partial<Record<PreviewScenario, string>> = {
    authorised: 'DP-1041',
    rejected: 'DP-1040',
    corroborated: 'DP-1038',
  }

  const waitingStatus: WaitingStatusResponse = {
    ...scenarioStatuses[scenario],
    requestId:
      receiptRequestIds[scenario] ??
      scenarioStatuses[scenario].requestId,
  }

  const details: RequestDetailsResponse = {
    request: {
      ...mockRequestDetails.request,
      requestId: waitingStatus.requestId,
      status: waitingStatus.requestStatus,
    },
    challenge: {
      ...mockRequestDetails.challenge,
      state: waitingStatus.challengeState,
    },
  }

  return { details, waitingStatus }
}
