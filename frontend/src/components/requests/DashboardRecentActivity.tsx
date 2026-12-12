import { Link } from 'react-router'
import { ChevronRight } from 'lucide-react'

import type {
  RequestSummaryResponse,
} from '../../types/request'

import {
  formatRequestLabel,
  formatRequestReference,
} from '../../utils/requestPresentation'

import {
  RequestLifecycleBadge,
} from './RequestLifecycleBadge'

interface DashboardRecentActivityProps {
  requests: readonly RequestSummaryResponse[]
}

export function DashboardRecentActivity({
  requests,
}: DashboardRecentActivityProps) {
  return (
    <ul
      className="dp-dashboard-mobile-activity"
      aria-label="Recent verification requests"
    >
      {requests.slice(0, 3).map(request => (
        <li key={request.requestId}>
          <Link
            className="dp-dashboard-activity-row dp-request-table-link"
            to={`/requests/${encodeURIComponent(request.requestId)}`}
            aria-label={`View request ${request.requestId}`}
          >
            <div className="dp-dashboard-activity-content">
              <span className="dp-dashboard-activity-title">
                {formatRequestLabel(request.requestType)}
                <span
                  className="dp-request-identifier"
                  title={request.requestId}
                >
                  {formatRequestReference(request.requestId)}
                </span>
              </span>

              <RequestLifecycleBadge
                status={request.status}
              />
            </div>

            <ChevronRight
              size={18}
              aria-hidden="true"
            />
          </Link>
        </li>
      ))}
    </ul>
  )
}
