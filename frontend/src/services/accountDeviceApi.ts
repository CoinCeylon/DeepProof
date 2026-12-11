import type { ApiClient } from './apiClient'

import type {
  ApprovalDecisionInput,
} from '../types/accountFoundation'

import {
  accountTimestamp,
  decodeAccountIdentity,
  decodeRegisteredDevices,
  decodeAccountDeviceCompromise,
  decodeDeviceApproval,
  decodePendingDeviceApprovals,
} from '../utils/accountFoundationValidators'

function identifier(value: string): string {
  if (
    typeof value !== 'string' ||
    !/^[A-Za-z0-9_-]{1,128}$/.test(value)
  ) {
    throw new Error('Invalid account identifier.')
  }

  return value
}

function requireCircle(
  actual: string,
  expected: string,
): void {
  if (actual !== expected) {
    throw new Error('Device circle mismatch.')
  }
}

export function createAccountDeviceService(
  client: ApiClient,
) {
  return {
    async getIdentity(
      signal?: AbortSignal,
    ) {
      return client.request(
        '/api/account/identity',
        decodeAccountIdentity,
        {
          expectedStatus: 200,
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },

    async getRegisteredDevices(
      userId: string,
      signal?: AbortSignal,
    ) {
      const owner = identifier(userId)

      return client.request(
        '/api/account/devices',
        value => {
          const result = decodeRegisteredDevices(
            value,
          )

          if (
            result.devices.some(
              device => device.ownerId !== owner,
            )
          ) {
            throw new Error(
              'Registered device ownership mismatch.',
            )
          }

          return result
        },
        {
          expectedStatus: 200,
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },

    async reportCompromised(
      deviceId: string,
      userId: string,
      currentDeviceId: string | null,
      signal?: AbortSignal,
    ) {
      const id = identifier(deviceId)
      const owner = identifier(userId)

      return client.request(
        `/api/account/devices/${id}/compromise`,
        value => {
          const result =
            decodeAccountDeviceCompromise(value)

          if (
            result.device.deviceId !== id ||
            result.device.ownerId !== owner ||
            result.sessionInvalidated !==
              (id === currentDeviceId)
          ) {
            throw new Error(
              'Device compromise response mismatch.',
            )
          }

          return result
        },
        {
          method: 'POST',
          expectedStatus: 200,
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },

    async requestDeviceApproval(
      circleId: string,
      deviceId: string,
      signal?: AbortSignal,
    ) {
      const circle = identifier(circleId)
      const device = identifier(deviceId)

      return client.request(
        `/api/circles/${circle}/devices/approval-request`,
        value => {
          const result = decodeDeviceApproval(
            value,
          )

          requireCircle(result.circleId, circle)

          if (
            result.deviceId !== device ||
            result.status !== 'PENDING_APPROVAL'
          ) {
            throw new Error(
              'Device approval request mismatch.',
            )
          }

          return result
        },
        {
          method: 'POST',
          expectedStatus: 200,
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },

    async requestInitialDeviceApproval(
      circleId: string,
      deviceId: string,
      signal?: AbortSignal,
    ) {
      const circle = identifier(circleId)
      const device = identifier(deviceId)

      return client.request(
        `/api/circles/${circle}/devices/initial-approval-request`,
        value => {
          const result = decodeDeviceApproval(
            value,
          )

          requireCircle(result.circleId, circle)

          if (
            result.deviceId !== device ||
            result.status !== 'PENDING_APPROVAL'
          ) {
            throw new Error(
              'Device approval request mismatch.',
            )
          }

          return result
        },
        {
          method: 'POST',
          expectedStatus: 200,
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },

    async getPendingApprovals(
      circleId: string,
      signal?: AbortSignal,
    ) {
      const circle = identifier(circleId)

      return client.request(
        `/api/circles/${circle}/devices/pending-approvals`,
        value => {
          const result =
            decodePendingDeviceApprovals(value)

          requireCircle(result.circleId, circle)

          return result
        },
        {
          expectedStatus: 200,
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },

    async decideDeviceApproval(
      circleId: string,
      deviceId: string,
      input: ApprovalDecisionInput,
      signal?: AbortSignal,
    ) {
      const circle = identifier(circleId)
      const device = identifier(deviceId)

      const decision = input.decision

      if (
        decision !== 'APPROVE' &&
        decision !== 'REJECT'
      ) {
        throw new Error(
          'Invalid device approval decision.',
        )
      }

      const expectedUpdatedAt =
        accountTimestamp(
          input.expectedUpdatedAt,
        )

      return client.request(
        `/api/circles/${circle}/devices/${device}/approval-decision`,
        value => {
          const result = decodeDeviceApproval(
            value,
          )

          requireCircle(result.circleId, circle)

          const expectedStatus =
            decision === 'APPROVE'
              ? 'TRUSTED'
              : 'REJECTED'

          if (
            result.deviceId !== device ||
            result.status !== expectedStatus
          ) {
            throw new Error(
              'Device approval decision mismatch.',
            )
          }

          return result
        },
        {
          method: 'POST',
          body: {
            decision,
            expectedUpdatedAt,
          },
          expectedStatus: 200,
          ...(signal === undefined
            ? {}
            : { signal }),
        },
      )
    },
  }
}

export type AccountDeviceService =
  ReturnType<typeof createAccountDeviceService>
