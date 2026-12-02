import { useMemo } from 'react'

import { useAuth } from './useAuth'
import { createChallengeService } from '../services/challengeService'

export function useChallengeService() {
  const { apiClient } = useAuth()

  return useMemo(
    () => createChallengeService(apiClient),
    [apiClient],
  )
}
