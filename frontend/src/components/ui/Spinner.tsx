import { LoaderCircle } from 'lucide-react'

export type SpinnerSize = 'sm' | 'md' | 'lg'

export interface SpinnerProps {
  readonly size?: SpinnerSize
  readonly label?: string
  readonly decorative?: boolean
}

const SIZES = {
  sm: 16,
  md: 24,
  lg: 36,
} as const

export function Spinner({
  size = 'md',
  label = 'Loading',
  decorative = false,
}: SpinnerProps) {
  return (
    <span
      className="dp-spinner"
      role={decorative ? undefined : 'status'}
      aria-label={decorative ? undefined : label}
      aria-hidden={decorative || undefined}
    >
      <LoaderCircle
        size={SIZES[size]}
        aria-hidden="true"
      />
    </span>
  )
}
