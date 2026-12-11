import { ArrowLeft, FileCheck2 } from 'lucide-react'
import { Link } from 'react-router'

import type { WaitingStatusResponse } from '../../types/request'
import type { VerificationEvidence } from '../../types/verificationPresentation'
import { getResultPresentation } from '../../utils/resultPresentation'

interface Props {
  status: WaitingStatusResponse
  evidence?: VerificationEvidence
  onPreviewReceipt: () => void
  receiptAccess?: {
    requestId: string
    availability: string
    onViewReceipt: () => void
  }
}

export function RequestResultActions({
  status,
  evidence,
  onPreviewReceipt,
  receiptAccess,
}: Props) {
  const result = getResultPresentation(status)

  if (!result) return null

  if (result.kind === 'cancelled') {
    return (
      <section className="dp-final-actions">
        <div className="dp-final-action-copy">
          {evidence?.cancellationDetails && (
            <strong>{evidence.cancellationDetails}</strong>
          )}

          <p>
            No further responses can be accepted.
            No verification receipt will be issued.
          </p>
        </div>

        <Link
          to="/requests"
          className="dp-final-action-button"
        >
          <ArrowLeft size={16} />
          Back to My Requests
        </Link>
      </section>
    )
  }

  const receiptAvailable = receiptAccess
    ? receiptAccess.requestId === status.requestId &&
      receiptAccess.availability === 'available'
    : import.meta.env.DEV &&
      evidence?.simulated !== false &&
      evidence?.receiptAvailability === 'Available'

  const handleReceipt = () => {
    if (!receiptAvailable) return

    if (receiptAccess) {
      receiptAccess.onViewReceipt()
    } else {
      onPreviewReceipt()
    }
  }

  return (
    <section className="dp-final-actions">
      <div className="dp-final-action-copy">
        <strong>
          {result.kind === 'unverified'
            ? 'Verification Record'
            : 'Verification Receipt'}
        </strong>

        <p>
          {receiptAvailable
            ? (receiptAccess ? 'Receipt available.' : 'Simulated receipt available for preview.')
            : evidence?.simulated === false &&
                evidence.receiptAvailability === 'Available'
              ? 'Receipt available. Receipt viewing is not yet connected.'
              : evidence?.simulated === false
                ? `Receipt availability: ${evidence.receiptAvailability}.`
                : 'Receipt availability has not yet been reported.'}
        </p>
      </div>

      <button
        type="button"
        className="dp-final-action-button"
        disabled={!receiptAvailable}
        onClick={handleReceipt}
      >
        <FileCheck2 size={16} />

        {result.kind === 'unverified'
          ? 'View Verification Record'
          : 'View Receipt'}
      </button>
    </section>
  )
}
