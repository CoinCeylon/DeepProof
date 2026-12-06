import { useId } from 'react'
import type { ComponentPropsWithRef } from 'react'
import { FormField } from './FormField'

export interface TextareaProps extends ComponentPropsWithRef<'textarea'> {
  readonly label: string
  readonly description?: string
  readonly error?: string
}

export function Textarea({
  id,
  label,
  description,
  error,
  required = false,
  className,
  rows = 4,
  'aria-describedby': describedBy,
  'aria-invalid': invalid,
  ...props
}: TextareaProps) {
  const generatedId = useId()
  const fieldId = id ?? generatedId

  const descriptionIds = [
    describedBy,
    description ? `${fieldId}-description` : undefined,
    error ? `${fieldId}-error` : undefined,
  ].filter(Boolean).join(' ')

  return (
    <FormField
      id={fieldId}
      label={label}
      required={required}
      {...(description ? { description } : {})}
      {...(error ? { error } : {})}
    >
      <textarea
        {...props}
        id={fieldId}
        rows={rows}
        required={required}
        className={['dp-form-control', 'dp-textarea', className].filter(Boolean).join(' ')}
        aria-invalid={error ? true : invalid}
        aria-describedby={descriptionIds || undefined}
      />
    </FormField>
  )
}
