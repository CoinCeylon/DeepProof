import { useId } from 'react'

export interface RadioOption {
  readonly value: string
  readonly label: string
  readonly disabled?: boolean
}

export interface RadioGroupProps {
  readonly name: string
  readonly label: string
  readonly options: readonly RadioOption[]
  readonly value: string
  readonly onChange: (value: string) => void
  readonly description?: string
  readonly error?: string
  readonly required?: boolean
  readonly disabled?: boolean
}

export function RadioGroup({
  name,
  label,
  options,
  value,
  onChange,
  description,
  error,
  required = false,
  disabled = false,
}: RadioGroupProps) {
  const id = useId()

  const descriptionIds = [
    description ? `${id}-description` : undefined,
    error ? `${id}-error` : undefined,
  ].filter(Boolean).join(' ')

  return (
    <fieldset
      className="dp-radio-group"
      disabled={disabled}
      aria-describedby={descriptionIds || undefined}
      aria-invalid={error ? true : undefined}
    >
      <legend className="dp-field-label">
        {label}
        {required && (
          <span className="dp-required" aria-hidden="true"> *</span>
        )}
      </legend>

      {description && (
        <p id={`${id}-description`} className="dp-field-description">
          {description}
        </p>
      )}

      {options.map((option, index) => (
        <label
          key={option.value}
          htmlFor={`${id}-${index}`}
          className="dp-choice-label"
        >
          <input
            id={`${id}-${index}`}
            type="radio"
            name={name}
            value={option.value}
            checked={value === option.value}
            disabled={option.disabled}
            required={required}
            className="dp-choice-control"
            onChange={() => onChange(option.value)}
          />
          <span>{option.label}</span>
        </label>
      ))}

      {error && (
        <p id={`${id}-error`} className="dp-field-error" role="alert">
          {error}
        </p>
      )}
    </fieldset>
  )
}
