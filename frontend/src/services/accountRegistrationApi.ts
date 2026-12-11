import type { ApiClient } from './apiClient'

import {
  accountRecord,
  accountString,
  accountBoolean,
} from '../utils/accountFoundationValidators'

export interface AccountRegistrationInput {
  fullName: string
  email: string
  password: string
  confirmPassword: string
}

export interface RegisteredAccount {
  userId: string
  fullName: string
  email: string
  emailVerified: boolean
  deviceId: null
  circleId: null
  simulated: false
}

export function decodeRegisteredAccount(
  value: unknown,
): RegisteredAccount {
  const data = accountRecord(value)

  if (
    data.simulated !== false ||
    data.deviceId !== null ||
    data.circleId !== null
  ) {
    throw new Error(
      'Invalid account registration response.',
    )
  }

  return {
    userId: accountString(data.userId),
    fullName: accountString(data.fullName),
    email: accountString(data.email),
    emailVerified: accountBoolean(
      data.emailVerified,
    ),
    deviceId: null,
    circleId: null,
    simulated: false,
  }
}

export function createAccountRegistrationService(
  client: ApiClient,
) {
  return {
    async register(
      input: AccountRegistrationInput,
      signal?: AbortSignal,
    ): Promise<RegisteredAccount> {
      const fullName = input.fullName.trim()
      const email = input.email.trim().toLowerCase()

      if (
        !fullName ||
        Array.from(fullName).length > 120
      ) {
        throw new Error(
          'Please enter a valid full name.',
        )
      }

      if (
        email.length > 254 ||
        !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)
      ) {
        throw new Error(
          'Please enter a valid email address.',
        )
      }

      if (
        Array.from(input.password).length < 15 ||
        Array.from(input.password).length > 256
      ) {
        throw new Error(
          'Your password must contain 15 to 256 characters.',
        )
      }

      if (
        input.password !== input.confirmPassword
      ) {
        throw new Error(
          'Your passwords do not match.',
        )
      }

      return client.request(
        '/api/auth/register',
        decodeRegisteredAccount,
        {
          method: 'POST',
          authenticated: false,
          expectedStatus: 201,
          body: {
            fullName,
            email,
            password: input.password,
            confirmPassword:
              input.confirmPassword,
          },
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },
  }
}

export type AccountRegistrationService =
  ReturnType<typeof createAccountRegistrationService>
