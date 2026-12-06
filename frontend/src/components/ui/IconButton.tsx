import type {
  ComponentPropsWithRef,
  ReactNode,
} from 'react'

import { LoaderCircle } from 'lucide-react'

import type {
  ButtonVariant,
  ButtonSize,
} from './Button'

export interface IconButtonProps
  extends Omit<
    ComponentPropsWithRef<'button'>,
    'children' | 'aria-label' | 'aria-busy'
  > {
  readonly label: string
  readonly icon: ReactNode
  readonly variant?: ButtonVariant
  readonly size?: ButtonSize
  readonly loading?: boolean
}

export function IconButton({
  label,
  icon,
  variant = 'ghost',
  size = 'md',
  loading = false,
  disabled = false,
  type = 'button',
  className,
  title,
  ...props
}: IconButtonProps) {
  const accessibleLabel = label.trim()

  if (!accessibleLabel) {
    throw new Error(
      'IconButton requires a non-empty accessible label.',
    )
  }

  const classes = [
    'dp-button',
    'dp-icon-button',
    `dp-button--${variant}`,
    `dp-button--${size}`,
    loading && 'dp-button--loading',
    className,
  ].filter(Boolean).join(' ')

  return (
    <button
      {...props}
      type={type}
      className={classes}
      aria-label={accessibleLabel}
      aria-busy={loading || undefined}
      title={title ?? accessibleLabel}
      disabled={disabled || loading}
    >
      <span
        className="dp-button-icon"
        aria-hidden="true"
      >
        {loading ? (
          <LoaderCircle
            className="dp-button-spinner"
            size={18}
            aria-hidden="true"
          />
        ) : icon}
      </span>
    </button>
  )
}
