import type { ReactNode } from 'react'

import { Dialog } from './Dialog'
import { Button } from './Button'

export interface ConfirmationDialogProps {
  readonly open: boolean
  readonly title: string
  readonly description: string
  readonly confirmLabel: string
  readonly cancelLabel?: string
  readonly variant?: 'primary' | 'danger'
  readonly loading?: boolean
  readonly error?: ReactNode
  readonly onConfirm: () => void
  readonly onCancel: () => void
}

export function ConfirmationDialog({
  open,
  title,
  description,
  confirmLabel,
  cancelLabel = 'Cancel',
  variant = 'primary',
  loading = false,
  error,
  onConfirm,
  onCancel,
}: ConfirmationDialogProps) {
  return (
    <Dialog
      open={open}
      title={title}
      description={description}
      onClose={onCancel}
      closeDisabled={loading}
      actions={
        <>
          <Button
            variant="secondary"
            disabled={loading}
            onClick={onCancel}
          >
            {cancelLabel}
          </Button>

          <Button
            variant={variant}
            loading={loading}
            onClick={onConfirm}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      {error != null && (
        <div className="dp-confirmation-error" role="alert">
          {error}
        </div>
      )}
    </Dialog>
  )
}
