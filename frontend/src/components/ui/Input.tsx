import { useId } from 'react'
import type { ComponentPropsWithRef } from 'react'
import { FormField } from './FormField'

export interface InputProps extends ComponentPropsWithRef<'input'> {
  readonly label: string
  readonly description?: string
  readonly error?: string
}

export function Input({
  id,
  label,
  description,
  error,
  required = false,
  className,
  type = 'text',
  'aria-describedby': describedBy,
  'aria-invalid': invalid,
  ...props
}: InputProps) {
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
      <input
        {...props}
        id={fieldId}
        type={type}
        required={required}
        className={['dp-form-control', className].filter(Boolean).join(' ')}
        aria-invalid={error ? true : invalid}
        aria-describedby={descriptionIds || undefined}
      />
    </FormField>
  )
}
