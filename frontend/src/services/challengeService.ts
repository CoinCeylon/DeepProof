import type { ApiClient } from './apiClient'

import type {
  ChallengeInboxResponse,
  ChallengeDetailsResponse,
} from '../types/challenge'

import {
  decodeChallengeInbox,
  decodeChallengeDetails,
  validateChallengeId,
} from '../utils/responseValidators'

export function createChallengeService(client: ApiClient) {
  return {
    getInbox(
      signal: AbortSignal,
    ): Promise<ChallengeInboxResponse> {
      return client.request(
        '/api/challenges/inbox',
        decodeChallengeInbox,
        {
          expectedStatus: 200,
          signal,
        },
      )
    },

    getChallengeDetails(
      challengeId: string,
      signal: AbortSignal,
    ): Promise<ChallengeDetailsResponse> {
      const id = validateChallengeId(challengeId)

      return client.request(
        `/api/challenges/${encodeURIComponent(id)}`,
        value => {
          const result = decodeChallengeDetails(value)

          if (result.challengeId !== challengeId) {
            throw new Error('Challenge identity mismatch.')
          }

          return result
        },
        {
          expectedStatus: 200,
          signal,
        },
      )
    },
  }
}

export type ChallengeService =
  ReturnType<typeof createChallengeService>
