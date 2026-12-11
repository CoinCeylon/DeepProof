import { formatRequestLabel, formatRequestReference } from '../../utils/requestPresentation'
import { LockKeyhole } from 'lucide-react'

import { DetailList } from '../ui/DetailList'
import type { DetailItem } from '../ui/DetailList'
import type { StoredRequest } from '../../types/request'
import { formatUtcForDisplay } from '../../utils/time'

interface LockedRequestDetailsProps {
  request: StoredRequest
  requesterName?: string
  senderName?: string
  circleName?: string
}

function formatLabel(value: string): string {
  return value
    .replace(/_/g, ' ')
    .replace(/\b\w/g, character => character.toUpperCase())
}

export function LockedRequestDetails({
  request,
  requesterName,
  senderName,
  circleName,
}: LockedRequestDetailsProps) {
  const items: DetailItem[] = [
    {
      key: 'requestReference',
      label: 'Request Reference',
      value: formatRequestReference(request.requestId),
    },
    {
      key: 'requester',
      label: 'Requester',
      value: requesterName ?? 'Name unavailable',
    },
    {
      key: 'circle',
      label: 'Trusted Circle',
      value: circleName ?? 'Circle name unavailable',
    },
    {
      key: 'sender',
      label: 'Expected Sender',
      value: senderName ?? 'Name unavailable',
    },
    {
      key: 'channel',
      label: 'Channel',
      value: formatLabel(request.channel),
    },
    {
      key: 'type',
      label: 'Request Type',
      value: formatRequestLabel(request.requestType),
    },
    {
      key: 'created',
      label: 'Submitted',
      value: formatUtcForDisplay(request.createdAt),
    },
  ]

  if (
    request.amountMinor !== null &&
    request.currency !== null
  ) {
    items.push({
      key: 'amount',
      label: 'Amount',
      value: `${request.currency} ${
        (request.amountMinor / 100).toLocaleString('en-LK', {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
        })
      }`,
    })
  }

  if (request.recipientName !== null) {
    items.push({
      key: 'recipient',
      label: 'Recipient',
      value: request.recipientName,
    })
  }

  if (request.destinationAccount !== null) {
    items.push({
      key: 'destination',
      label: 'Payment Identifier',
      value: request.destinationAccount,
    })
  }

  return (
    <section
      className="dp-request-detail-panel dp-locked-details"
      aria-labelledby="locked-details-heading"
    >
      <div className="dp-request-panel-heading">
        <h2 id="locked-details-heading">
          Locked Request Details
        </h2>
        <LockKeyhole size={18} aria-hidden="true" />
      </div>

      <DetailList items={items} />

      <div className="dp-original-request">
        <h3>Original Request</h3>
        <p>{request.description}</p>
      </div>

      <div className="dp-request-lock-notice">
        <LockKeyhole size={14} aria-hidden="true" />
        <span>
          Request details cannot be edited after submission.
        </span>
      </div>
    </section>
  )
}
