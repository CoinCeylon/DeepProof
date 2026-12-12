import type { ApiClient } from './apiClient'

import type {
  CreateCircleInput,
  ApprovalDecisionInput,
} from '../types/accountFoundation'

import {
  accountTimestamp,
  decodeAccountCircleView,
  decodeAccountOnboardingStatus,
  decodeCreateCircle,
  decodeCreatedInvitation,
  decodeInvitationHistory,
  decodeAcceptInvitation,
  decodeMembershipApplications,
  decodeMembershipDecision,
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
    throw new Error('Account circle identity mismatch.')
  }
}

export function createAccountFoundationService(
  client: ApiClient,
) {
  return {
    async getCircle(
      circleId: string,
      signal?: AbortSignal,
    ) {
      const id = identifier(circleId)

      return client.request(
        `/api/circles/${id}`,
        value => {
          const result = decodeAccountCircleView(value)

          requireCircle(
            result.circle.circleId,
            id,
          )

          return result
        },
        {
          expectedStatus: 200,
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },

    async getOnboardingStatus(
      signal?: AbortSignal,
    ) {
      return client.request(
        '/api/account/onboarding-status',
        decodeAccountOnboardingStatus,
        {
          expectedStatus: 200,
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },

    async createCircle(
      input: CreateCircleInput,
      signal?: AbortSignal,
    ) {
      const circleName = input.circleName.trim()

      if (
        Array.from(circleName).length < 1 ||
        Array.from(circleName).length > 100
      ) {
        throw new Error(
          'Enter a circle name of 1 to 100 characters.',
        )
      }

      const description =
        input.description?.trim() || null

      if (
        description !== null &&
        Array.from(description).length > 500
      ) {
        throw new Error(
          'Circle description cannot exceed 500 characters.',
        )
      }

      return client.request(
        '/api/circles',
        decodeCreateCircle,
        {
          method: 'POST',
          body: {
            circleName,
            description,
          },
          expectedStatus: 201,
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },

    async createInvitation(
      circleId: string,
      signal?: AbortSignal,
    ) {
      const id = identifier(circleId)

      return client.request(
        `/api/circles/${id}/invitations`,
        value => {
          const result = decodeCreatedInvitation(value)

          requireCircle(result.circleId, id)

          return result
        },
        {
          method: 'POST',
          expectedStatus: 201,
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },

    async getInvitations(
      circleId: string,
      signal?: AbortSignal,
    ) {
      const id = identifier(circleId)

      return client.request(
        `/api/circles/${id}/invitations`,
        value => {
          const result = decodeInvitationHistory(value)

          requireCircle(result.circleId, id)

          return result
        },
        {
          expectedStatus: 200,
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },

    async acceptInvitation(
      invitationCode: string,
      signal?: AbortSignal,
    ) {
      const code = invitationCode.trim()

      if (!/^[A-Za-z0-9_-]{43}$/.test(code)) {
        throw new Error(
          'Enter a valid circle invitation code.',
        )
      }

      return client.request(
        '/api/circles/invitations/accept',
        decodeAcceptInvitation,
        {
          method: 'POST',
          body: {
            invitationCode: code,
          },
          expectedStatus: 201,
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },

    async getMembershipApplications(
      circleId: string,
      signal?: AbortSignal,
    ) {
      const id = identifier(circleId)

      return client.request(
        `/api/circles/${id}/membership-applications`,
        value => {
          const result =
            decodeMembershipApplications(value)

          requireCircle(result.circleId, id)

          return result
        },
        {
          expectedStatus: 200,
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },

    async decideMembershipApplication(
      circleId: string,
      applicationId: string,
      input: ApprovalDecisionInput,
      signal?: AbortSignal,
    ) {
      const id = identifier(circleId)

      const application = identifier(
        applicationId,
      )

      if (
        input.decision !== 'APPROVE' &&
        input.decision !== 'REJECT'
      ) {
        throw new Error('Invalid approval decision.')
      }

      const expectedUpdatedAt = accountTimestamp(
        input.expectedUpdatedAt,
      )

      return client.request(
        `/api/circles/${id}/membership-applications/${application}/decision`,
        value => {
          const result = decodeMembershipDecision(
            value,
          )

          requireCircle(
            result.application.circleId,
            id,
          )

          const expectedStatus =
            input.decision === 'APPROVE'
              ? 'APPROVED'
              : 'REJECTED'

          if (
            result.application.applicationId !==
              application ||
            result.application.status !==
              expectedStatus
          ) {
            throw new Error(
              'Membership decision response mismatch.',
            )
          }

          return result
        },
        {
          method: 'POST',
          body: {
            decision: input.decision,
            expectedUpdatedAt,
          },
          expectedStatus: 200,
          ...(signal === undefined ? {} : { signal }),
        },
      )
    },
  }
}

export type AccountFoundationService =
  ReturnType<typeof createAccountFoundationService>
