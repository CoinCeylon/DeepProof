import type {
  CreateRequestInput,
  RequestFormValues,
  RequestFormErrors,
} from '../types/request'

import { REQUEST_CHANNELS } from '../types/common'

import { parseAmountMinor } from './amount'

export interface RequestTypeRule {
  readonly requiresAmount: boolean
  readonly requiresRecipient: boolean
  readonly requiresDestination: boolean
}

export interface RequestValidationConfig {
  readonly requesterId: string
  readonly requestTypes: Readonly<
    Record<string, RequestTypeRule>
  >
  readonly supportedCurrencies: readonly string[]
}

export type RequestValidationResult =
  | {
      valid: true
      input: CreateRequestInput
    }
  | {
      valid: false
      errors: RequestFormErrors
    }

export function validateRequestForm(
  values: RequestFormValues,
  config: RequestValidationConfig,
): RequestValidationResult {
  const errors: RequestFormErrors = {}

  if (!values.circleId.trim()) {
    errors.circleId = 'Select a trusted circle.'
  }

  if (!values.expectedSenderId.trim()) {
    errors.expectedSenderId = 'Select the expected sender.'
  } else if (
    values.expectedSenderId === config.requesterId
  ) {
    errors.expectedSenderId =
      'You cannot select yourself as the expected sender.'
  }

  if (
    values.channel === '' ||
    !REQUEST_CHANNELS.includes(values.channel)
  ) {
    errors.channel = 'Select a valid communication channel.'
  }

  const rule = Object.hasOwn(
    config.requestTypes,
    values.requestType,
  )
    ? config.requestTypes[values.requestType]
    : undefined

  if (!rule) {
    errors.requestType = 'Select a valid request type.'
  }

  if (!values.description.trim()) {
    errors.description = 'Enter the original request.'
  } else if (
    Array.from(values.description).length > 280
  ) {
    errors.description =
      'The description must not exceed 280 characters.'
  }

  let amountMinor: number | null = null
  let currency: string | null = null
  let recipientName: string | null = null
  let destinationAccount: string | null = null

  if (rule?.requiresAmount) {
    try {
      amountMinor = parseAmountMinor(values.amount)
    } catch {
      errors.amount =
        'Enter a positive amount with up to two decimal places.'
    }

    if (
      !config.supportedCurrencies.includes(values.currency)
    ) {
      errors.currency = 'Select a supported currency.'
    } else {
      currency = values.currency
    }

    recipientName = values.recipientName.trim()
      ? values.recipientName
      : null

    destinationAccount = values.destinationAccount.trim()
      ? values.destinationAccount
      : null

    if (rule.requiresRecipient && !recipientName) {
      errors.recipientName = 'Enter the recipient name.'
    }

    if (rule.requiresDestination && !destinationAccount) {
      errors.destinationAccount =
        'Enter the destination or payment identifier.'
    }
  }

  if (
    Object.keys(errors).length > 0 ||
    values.channel === '' ||
    !rule
  ) {
    return {
      valid: false,
      errors,
    }
  }

  return {
    valid: true,
    input: {
      circleId: values.circleId,
      expectedSenderId: values.expectedSenderId,
      channel: values.channel,
      requestType: values.requestType,
      description: values.description,
      amountMinor,
      currency,
      recipientName,
      destinationAccount,
    },
  }
}
