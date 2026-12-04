import { useState } from 'react'
import { UserRoundX, XCircle } from 'lucide-react'

import {
  RequestActionDialog,
} from './RequestActionDialog'

import type {
  RequestAction,
} from './RequestActionDialog'

import { formatUtcForDisplay } from '../../utils/time'

interface Props {
  requestId: string
  expiresAt: string
  canRequestCorroboration: boolean
  canCancel: boolean
  onAction: (action: RequestAction) => void
}

export function RequestActions({
  requestId,
  expiresAt,
  canRequestCorroboration,
  canCancel,
  onAction,
}: Props) {
  const [action, setAction] =
    useState<RequestAction | null>(null)

  function confirmAction() {
    if (
      action === 'corroborate' &&
      canRequestCorroboration
    ) {
      onAction(action)
    }

    if (action === 'cancel' && canCancel) {
      onAction(action)
    }

    setAction(null)
  }

  return (
    <section className="dp-request-actions">
      <div className="dp-request-action-buttons">
        {canRequestCorroboration && (
          <button
            type="button"
            className="dp-action-corroborate"
            onClick={() => setAction('corroborate')}
          >
            <UserRoundX size={16} />
            Sender Unavailable
          </button>
        )}

        {canCancel && (
          <button
            type="button"
            className="dp-action-cancel"
            onClick={() => setAction('cancel')}
          >
            <XCircle size={16} />
            Cancel Request
          </button>
        )}
      </div>

      <div className="dp-request-expiry-note">
        <p>Expires: {formatUtcForDisplay(expiresAt)}</p>
        <p>
          Receipt availability is determined after
          verification finalisation.
        </p>
      </div>

      <RequestActionDialog
        action={action}
        requestId={requestId}
        onClose={() => setAction(null)}
        onConfirm={confirmAction}
      />
    </section>
  )
}
