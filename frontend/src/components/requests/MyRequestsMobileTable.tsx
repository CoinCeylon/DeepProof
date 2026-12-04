import { Link } from 'react-router'
import { ChevronRight } from 'lucide-react'
import type { RequestSummaryResponse } from '../../types/request'
import { formatRequestLabel } from '../../utils/requestPresentation'

interface Props {
  requests: readonly RequestSummaryResponse[]
}

const shortStatuses = {
  created: 'Created',
  delivered: 'Awaiting',
  confirmed: 'Confirmed',
  rejected: 'Rejected',
  expired: 'Expired',
  cancelled: 'Cancelled',
}

const fullStatuses = {
  created: 'Created',
  delivered: 'Awaiting Verification',
  confirmed: 'Sender Confirmed',
  rejected: 'Sender Rejected',
  expired: 'Expired',
  cancelled: 'Cancelled',
}

const shortTypes: Record<string, string> = {
  financial_request: 'Financial',
  identity_verification: 'Identity',
  message_verification: 'Message',
}

export function MyRequestsMobileTable({ requests }: Props) {
  return (
    <section
      className="dp-my-mobile-table"
      aria-label="Request history"
    >
      <div className="dp-my-mobile-table-heading">
        <span>Request</span>
        <span>Status</span>
        <span />
      </div>

      {requests.map(request => (
        <Link
          key={request.requestId}
          to={`/requests/${encodeURIComponent(request.requestId)}`}
          className="dp-my-mobile-row"
          aria-label={`View request ${request.requestId}: ${formatRequestLabel(request.requestType)}, ${fullStatuses[request.status]}`}
        >
          <div className="dp-my-mobile-request">
            <strong>
              {shortTypes[request.requestType] ??
                formatRequestLabel(request.requestType)}
            </strong>
            <time dateTime={request.createdAt}>
              {new Date(request.createdAt).toLocaleDateString(
                'en-GB',
                { day: 'numeric', month: 'short' }
              )}
            </time>
          </div>

          <span
            className={`dp-request-status dp-request-status--${request.status}`}
            title={fullStatuses[request.status]}
          >
            {shortStatuses[request.status]}
          </span>

          <ChevronRight size={14} aria-hidden="true" />
        </Link>
      ))}
    </section>
  )
}
