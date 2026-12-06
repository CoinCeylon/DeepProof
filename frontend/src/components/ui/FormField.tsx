import type { ReactNode } from 'react'

export interface FormFieldProps {
  readonly id: string
  readonly label: string
  readonly description?: string
  readonly error?: string
  readonly required?: boolean
  readonly children: ReactNode
}

export function FormField({
  id,
  label,
  description,
  error,
  required = false,
  children,
}: FormFieldProps) {
  return (
    <div className="dp-form-field">
      <label className="dp-field-label" htmlFor={id}>
        {label}
        {required && (
          <span className="dp-required" aria-hidden="true"> *</span>
        )}
      </label>

      {description && (
        <p id={`${id}-description`} className="dp-field-description">
          {description}
        </p>
      )}

      {children}

      {error && (
        <p id={`${id}-error`} className="dp-field-error" role="alert">
          {error}
        </p>
      )}
    </div>
  )
}
