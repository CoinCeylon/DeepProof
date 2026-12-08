import { ConfirmationDialog } from '../ui/ConfirmationDialog'
import type { DirectDecision } from '../../types/decision'

interface Props {
  decision: DirectDecision | null
  loading: boolean
  onConfirm: () => void
  onCancel: () => void
}

export function DecisionConfirmation({
  decision,
  loading,
  onConfirm,
  onCancel,
}: Props) {
  const confirming = decision === 'CONFIRMED'

  return (
    <ConfirmationDialog
      open={decision !== null}
      title={confirming
        ? 'Confirm this request?'
        : 'Reject this request?'}
      description={confirming
        ? 'You are directly authorising the locked request. Your signed response cannot be changed.'
        : 'You are rejecting the locked request. Your signed response cannot be changed.'}
      confirmLabel={confirming ? 'Confirm Request' : 'Reject Request'}
      variant={confirming ? 'primary' : 'danger'}
      loading={loading}
      onConfirm={onConfirm}
      onCancel={onCancel}
    />
  )
}
