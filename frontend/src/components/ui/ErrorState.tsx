import { AlertCircle } from 'lucide-react'
import { Button } from './Button'

export interface ErrorStateProps {
  readonly title?: string
  readonly description?: string
  readonly onRetry?: () => void
  readonly retryLabel?: string
  readonly retrying?: boolean
}

export function ErrorState({
  title = 'Something went wrong',
  description = 'Please try again.',
  onRetry,
  retryLabel = 'Try Again',
  retrying = false,
}: ErrorStateProps) {
  return (
    <div className="dp-state dp-state--error">
      <span className="dp-state-icon" aria-hidden="true">
        <AlertCircle size={28} />
      </span>

      <div role="alert">
        <h2 className="dp-state-title">{title}</h2>
        <p className="dp-state-description">
          {description}
        </p>
      </div>

      {onRetry && (
        <div className="dp-state-action">
          <Button
            variant="secondary"
            loading={retrying}
            onClick={onRetry}
          >
            {retryLabel}
          </Button>
        </div>
      )}
    </div>
  )
}
