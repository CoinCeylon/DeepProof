import { useId } from 'react'
import type { ComponentPropsWithRef } from 'react'
import { FormField } from './FormField'

export interface SelectOption {
  readonly value: string
  readonly label: string
  readonly disabled?: boolean
}

export interface SelectProps extends Omit<
  ComponentPropsWithRef<'select'>,
  'children'
> {
  readonly label: string
  readonly description?: string
  readonly error?: string
  readonly placeholder?: string
  readonly options: readonly SelectOption[]
}

export function Select({
  id,
  label,
  description,
  error,
  placeholder,
  options,
  required = false,
  className,
  'aria-describedby': describedBy,
  'aria-invalid': invalid,
  ...props
}: SelectProps) {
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
      <select
        {...props}
        id={fieldId}
        required={required}
        className={['dp-form-control', 'dp-select', className].filter(Boolean).join(' ')}
        aria-invalid={error ? true : invalid}
        aria-describedby={descriptionIds || undefined}
      >
        {placeholder && (
          <option value="" disabled>{placeholder}</option>
        )}
        {options.map((option) => (
          <option
            key={option.value}
            value={option.value}
            disabled={option.disabled}
          >
            {option.label}
          </option>
        ))}
      </select>
    </FormField>
  )
}
