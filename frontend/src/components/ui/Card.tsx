import type {
  ComponentPropsWithRef,
} from 'react'

export type CardVariant =
  | 'default'
  | 'elevated'
  | 'subtle'

export type CardPadding =
  | 'none'
  | 'sm'
  | 'md'
  | 'lg'

export interface CardProps
  extends ComponentPropsWithRef<'div'> {
  readonly variant?: CardVariant
  readonly padding?: CardPadding
}

export function Card({
  children,
  variant = 'default',
  padding = 'md',
  className,
  ...props
}: CardProps) {
  const classes = [
    'dp-card',
    `dp-card--${variant}`,
    `dp-card--padding-${padding}`,
    className,
  ].filter(Boolean).join(' ')

  return (
    <div
      {...props}
      className={classes}
    >
      {children}
    </div>
  )
}
