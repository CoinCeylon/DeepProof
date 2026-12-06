import type {
  RequestValidationConfig,
} from '../utils/requestValidation'

export const mockRequestCircles = [
  {
    value: 'mock-circle-001',
    label: 'Family Circle',
  },
  {
    value: 'mock-circle-002',
    label: 'Trusted Friends',
  },
]

export const mockSendersByCircle = {
  'mock-circle-001': [
    { value: 'mock-user-001', label: 'Alex (Demo)' },
    { value: 'mock-user-002', label: 'Sarah (Demo)' },
  ],
  'mock-circle-002': [
    { value: 'mock-user-003', label: 'Daniel (Demo)' },
    { value: 'mock-user-004', label: 'Emma (Demo)' },
  ],
}

export const mockRequestValidationConfig: RequestValidationConfig = {
  requesterId: 'mock-requester-001',
  requestTypes: {
    financial_request: {
      requiresAmount: true,
      requiresRecipient: true,
      requiresDestination: true,
    },
    identity_verification: {
      requiresAmount: false,
      requiresRecipient: false,
      requiresDestination: false,
    },
    message_verification: {
      requiresAmount: false,
      requiresRecipient: false,
      requiresDestination: false,
    },
  },
  supportedCurrencies: ['LKR'],
}
