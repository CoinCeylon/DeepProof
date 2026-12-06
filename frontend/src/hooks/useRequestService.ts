import { useMemo } from 'react'

import { useAuth } from './useAuth'
import { createRequestService } from '../services/requestService'

export function useRequestService() {
  const { apiClient } = useAuth()

  return useMemo(
    () => createRequestService(apiClient),
    [apiClient],
  )
}
