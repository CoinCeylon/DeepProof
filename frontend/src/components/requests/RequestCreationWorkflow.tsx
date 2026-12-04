import { useState } from 'react'

import { CreateRequestDrawer } from './CreateRequestDrawer'
import { RequestSubmissionConfirmation } from './RequestSubmissionConfirmation'

import type { CreateRequestInput } from '../../types/request'
import type { RequestValidationConfig } from '../../utils/requestValidation'

interface Option {
  value: string
  label: string
}

export interface RequestCreationOptions {
  circles: readonly Option[]
  sendersByCircle: Readonly<Record<string, readonly Option[]>>
  config: RequestValidationConfig
}

interface Props {
  options: RequestCreationOptions
  onClose: () => void
  onPreviewComplete: () => void
}

export function RequestCreationWorkflow({
  options,
  onClose,
  onPreviewComplete,
}: Props) {
  const [reviewInput, setReviewInput] =
    useState<CreateRequestInput | null>(null)

  const circleLabel = options.circles.find(
    circle => circle.value === reviewInput?.circleId
  )?.label ?? ''

  const senderLabel = (
    options.sendersByCircle[reviewInput?.circleId ?? ''] ?? []
  ).find(
    sender => sender.value === reviewInput?.expectedSenderId
  )?.label ?? ''

  return (
    <>
      <CreateRequestDrawer
        open={reviewInput === null}
        onClose={onClose}
        circles={options.circles}
        sendersByCircle={options.sendersByCircle}
        config={options.config}
        onReview={setReviewInput}
      />

      <RequestSubmissionConfirmation
        input={reviewInput}
        circleLabel={circleLabel}
        senderLabel={senderLabel}
        onBack={() => setReviewInput(null)}
        onConfirm={onPreviewComplete}
        previewOnly={true}
      />
    </>
  )
}
