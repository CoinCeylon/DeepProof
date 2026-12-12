import { UserRoundX, XCircle } from 'lucide-react'
import { Dialog } from '../ui/Dialog'
import { Button } from '../ui/Button'

export type RequestAction = 'corroborate' | 'cancel'

interface Props {
  action: RequestAction | null
  requestId: string
  onClose: () => void
  onConfirm: () => void
}

export function RequestActionDialog({
  action,
  requestId,
  onClose,
  onConfirm,
}: Props) {
  if (action === null) return null

  const cancelling = action === 'cancel'

  return (
    <Dialog
      open={true}
      title={
        cancelling
          ? 'Cancel this request?'
          : 'Sender unavailable?'
      }
      onClose={onClose}
      actions={
        <>
          <Button variant="secondary" onClick={onClose}>
            {cancelling ? 'Keep Request' : 'Cancel'}
          </Button>

          <Button
            variant={cancelling ? 'danger' : 'primary'}
            onClick={onConfirm}
          >
            {cancelling
              ? 'Cancel Request'
              : 'Request Corroboration'}
          </Button>
        </>
      }
    >
      <div className="dp-request-action-dialog">
        <div className={
          cancelling
            ? 'dp-action-dialog-icon dp-action-dialog-icon--danger'
            : 'dp-action-dialog-icon'
        }>
          {cancelling
            ? <XCircle size={22} aria-hidden="true" />
            : <UserRoundX size={22} aria-hidden="true" />}
        </div>

        {cancelling ? (
          <>
            <p className="dp-action-request-id">
              Request {requestId}
            </p>

            <p>
              No new responses will be accepted after cancellation.
            </p>

            <p>
              Previously accepted evidence will be preserved,
              but no verification outcome or new receipt will be issued.
            </p>

            <div className="dp-action-callout dp-action-callout--danger">
              This action cannot be undone.
            </div>

            <p className="dp-action-secondary-note">
              External payments or instructions are unaffected.
            </p>
          </>
        ) : (
          <>
            <p>
              You can request supporting information from
              eligible members before the normal waiting period
              ends, if permitted by the applicable policy.
            </p>

            <div className="dp-action-callout">
              Corroboration is not direct authorisation.
            </div>

            <p className="dp-action-secondary-note">
              The sender can still respond before the deadline.
            </p>
          </>
        )}
      </div>
    </Dialog>
  )
}
