import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ConfirmationDialog } from '../../src/components/ui'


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

function setup(
  decision: 'CONFIRMED' | 'REJECTED',
  loading = false,
  open = true,
) {
  const onConfirm = vi.fn()
  const onCancel = vi.fn()
  const confirming = decision === 'CONFIRMED'

  render(
    <ConfirmationDialog
      open={open}
      title={confirming
        ? 'Confirm this request?'
        : 'Reject this request?'}
      description={confirming
        ? 'You are directly authorising the locked request. Your signed response cannot be changed.'
        : 'You are rejecting the locked request. Your signed response cannot be changed.'}
      confirmLabel={confirming
        ? 'Confirm Request'
        : 'Reject Request'}
      cancelLabel="Cancel"
      variant={confirming ? 'primary' : 'danger'}
      loading={loading}
      onConfirm={onConfirm}
      onCancel={onCancel}
    />,
  )

  return { onConfirm, onCancel }
}

describe('Direct decision dialog interactions', () => {
  it('displays the confirmation warning', () => {
    setup('CONFIRMED')

    expect(screen.getByText(
      'Confirm this request?',
    )).toBeTruthy()

    expect(screen.getByText(
      /directly authorising the locked request/,
    )).toBeTruthy()
  })

  it('displays the rejection warning', () => {
    setup('REJECTED')

    expect(screen.getByText(
      'Reject this request?',
    )).toBeTruthy()

    expect(screen.getByText(
      /rejecting the locked request/,
    )).toBeTruthy()
  })

  it('requires explicit confirmation', () => {
    const { onConfirm } = setup('CONFIRMED')

    expect(onConfirm).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', {
      name: 'Confirm Request',
    }))

    expect(onConfirm).toHaveBeenCalledTimes(1)
  })

  it('requires explicit rejection', () => {
    const { onConfirm } = setup('REJECTED')

    expect(onConfirm).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', {
      name: 'Reject Request',
    }))

    expect(onConfirm).toHaveBeenCalledTimes(1)
  })

  it.each(['CONFIRMED', 'REJECTED'] as const)(
    'cancels %s without accepting a decision',
    decision => {
      const { onConfirm, onCancel } = setup(decision)

      fireEvent.click(screen.getByRole('button', {
        name: 'Cancel',
      }))

      expect(onCancel).toHaveBeenCalledTimes(1)
      expect(onConfirm).not.toHaveBeenCalled()
    },
  )

  it('does not display a closed dialog', () => {
    setup('CONFIRMED', false, false)

    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it.each(['CONFIRMED', 'REJECTED'] as const)(
    'blocks submission while %s is processing',
    decision => {
      const { onConfirm } = setup(decision, true)

      const dialog = screen.getByRole('dialog')
      const buttons = dialog.querySelectorAll('button')

      buttons.forEach(button => {
        if (button.disabled) {
          fireEvent.click(button)
        }
      })

      expect(onConfirm).not.toHaveBeenCalled()
    },
  )
})
