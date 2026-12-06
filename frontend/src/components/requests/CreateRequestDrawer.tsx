import { useState } from 'react'
import { Lock } from 'lucide-react'

import { Input, Select, Textarea, Button } from '../ui'
import { RequestDrawer } from './RequestDrawer'
import { REQUEST_CHANNELS } from '../../types/common'
import { validateRequestForm } from '../../utils/requestValidation'

import type {
  RequestValidationConfig,
} from '../../utils/requestValidation'

import type {
  RequestFormValues,
  RequestFormErrors,
  CreateRequestInput,
} from '../../types/request'

interface Option {
  value: string
  label: string
}

interface Props {
  open: boolean
  onClose: () => void
  circles: readonly Option[]
  sendersByCircle: Readonly<Record<string, readonly Option[]>>
  config: RequestValidationConfig
  onReview: (input: CreateRequestInput) => void
}

const initialValues: RequestFormValues = {
  circleId: '',
  expectedSenderId: '',
  channel: '',
  requestType: '',
  description: '',
  amount: '',
  currency: '',
  recipientName: '',
  destinationAccount: '',
}

export function CreateRequestDrawer({
  open,
  onClose,
  circles,
  sendersByCircle,
  config,
  onReview,
}: Props) {
  const [values, setValues] = useState(initialValues)
  const [errors, setErrors] = useState<RequestFormErrors>({})

  function update<K extends keyof RequestFormValues>(
    field: K,
    value: RequestFormValues[K],
  ) {
    setValues(previous => ({
      ...previous,
      [field]: value,
      ...(field === 'circleId' ? { expectedSenderId: '' } : {}),
    }))

    setErrors({})
  }

  function review() {
    const result = validateRequestForm(values, config)

    if (!result.valid) {
      setErrors(result.errors)
      return
    }

    const eligible = (sendersByCircle[values.circleId] ?? [])
      .some(sender => sender.value === values.expectedSenderId)

    if (!eligible) {
      setErrors({
        expectedSenderId: 'Select an eligible sender.',
      })
      return
    }

    onReview(result.input)
  }

  const rule = Object.hasOwn(config.requestTypes, values.requestType)
    ? config.requestTypes[values.requestType]
    : undefined

  return (
    <RequestDrawer
      open={open}
      onClose={onClose}
      actions={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={review}>Submit</Button>
        </>
      }
    >
      <div className="dp-create-request-form">
        <p className="dp-drawer-intro">
          Verify a request with the expected sender.
        </p>

        <Select
          label="Trusted Circle"
          placeholder="Select circle"
          options={circles}
          value={values.circleId}
          onChange={e => update('circleId', e.target.value)}
          {...(errors.circleId ? { error: errors.circleId } : {})}
          required
        />

        <Select
          label="Expected Sender"
          placeholder="Select sender"
          options={(sendersByCircle[values.circleId] ?? [])
            .filter(sender => sender.value !== config.requesterId)}
          value={values.expectedSenderId}
          disabled={!values.circleId}
          onChange={e => update('expectedSenderId', e.target.value)}
          {...(errors.expectedSenderId ? { error: errors.expectedSenderId } : {})}
          required
        />

        <div className="dp-drawer-field-grid">
          <Select
            label="Channel"
            placeholder="Select channel"
            options={REQUEST_CHANNELS.map(channel => ({
              value: channel,
              label: channel.charAt(0).toUpperCase() + channel.slice(1),
            }))}
            value={values.channel}
            onChange={e => {
              const channel = REQUEST_CHANNELS.find(
                item => item === e.target.value
              )
              update('channel', channel ?? '')
            }}
            {...(errors.channel ? { error: errors.channel } : {})}
            required
          />

          <Select
            label="Request Type"
            placeholder="Select type"
            options={Object.keys(config.requestTypes).map(type => ({
              value: type,
              label: type.replace(/_/g, ' ').replace(
                /\b\w/g, letter => letter.toUpperCase()
              ),
            }))}
            value={values.requestType}
            onChange={e => update('requestType', e.target.value)}
            {...(errors.requestType ? { error: errors.requestType } : {})}
            required
          />
        </div>

        <Textarea
          label="Original Request"
          placeholder="Describe the request you received..."
          rows={3}
          value={values.description}
          onChange={e => update('description', e.target.value)}
          {...(errors.description ? { error: errors.description } : {})}
          required
        />

        <span className="dp-drawer-character-count">
          {Array.from(values.description).length} / 280
        </span>

        {rule?.requiresAmount && (
          <div className="dp-drawer-financial">
            <h3>Financial Details</h3>

            <div className="dp-drawer-field-grid">
              <Input
                label="Amount"
                inputMode="decimal"
                placeholder="0.00"
                value={values.amount}
                onChange={e => update('amount', e.target.value)}
                {...(errors.amount ? { error: errors.amount } : {})}
                required
              />

              <Select
                label="Currency"
                placeholder="Currency"
                options={config.supportedCurrencies.map(currency => ({
                  value: currency,
                  label: currency,
                }))}
                value={values.currency}
                onChange={e => update('currency', e.target.value)}
                {...(errors.currency ? { error: errors.currency } : {})}
                required
              />
            </div>

            <Input
              label="Recipient Name"
              value={values.recipientName}
              onChange={e => update('recipientName', e.target.value)}
              {...(errors.recipientName ? { error: errors.recipientName } : {})}
              required={rule.requiresRecipient}
            />

            <Input
              label="Payment Identifier"
              value={values.destinationAccount}
              onChange={e => update('destinationAccount', e.target.value)}
              {...(errors.destinationAccount ? { error: errors.destinationAccount } : {})}
              required={rule.requiresDestination}
            />
          </div>
        )}

        <div className="dp-drawer-lock-notice">
          <Lock size={15} aria-hidden="true" />
          <span>
            Request details cannot be edited after submission.
          </span>
        </div>
      </div>
    </RequestDrawer>
  )
}
