import { formatRequestLabel } from '../../utils/requestPresentation'
import { Dialog, Button } from '../ui'

import type { CreateRequestInput } from '../../types/request'

interface Props {
  input: CreateRequestInput | null
  circleLabel: string
  senderLabel: string
  onBack: () => void
  onConfirm: () => void
  previewOnly: boolean
  submitting?: boolean
}

export function RequestSubmissionConfirmation({
  input,
  circleLabel,
  senderLabel,
  onBack,
  onConfirm,
  previewOnly,
  submitting = false,
}: Props) {
  if (input === null) return null

  return (
    <Dialog
      open={input !== null}
      title="Submit this request?"
      description="Review the details carefully. They cannot be edited after submission."
      onClose={() => { if (!submitting) onBack() }}
      actions={
        <>
          <Button variant="secondary" onClick={onBack} disabled={submitting}>
            Back
          </Button>
          <Button onClick={onConfirm} disabled={submitting}>
            {submitting ? 'Submitting...' : 'Submit Request'}
          </Button>
        </>
      }
    >
      {input && (
        <div className="dp-request-confirmation">
          <dl>
            <dt>Trusted Circle</dt>
            <dd>{circleLabel}</dd>

            <dt>Expected Sender</dt>
            <dd>{senderLabel}</dd>

            <dt>Channel</dt>
            <dd>{formatRequestLabel(input.channel)}</dd>

            <dt>Request Type</dt>
            <dd>{formatRequestLabel(input.requestType)}</dd>

            <dt>Original Request</dt>
            <dd>{input.description}</dd>

            {input.amountMinor != null && (
              <>
                <dt>Amount</dt>
                <dd>
                  {input.currency} {(input.amountMinor / 100).toLocaleString('en-LK', {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2,
                  })}
                </dd>

                <dt>Recipient</dt>
                <dd>{input.recipientName}</dd>

                <dt>Payment Identifier</dt>
                <dd>{input.destinationAccount}</dd>
              </>
            )}
          </dl>

          <p className="dp-drawer-lock-notice">
            Submitting a request does not authorise a payment.
          </p>

          {submitting && (
            <p role="status">
              Submitting your verification request.
              Please wait.
            </p>
          )}

          {previewOnly && (

            <p className="dp-drawer-lock-notice">
              Development preview only. No request will be sent.
            </p>
          )}
        </div>
      )}
    </Dialog>
  )
}
