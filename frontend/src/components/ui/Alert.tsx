import type { ComponentPropsWithRef, ReactNode } from 'react'

import {
  CheckCircle,
  AlertCircle,
  AlertTriangle,
  Info,
} from 'lucide-react'

export type AlertVariant =
  | 'success'
  | 'error'
  | 'warning'
  | 'info'

const ALERT_ICONS = {
  success: CheckCircle,
  error: AlertCircle,
  warning: AlertTriangle,
  info: Info,
} as const

export interface AlertProps extends Omit<
  ComponentPropsWithRef<'div'>,
  'title' | 'children'
> {
  readonly variant?: AlertVariant
  readonly title?: string
  readonly children: ReactNode
}

export function Alert({
  variant = 'info',
  title,
  children,
  className,
  role,
  ...props
}: AlertProps) {
  const Icon = ALERT_ICONS[variant]

  return (
    <div
      {...props}
      role={role ?? (variant === 'error' ? 'alert' : 'status')}
      className={[
        'dp-alert',
        `dp-alert--${variant}`,
        className,
      ].filter(Boolean).join(' ')}
    >
      <Icon size={20} aria-hidden="true" />

      <div className="dp-alert-content">
        {title && (
          <strong className="dp-alert-title">{title}</strong>
        )}

        <div>{children}</div>
      </div>
    </div>
  )
}
