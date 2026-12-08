import {
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

import {
  SenderReviewPage,
  type SenderReviewPresentation,
  type SenderDecision,
} from '../../src/pages/SenderReviewPage'

Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
  configurable: true,
  writable: true,
  value: function (this: HTMLDialogElement) {
    this.setAttribute('open', '')
  },
})

Object.defineProperty(HTMLDialogElement.prototype, 'close', {
  configurable: true,
  writable: true,
  value: function (this: HTMLDialogElement) {
    this.removeAttribute('open')
  },
})

const presentation: SenderReviewPresentation = {
  requestId: 'req_12345678-1234-4234-8234-123456789abc',
  challengeId: 'ch_87654321-4321-4321-8321-cba987654321',
  requesterName: 'Requester: requester-1',
  expectedSenderName: 'Expected sender: sender-1',
  requestType: 'Money transfer',
  channel: 'Text',
  amount: 'LKR 4,850.00',
  destination: 'Example recipient',
  description: 'Example locked request',
  deviceName: 'Device ID: device-1',
  deviceRequirement: 'The backend validates device eligibility.',
  timeRemaining: '05:00',
  expiresAt: 'Estimated expiry',
  canRespond: true,
  state: 'ready',
}

function setup(
  overrides: Partial<SenderReviewPresentation> = {},
) {
  const onSubmitDecision =
    vi.fn<(decision: SenderDecision) => Promise<void>>(
      async () => {},
    )

  const onCheckStatus = vi.fn()

  const view = render(
    <MemoryRouter>
      <SenderReviewPage
        presentation={{ ...presentation, ...overrides }}
        preview={false}
        onSubmitDecision={onSubmitDecision}
        onCheckStatus={onCheckStatus}
      />
    </MemoryRouter>,
  )

  return { ...view, onSubmitDecision, onCheckStatus }
}

describe('Consolidated sender review production interactions', () => {
  it('enables eligible production response actions', () => {
    setup()

    expect(
      screen.getByRole('button', { name: 'Confirm' }),
    ).toBeEnabled()

    expect(
      screen.getByRole('button', { name: 'Reject' }),
    ).toBeEnabled()
  })

  it('submits CONFIRMED only after explicit confirmation', async () => {
    const { onSubmitDecision } = setup()

    fireEvent.click(
      screen.getByRole('button', { name: 'Confirm' }),
    )

    expect(onSubmitDecision).not.toHaveBeenCalled()

    fireEvent.click(
      screen.getByRole('button', { name: 'Confirm Request' }),
    )

    await waitFor(() => {
      expect(onSubmitDecision).toHaveBeenCalledTimes(1)
      expect(onSubmitDecision).toHaveBeenCalledWith('CONFIRMED')
    })

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })

  it('submits REJECTED only after explicit rejection', async () => {
    const { onSubmitDecision } = setup()

    fireEvent.click(
      screen.getByRole('button', { name: 'Reject' }),
    )

    expect(onSubmitDecision).not.toHaveBeenCalled()

    fireEvent.click(
      screen.getByRole('button', { name: 'Reject Request' }),
    )

    await waitFor(() => {
      expect(onSubmitDecision).toHaveBeenCalledTimes(1)
      expect(onSubmitDecision).toHaveBeenCalledWith('REJECTED')
    })

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })

  it('cancels confirmation without submitting', () => {
    const { onSubmitDecision } = setup()

    fireEvent.click(
      screen.getByRole('button', { name: 'Confirm' }),
    )

    fireEvent.click(
      screen.getByRole('button', { name: 'Cancel' }),
    )

    expect(onSubmitDecision).not.toHaveBeenCalled()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('cancels rejection without submitting', () => {
    const { onSubmitDecision } = setup()

    fireEvent.click(
      screen.getByRole('button', { name: 'Reject' }),
    )

    fireEvent.click(
      screen.getByRole('button', { name: 'Cancel' }),
    )

    expect(onSubmitDecision).not.toHaveBeenCalled()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('disables actions for an ineligible sender', () => {
    const { onSubmitDecision } = setup({
      canRespond: false,
    })

    expect(
      screen.getByRole('button', { name: 'Confirm' }),
    ).toBeDisabled()

    expect(
      screen.getByRole('button', { name: 'Reject' }),
    ).toBeDisabled()

    expect(onSubmitDecision).not.toHaveBeenCalled()
  })
})
describe('Sender review processing state', () => {
  it('keeps the decision dialog open during processing', async () => {
    let finishSubmission!: () => void

    const onSubmitDecision =
      vi.fn<(decision: SenderDecision) => Promise<void>>(
        () => new Promise<void>((resolve) => {
          finishSubmission = resolve
        }),
      )

    function renderPage(
      data: SenderReviewPresentation,
    ) {
      return (
        <MemoryRouter>
          <SenderReviewPage
            presentation={data}
            preview={false}
            onSubmitDecision={onSubmitDecision}
          />
        </MemoryRouter>
      )
    }

    const view = render(renderPage(presentation))

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Confirm',
      }),
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Confirm Request',
      }),
    )

    expect(onSubmitDecision).toHaveBeenCalledTimes(1)

    view.rerender(
      renderPage({
        ...presentation,
        state: 'processing',
        canRespond: false,
      }),
    )

    expect(screen.getByRole('dialog')).toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: 'Cancel',
      }),
    ).toBeDisabled()

    expect(
      screen.queryByRole('button', {
        name: 'Confirm',
      }),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: 'Reject',
      }),
    ).not.toBeInTheDocument()

    finishSubmission()

    await waitFor(() => {
      expect(
        screen.queryByRole('dialog'),
      ).not.toBeInTheDocument()
    })

    expect(onSubmitDecision).toHaveBeenCalledTimes(1)
  })
})
describe('Sender review authoritative response handling', () => {
  it('requests status reconciliation after a submission failure', async () => {
    const { onSubmitDecision, onCheckStatus } = setup()

    onSubmitDecision.mockRejectedValueOnce(
      new Error('Simulated submission failure'),
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Confirm',
      }),
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Confirm Request',
      }),
    )

    await waitFor(() => {
      expect(onSubmitDecision).toHaveBeenCalledTimes(1)
      expect(onCheckStatus).toHaveBeenCalledTimes(1)
    })

    await waitFor(() => {
      expect(
        screen.queryByRole('dialog'),
      ).not.toBeInTheDocument()
    })

    expect(
      document.querySelector('.sender-local-result'),
    ).not.toBeInTheDocument()
  })

  it('does not generate a local preview result in production', async () => {
    const { onSubmitDecision } = setup()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Confirm',
      }),
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Confirm Request',
      }),
    )

    await waitFor(() => {
      expect(onSubmitDecision).toHaveBeenCalledTimes(1)

      expect(
        screen.queryByRole('dialog'),
      ).not.toBeInTheDocument()
    })

    expect(
      document.querySelector('.sender-local-result'),
    ).not.toBeInTheDocument()
  })
})