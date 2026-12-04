import type {
  MyRequestsResponse,
  RequestSummaryResponse,
} from '../types/request'

const baseRequest = {
  requestHash: '0'.repeat(64),
  circleId: 'mock-circle-001',
  policyVersion: 1,
}

export const mockDashboardRequests: RequestSummaryResponse[] = [
  {
    ...baseRequest,
    requestId: 'req_mock_001',
    expectedSenderId: 'mock-user-001',
    requestType: 'financial_request',
    channel: 'voice',
    amountMinor: 2500000,
    currency: 'LKR',
    createdAt: '2026-12-02T08:30:00Z',
    status: 'delivered',
  },
  {
    ...baseRequest,
    requestId: 'req_mock_002',
    expectedSenderId: 'mock-user-002',
    requestType: 'identity_verification',
    channel: 'video',
    amountMinor: null,
    currency: null,
    createdAt: '2026-12-02T07:15:00Z',
    status: 'confirmed',
  },
  {
    ...baseRequest,
    requestId: 'req_mock_003',
    expectedSenderId: 'mock-user-003',
    requestType: 'financial_request',
    channel: 'text',
    amountMinor: 1500000,
    currency: 'LKR',
    createdAt: '2026-12-01T10:00:00Z',
    status: 'rejected',
  },
  {
    ...baseRequest,
    requestId: 'req_mock_004',
    expectedSenderId: 'mock-user-004',
    requestType: 'message_verification',
    channel: 'email',
    amountMinor: null,
    currency: null,
    createdAt: '2026-12-01T09:00:00Z',
    status: 'expired',
  },
  {
    ...baseRequest,
    requestId: 'req_mock_005',
    expectedSenderId: 'mock-user-005',
    requestType: 'message_verification',
    channel: 'text',
    amountMinor: null,
    currency: null,
    createdAt: '2026-11-30T11:30:00Z',
    status: 'delivered',
  },
  {
    ...baseRequest,
    requestId: 'req_mock_006',
    expectedSenderId: 'mock-user-006',
    requestType: 'identity_verification',
    channel: 'voice',
    amountMinor: null,
    currency: null,
    createdAt: '2026-11-29T08:00:00Z',
    status: 'cancelled',
  },
]

export const mockDashboardResponse: MyRequestsResponse = {
  requests: mockDashboardRequests,
}
