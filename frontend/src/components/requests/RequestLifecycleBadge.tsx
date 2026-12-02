import type {
  RequestLifecycle,
} from '../../utils/requestPresentation'

import {
  getRequestStatusLabel,
} from '../../utils/requestPresentation'

import '../../styles/requestFeatures.css'

interface RequestLifecycleBadgeProps {
  status: RequestLifecycle
}

export function RequestLifecycleBadge({
  status,
}: RequestLifecycleBadgeProps) {
  return (
    <span
      className={
        `dp-request-status dp-request-status--${status}`
      }
    >
      {getRequestStatusLabel(status)}
    </span>
  )
}
