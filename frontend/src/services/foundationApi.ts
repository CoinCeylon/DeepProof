import type { ApiClient } from './apiClient'

import type { AuthIdentity } from '../types/auth'

import type {
  AdvanceMinutes,
  IdentityChoicesResponse,
  CircleView,
  ClockView,
  CompromiseResponse,
} from '../types/foundation'

import {
  decodeIdentityChoices,
  decodeCircleView,
  decodeClockView,
  decodeCompromiseResponse,
} from '../utils/foundationValidators'

/**
 * Person 1 foundation API operations.
 *
 * The shared AuthProvider owns authentication,
 * access tokens and session isolation.
 */

export function createFoundationService(
  client: ApiClient,
) {
  return {
    getIdentities(
      signal: AbortSignal,
    ): Promise<IdentityChoicesResponse> {
      return client.request(
        '/api/demo/identities',
        decodeIdentityChoices,
        {
          authenticated: false,
          expectedStatus: 200,
          signal,
        },
      )
    },

    getCircle(
      identity: AuthIdentity,
      signal: AbortSignal,
    ): Promise<CircleView> {
      return client.request(
        '/api/demo/circle',
        value => {
          const circle = decodeCircleView(value)

          if (
            circle.currentUserId !== identity.userId ||
            circle.currentDeviceId !== identity.deviceId
          ) {
            throw new Error(
              'Circle session identity mismatch.',
            )
          }

          return circle
        },
        {
          expectedStatus: 200,
          signal,
        },
      )
    },

    getTime(
      signal: AbortSignal,
    ): Promise<ClockView> {
      return client.request(
        '/api/time',
        decodeClockView,
        {
          expectedStatus: 200,
          signal,
        },
      )
    },

    async advanceTime(
      minutes: AdvanceMinutes,
      signal: AbortSignal,
    ): Promise<ClockView> {
      if (
        minutes !== 1 &&
        minutes !== 5 &&
        minutes !== 10
      ) {
        throw new Error(
          'Choose 1, 5 or 10 minutes.',
        )
      }

      return client.request(
        '/api/demo/time/advance',
        decodeClockView,
        {
          method: 'POST',
          body: { minutes },
          expectedStatus: 200,
          signal,
        },
      )
    },

    async reportCompromised(
      deviceId: string,
      identity: AuthIdentity,
      signal: AbortSignal,
    ): Promise<CompromiseResponse> {
      if (!/^[A-Za-z0-9_-]+$/.test(deviceId)) {
        throw new Error('Invalid device identifier.')
      }

      return client.request(
        `/api/devices/${encodeURIComponent(deviceId)}/compromise`,
        value => {
          const result = decodeCompromiseResponse(value)

          if (
            result.device.deviceId !== deviceId ||
            result.device.ownerId !== identity.userId ||
            result.sessionInvalidated !==
              (deviceId === identity.deviceId)
          ) {
            throw new Error(
              'Compromise response identity mismatch.',
            )
          }

          return result
        },
        {
          method: 'POST',
          expectedStatus: 200,
          signal,
        },
      )
    },
  }
}

export type FoundationService =
  ReturnType<typeof createFoundationService>
