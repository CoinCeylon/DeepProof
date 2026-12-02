import { Spinner } from './Spinner'

export interface LoadingStateProps {
  readonly message?: string
  readonly description?: string
}

export function LoadingState({
  message = 'Loading...',
  description,
}: LoadingStateProps) {
  return (
    <div className="dp-state" role="status">
      <Spinner size="lg" decorative />

      <p className="dp-state-title">{message}</p>

      {description && (
        <p className="dp-state-description">
          {description}
        </p>
      )}
    </div>
  )
}
