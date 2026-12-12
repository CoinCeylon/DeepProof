import { formatRequestLabel, formatRequestReference } from '../../utils/requestPresentation'
import { ChevronDown, LockKeyhole } from 'lucide-react'

import { LockedRequestDetails } from './LockedRequestDetails'
import type { StoredRequest } from '../../types/request'

interface Props {
  request: StoredRequest
  requesterName?: string
  senderName?: string
  circleName?: string
}

export function MobileRequestSummary({
  request,
  requesterName,
  senderName,
  circleName,
}: Props) {
  const amount =
    request.amountMinor !== null &&
    request.currency !== null
      ? `${request.currency} ${(request.amountMinor / 100).toLocaleString('en-LK', {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
        })}`
      : null

  return (
    <section className="dp-mobile-request-summary">
      <div className="dp-mobile-summary-top">
        <span>
          {formatRequestLabel(request.requestType)} · {formatRequestLabel(request.channel)}
        </span>

        <span className="dp-mobile-locked-label">
          <LockKeyhole size={12} />
          Locked
        </span>
      </div>

      {amount && (
        <strong className="dp-mobile-summary-amount">
          {amount}
        </strong>
      )}

      <span className="dp-request-identifier" title={request.requestId}>
        {formatRequestReference(request.requestId)}
      </span>

      <p className="dp-mobile-summary-sender">
        {senderName ?? 'Name unavailable'}
      </p>

      <details className="dp-mobile-expand">
        <summary>
          View request details
          <ChevronDown size={16} />
        </summary>

        <LockedRequestDetails
          request={request}
          {...(requesterName !== undefined ? { requesterName } : {})}
          {...(senderName !== undefined ? { senderName } : {})}
          {...(circleName !== undefined ? { circleName } : {})}
        />
      </details>
    </section>
  )
}
