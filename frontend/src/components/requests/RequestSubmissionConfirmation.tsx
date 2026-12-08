import { Dialog, Button } from '../ui'

import type { CreateRequestInput } from '../../types/request'

interface Props {
  input: CreateRequestInput | null
  circleLabel: string
  senderLabel: string
  onBack: () => void
  onConfirm: () => void
  previewOnly: boolean
}

export function RequestSubmissionConfirmation({
  input,
  circleLabel,
  senderLabel,
  onBack,
  onConfirm,
  previewOnly,
}: Props) {
  if (input === null) return null

  return (
    <Dialog
      open={input !== null}
      title="Submit this request?"
      description="Review the details carefully. They cannot be edited after submission."
      onClose={onBack}
      actions={
        <>
          <Button variant="secondary" onClick={onBack}>
            Back
          </Button>
          <Button onClick={onConfirm}>
            Submit Request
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
            <dd>{input.channel}</dd>

            <dt>Request Type</dt>
            <dd>{input.requestType.replace(/_/g, ' ')}</dd>

            <dt>Original Request</dt>
            <dd>{input.description}</dd>

            {input.amountMinor != null && (
              <>
                <dt>Amount</dt>
                <dd>
                  {input.currency} {(input.amountMinor / 100).toFixed(2)}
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
