import type { ComponentPropsWithRef } from 'react'

export type BadgeStatus =
  | 'DIRECTLY_AUTHORISED'
  | 'REJECTED'
  | 'CORROBORATED_NOT_AUTHORISED'
  | 'UNVERIFIED'
  | 'pending'
  | 'cancelled'

const STATUS_PRESENTATION = {
  DIRECTLY_AUTHORISED: {
    label: 'Directly Authorised',
    tone: 'authorised',
  },
  REJECTED: {
    label: 'Rejected',
    tone: 'rejected',
  },
  CORROBORATED_NOT_AUTHORISED: {
    label: 'Not Directly Authorised',
    tone: 'not-authorised',
  },
  UNVERIFIED: {
    label: 'Unverified',
    tone: 'unverified',
  },
  pending: {
    label: 'Awaiting Verification',
    tone: 'pending',
  },
  cancelled: {
    label: 'Cancelled',
    tone: 'cancelled',
  },
} as const satisfies Record<
  BadgeStatus,
  { label: string; tone: string }
>

export interface StatusBadgeProps extends Omit<
  ComponentPropsWithRef<'span'>,
  'children'
> {
  readonly status: BadgeStatus
}

export function StatusBadge({
  status,
  className,
  ...props
}: StatusBadgeProps) {
  const presentation = STATUS_PRESENTATION[status]

  return (
    <span
      {...props}
      className={[
        'dp-status-badge',
        `dp-status-badge--${presentation.tone}`,
        className,
      ].filter(Boolean).join(' ')}
    >
      {presentation.label}
    </span>
  )
}
