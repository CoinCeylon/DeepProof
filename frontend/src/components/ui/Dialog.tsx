import {
  useEffect,
  useId,
  useRef,
} from 'react'

import type { ReactNode } from 'react'

import { X } from 'lucide-react'
import { IconButton } from './IconButton'

export interface DialogProps {
  readonly open: boolean
  readonly title: string
  readonly description?: string
  readonly children: ReactNode
  readonly actions?: ReactNode
  readonly onClose: () => void
  readonly closeDisabled?: boolean
}

export function Dialog({
  open,
  title,
  description,
  children,
  actions,
  onClose,
  closeDisabled = false,
}: DialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  const descriptionId = useId()

  useEffect(() => {
    const dialog = dialogRef.current

    if (!dialog) return

    if (open && !dialog.open) {
      dialog.showModal()
    } else if (!open && dialog.open) {
      dialog.close()
    }
  }, [open])

  return (
    <dialog
      ref={dialogRef}
      className="dp-dialog"
      aria-labelledby={titleId}
      aria-describedby={description ? descriptionId : undefined}
      onCancel={(event) => {
        event.preventDefault()

        if (!closeDisabled) {
          onClose()
        }
      }}
    >
      <div className="dp-dialog-header">
        <h2 id={titleId}>{title}</h2>

        <IconButton
          label="Close dialog"
          icon={<X size={20} />}
          disabled={closeDisabled}
          onClick={onClose}
        />
      </div>

      {description && (
        <p id={descriptionId} className="dp-dialog-description">
          {description}
        </p>
      )}

      <div className="dp-dialog-body">
        {children}
      </div>

      {actions != null && (
        <div className="dp-dialog-actions">
          {actions}
        </div>
      )}
    </dialog>
  )
}
