export const requestId =
  'req_12345678-1234-4234-8234-123456789abc'

export const challengeId =
  'ch_87654321-4321-4321-8321-abcdef123456'

export const requestHash = 'a'.repeat(64)

export const createdAt = '2026-11-27T10:00:00Z'
export const expiresAt = '2026-11-27T10:10:00Z'
export const unlockAt = '2026-11-27T10:05:00Z'
export const earlyAt = '2026-11-27T10:02:00Z'

export const createInput = {
  circleId: 'circle_perera',
  expectedSenderId: 'mum',
  channel: 'email',
  requestType: 'BANK_TRANSFER',
  description: 'Verify the original transfer.',
  amountMinor: 485000,
  currency: 'USD',
  recipientName: 'Northbridge Supplies',
  destinationAccount: '4821',
}

export const challenge = {
  challengeId,
  issuedAt: createdAt,
  expiresAt,
  state: 'issued',
}

export const creationResponse = {
  requestId,
  requestHash,
  policyVersion: 1,
  status: 'delivered',
  createdAt,
  challenge,
}

export const requestSummary = {
  requestId,
  requestHash,
  circleId: createInput.circleId,
  expectedSenderId: createInput.expectedSenderId,
  requestType: createInput.requestType,
  channel: createInput.channel,
  amountMinor: createInput.amountMinor,
  currency: createInput.currency,
  createdAt,
  status: 'delivered',
  policyVersion: 1,
}

export const storedRequest = {
  ...requestSummary,
  schemaVersion: '1.1',
  requesterId: 'alex',
  recipientName: createInput.recipientName,
  destinationAccount: createInput.destinationAccount,
  description: createInput.description,
  earlyCorroborationRequestedAt: null,
}

export const requestDetails = {
  request: storedRequest,
  challenge,
}

export const myRequests = {
  requests: [requestSummary],
}

export const waitingStatus = {
  requestId,
  requestStatus: 'delivered',
  challengeState: 'issued',
  serverTime: createdAt,
  expiresAt,
  corroborationAvailableAt: unlockAt,
  corroborationAvailable: false,
  earlyCorroborationRequestedAt: null,
  corroborationCount: 0,
  supportingCount: 0,
  concernCount: 0,
  requiredCorroborations: 2,
  policyVersion: 1,
  outcome: 'UNVERIFIED',
  reasonCode: 'AWAITING_RESPONSES',
  isFinal: false,
}

export const earlyCorroboration = {
  requestId,
  earlyCorroborationRequestedAt: earlyAt,
  corroborationAvailable: true,
  corroborationAvailableAt: earlyAt,
  expiresAt,
}

export const inboxItem = {
  ...challenge,
  requestId,
  requesterId: 'alex',
  requesterName: 'Alex',
  requestType: createInput.requestType,
  amountMinor: createInput.amountMinor,
  currency: createInput.currency,
  policyVersion: 1,
}

export const inboxResponse = {
  challenges: [inboxItem],
}

export const challengeDetails = {
  ...inboxItem,
  expectedSenderId: createInput.expectedSenderId,
  channel: createInput.channel,
  description: createInput.description,
  recipientName: createInput.recipientName,
  destinationAccount: createInput.destinationAccount,
  requestHash,
}

export function jsonResponse(value, status = 200) {
  return new Response(JSON.stringify(value), {
    status,
    headers: {
      'Content-Type': 'application/json',
    },
  })
}



// Cancellation fixtures.

// 1. Authoritative cancellation metadata.

export const cancelledAt = '2026-11-27T10:06:00Z'

export const cancellationResponse = {
  requestId,
  cancelledAt,
  cancelledBy: storedRequest.requesterId,
  cancellationPolicyDecisionId: 'policy_decision_001',
}

// 2. Cancelled request history.

export const cancelledRequestSummary = {
  ...requestSummary,
  status: 'cancelled',
}

export const cancelledMyRequests = {
  requests: [
    cancelledRequestSummary,
  ],
}

// 3. Cancelled request and challenge details.

export const cancelledRequestDetails = {
  request: {
    ...storedRequest,
    status: 'cancelled',
    earlyCorroborationRequestedAt: earlyAt,
  },
  challenge: {
    ...challenge,
    state: 'cancelled',
  },
}

// 4. Terminal cancellation status.
//
// Previously accepted corroboration evidence is preserved.
// Cancellation does not produce a verification outcome.

export const cancelledWaitingStatus = {
  ...waitingStatus,
  requestStatus: 'cancelled',
  challengeState: 'cancelled',
  serverTime: cancelledAt,
  corroborationAvailableAt: earlyAt,
  corroborationAvailable: false,
  earlyCorroborationRequestedAt: earlyAt,
  corroborationCount: 2,
  supportingCount: 1,
  concernCount: 1,
  outcome: null,
  reasonCode: 'REQUEST_CANCELLED',
  isFinal: true,
}
