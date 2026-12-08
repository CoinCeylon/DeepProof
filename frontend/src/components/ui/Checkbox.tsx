import { useId } from 'react'
import type { ComponentPropsWithRef } from 'react'

export interface CheckboxProps extends Omit<
  ComponentPropsWithRef<'input'>,
  'type'
> {
  readonly label: string
  readonly description?: string
  readonly error?: string
}

export function Checkbox({
  id,
  label,
  description,
  error,
  className,
  'aria-describedby': describedBy,
  'aria-invalid': invalid,
  ...props
}: CheckboxProps) {
  const generatedId = useId()
  const fieldId = id ?? generatedId

  const descriptionIds = [
    describedBy,
    description ? `${fieldId}-description` : undefined,
    error ? `${fieldId}-error` : undefined,
  ].filter(Boolean).join(' ')

  return (
    <div className="dp-form-field">
      <label className="dp-choice-label" htmlFor={fieldId}>
        <input
          {...props}
          id={fieldId}
          type="checkbox"
          className={['dp-choice-control', className].filter(Boolean).join(' ')}
          aria-invalid={error ? true : invalid}
          aria-describedby={descriptionIds || undefined}
        />
        <span>{label}</span>
      </label>

      {description && (
        <p id={`${fieldId}-description`} className="dp-field-description">
          {description}
        </p>
      )}

      {error && (
        <p id={`${fieldId}-error`} className="dp-field-error" role="alert">
          {error}
        </p>
      )}
    </div>
  )
}
