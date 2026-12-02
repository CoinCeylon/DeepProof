
import { Link } from 'react-router'

import {
  DataTable,
} from '../ui'

import type {
  DataTableColumn,
} from '../ui'

import type {
  RequestSummaryResponse,
} from '../../types/request'

import {
  formatRequestLabel,
} from '../../utils/requestPresentation'

import {
  formatAmountMinor,
} from '../../utils/amount'

import {
  formatUtcForDisplay,
} from '../../utils/time'

import {
  RequestLifecycleBadge,
} from './RequestLifecycleBadge'

interface RequestTableProps {
  requests: readonly RequestSummaryResponse[]
  caption?: string
}

function getRequestPath(
  request: RequestSummaryResponse,
): string {
  return `/requests/${encodeURIComponent(request.requestId)}`
}

function getRequestAmount(
  request: RequestSummaryResponse,
): string {
  return request.amountMinor !== null &&
    request.currency !== null
    ? formatAmountMinor(
        request.amountMinor,
        request.currency,
      )
    : 'Not applicable'
}

const columns: DataTableColumn<RequestSummaryResponse>[] = [
  {
    key: 'request',
    header: 'Request',
    render: request => (
      <div>
        <Link
          className="dp-request-table-link"
          to={getRequestPath(request)}
        >
          {formatRequestLabel(request.requestType)}
        </Link>

        <div className="dp-request-identifier">
          {request.requestId}
        </div>
      </div>
    ),
  },
  {
    key: 'sender',
    header: 'Expected Sender',
    render: request => request.expectedSenderId,
  },
  {
    key: 'channel',
    header: 'Channel',
    render: request =>
      formatRequestLabel(request.channel),
  },
  {
    key: 'amount',
    header: 'Amount',
    render: getRequestAmount,
  },
  {
    key: 'createdAt',
    header: 'Created',
    render: request =>
      formatUtcForDisplay(request.createdAt),
  },
  {
    key: 'status',
    header: 'Status',
    render: request => (
      <RequestLifecycleBadge
        status={request.status}
      />
    ),
  },
  {
    key: 'action',
    header: 'Action',
    render: request => (
      <Link
        className="dp-request-table-link"
        to={getRequestPath(request)}
        aria-label={`View request ${request.requestId}`}
      >
        View Details
      </Link>
    ),
  },
]

function RequestMobileCard({
  request,
}: {
  request: RequestSummaryResponse
}) {
  return (
    <article className="dp-request-mobile-card">

      <div className="dp-request-mobile-card-header">
        <div className="dp-request-mobile-card-title">

          <Link
            className="dp-request-table-link"
            to={getRequestPath(request)}
          >
            {formatRequestLabel(request.requestType)}
          </Link>

          <div className="dp-request-identifier">
            {request.requestId}
          </div>

        </div>

        <RequestLifecycleBadge
          status={request.status}
        />
      </div>

      <dl className="dp-request-mobile-details">

        <div className="dp-request-mobile-detail">
          <dt>Expected Sender</dt>
          <dd>{request.expectedSenderId}</dd>
        </div>

        <div className="dp-request-mobile-detail">
          <dt>Channel</dt>
          <dd>
            {formatRequestLabel(request.channel)}
          </dd>
        </div>

        <div className="dp-request-mobile-detail">
          <dt>Amount</dt>
          <dd>{getRequestAmount(request)}</dd>
        </div>

        <div className="dp-request-mobile-detail">
          <dt>Created</dt>
          <dd>
            {formatUtcForDisplay(request.createdAt)}
          </dd>
        </div>

      </dl>

      <div className="dp-request-mobile-card-footer">
        <Link
          className="dp-request-mobile-action"
          to={getRequestPath(request)}
          aria-label={`View request ${request.requestId}`}
        >
          View Details

          <span aria-hidden="true">
            →
          </span>
        </Link>
      </div>

    </article>
  )
}

export function RequestTable({
  requests,
  caption = 'Verification requests',
}: RequestTableProps) {
  return (
    <div className="dp-request-table-container">

      {/* Desktop and tablet table */}

      <div className="dp-request-desktop-table">
        <DataTable
          caption={caption}
          columns={columns}
          rows={[...requests]}
          getRowKey={request => request.requestId}
          emptyMessage="No requests to display."
        />
      </div>

      {/* Mobile request cards */}

      <section
        className="dp-request-mobile-list"
        aria-label={caption}
      >
        <h3 className="dp-request-mobile-list-title">
          {caption}
        </h3>

        {requests.length === 0 ? (
          <p className="dp-request-mobile-empty">
            No requests to display.
          </p>
        ) : (
          requests.map(request => (
            <RequestMobileCard
              key={request.requestId}
              request={request}
            />
          ))
        )}
      </section>

    </div>
  )
}
