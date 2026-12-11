import type {
  RequestSummaryResponse,
} from '../types/request'

export type RequestLifecycle =
  RequestSummaryResponse['status']

export type RequestFilter =
  'all' | RequestLifecycle

export type RequestSort =
  'newest' | 'oldest'

export const REQUEST_STATUS_LABELS:
  Record<RequestLifecycle, string> = {
    created: 'Created',
    delivered: 'Awaiting Verification',
    confirmed: 'Sender Confirmed',
    rejected: 'Sender Rejected',
    expired: 'Expired',
    cancelled: 'Cancelled',
  }

export function getRequestStatusLabel(
  status: RequestLifecycle,
): string {
  return REQUEST_STATUS_LABELS[status]
}

export function isPendingRequest(
  request: RequestSummaryResponse,
): boolean {
  return (
    request.status === 'created' ||
    request.status === 'delivered'
  )
}

export function formatRequestReference(value: string): string {
  const match = /^req_([0-9a-f]{8})-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.exec(value)

  const prefix = match?.[1]

  return prefix
    ? `REQ-${prefix.toUpperCase()}`
    : value
}

export function formatRequestLabel(
  value: string,
): string {
  if (value === 'money' || value === 'financial_request') {
    return 'Financial Request'
  }

  if (value === 'identity_verification') {
    return 'Identity Verification'
  }

  if (value === 'message_verification') {
    return 'Message Verification'
  }

  return value
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, letter =>
      letter.toUpperCase(),
    )
}

export function sortRequests(
  requests: readonly RequestSummaryResponse[],
  sort: RequestSort = 'newest',
): RequestSummaryResponse[] {
  return [...requests].sort((first, second) => {
    const comparison =
      first.createdAt.localeCompare(
        second.createdAt,
      )

    if (comparison === 0) {
      return first.requestId.localeCompare(
        second.requestId,
      )
    }

    return sort === 'newest'
      ? -comparison
      : comparison
  })
}

export function filterRequests(
  requests: readonly RequestSummaryResponse[],
  search: string,
  filter: RequestFilter,
  sort: RequestSort,
): RequestSummaryResponse[] {
  const term = search.trim().toLowerCase()

  const filtered = requests.filter(request => {
    if (
      filter !== 'all' &&
      request.status !== filter
    ) {
      return false
    }

    if (!term) {
      return true
    }

    const searchable = [
      request.requestId,
      formatRequestReference(request.requestId),
      request.expectedSenderId,
      request.circleId,
      request.requestType,
      formatRequestLabel(request.requestType),
      request.channel,
      getRequestStatusLabel(request.status),
    ]

    return searchable.some(value =>
      value.toLowerCase().includes(term),
    )
  })

  return sortRequests(filtered, sort)
}

export function getRequestStatistics(
  requests: readonly RequestSummaryResponse[],
) {
  return {
    total: requests.length,

    pending: requests.filter(
      isPendingRequest,
    ).length,

    confirmed: requests.filter(
      request => request.status === 'confirmed',
    ).length,

    rejected: requests.filter(
      request => request.status === 'rejected',
    ).length,

    expired: requests.filter(
      request => request.status === 'expired',
    ).length,

    cancelled: requests.filter(
      request => request.status === 'cancelled',
    ).length,
  }
}
