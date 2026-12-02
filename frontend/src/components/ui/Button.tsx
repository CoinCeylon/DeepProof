import type {
  ComponentPropsWithRef,
  ReactNode,
} from 'react'

import { LoaderCircle } from 'lucide-react'

export type ButtonVariant =
  | 'primary'
  | 'secondary'
  | 'danger'
  | 'ghost'

export type ButtonSize =
  | 'sm'
  | 'md'
  | 'lg'

export interface ButtonProps
  extends Omit<
    ComponentPropsWithRef<'button'>,
    'children' | 'aria-busy'
  > {
  readonly children: ReactNode
  readonly variant?: ButtonVariant
  readonly size?: ButtonSize
  readonly loading?: boolean
  readonly loadingText?: string
  readonly fullWidth?: boolean
  readonly leadingIcon?: ReactNode
  readonly trailingIcon?: ReactNode
}

export function Button({
  children,
  variant = 'primary',
  size = 'md',
  loading = false,
  loadingText,
  fullWidth = false,
  leadingIcon,
  trailingIcon,
  disabled = false,
  type = 'button',
  className,
  ...props
}: ButtonProps) {
  const classes = [
    'dp-button',
    `dp-button--${variant}`,
    `dp-button--${size}`,
    fullWidth && 'dp-button--full-width',
    loading && 'dp-button--loading',
    className,
  ].filter(Boolean).join(' ')

  return (
    <button
      {...props}
      type={type}
      className={classes}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
    >
      {loading ? (
        <LoaderCircle
          className="dp-button-spinner"
          size={18}
          aria-hidden="true"
        />
      ) : leadingIcon != null ? (
        <span
          className="dp-button-icon"
          aria-hidden="true"
        >
          {leadingIcon}
        </span>
      ) : null}

      <span className="dp-button-label">
        {loading
          ? loadingText ?? children
          : children}
      </span>

      {!loading && trailingIcon != null && (
        <span
          className="dp-button-icon"
          aria-hidden="true"
        >
          {trailingIcon}
        </span>
      )}
    </button>
  )
}
