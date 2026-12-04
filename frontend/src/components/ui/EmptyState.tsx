import type { ReactNode } from 'react'
import { Inbox } from 'lucide-react'

export interface EmptyStateProps {
  readonly title: string
  readonly description?: string
  readonly icon?: ReactNode
  readonly action?: ReactNode
}

export function EmptyState({
  title,
  description,
  icon,
  action,
}: EmptyStateProps) {
  return (
    <div className="dp-state">
      <span className="dp-state-icon" aria-hidden="true">
        {icon ?? <Inbox size={28} />}
      </span>

      <h2 className="dp-state-title">{title}</h2>

      {description && (
        <p className="dp-state-description">
          {description}
        </p>
      )}

      {action != null && (
        <div className="dp-state-action">{action}</div>
      )}
    </div>
  )
}
