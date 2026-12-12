import { useEffect, useId, useRef } from 'react'
import type { ReactNode } from 'react'
import { X } from 'lucide-react'
import { IconButton } from '../ui/IconButton'

import '../../styles/requestDrawer.css'

interface RequestDrawerProps {
  open: boolean
  children: ReactNode
  actions: ReactNode
  onClose: () => void
  closeDisabled?: boolean
}

export function RequestDrawer({
  open,
  children,
  actions,
  onClose,
  closeDisabled = false,
}: RequestDrawerProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleId = useId()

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
      className="dp-request-drawer"
      aria-labelledby={titleId}
      onCancel={event => {
        event.preventDefault()

        if (!closeDisabled) {
          onClose()
        }
      }}
    >
      <header className="dp-request-drawer-header">
        <h2 id={titleId}>Check a Request</h2>

        <IconButton
          label="Close request drawer"
          icon={<X size={20} />}
          disabled={closeDisabled}
          onClick={onClose}
        />
      </header>

      <div className="dp-request-drawer-body">
        {children}
      </div>

      <footer className="dp-request-drawer-actions">
        {actions}
      </footer>
    </dialog>
  )
}
