import { useCallback } from 'react'

import {
  useRequestService,
} from './useRequestService'

import {
  useAuthenticatedQuery,
} from './useAuthenticatedQuery'

export function useMyRequests(
  enabled = true,
) {
  const requestService = useRequestService()

  const query = useCallback(
    (signal: AbortSignal) =>
      requestService.getMyRequests(signal),
    [requestService],
  )

  return useAuthenticatedQuery(
    query,
    enabled,
  )
}
