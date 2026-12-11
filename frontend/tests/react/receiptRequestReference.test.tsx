import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import {
  MyReceipts,
  type ReceiptListItem,
} from '../../src/components/receipts/ReceiptScreens'

import {
  formatRequestReference,
} from '../../src/utils/requestPresentation'

const requestId =
  'req_76f08e39-bd13-45a9-8ce0-8cac5e3d809d'

const receipt: ReceiptListItem = {
  requestId,
  receiptId: 'receipt-test',
  receiptAvailable: true,
  dateLabel: '10 Dec 2026',
  originalOutcome: 'directly-authorised',
  registration: 'CONFIRMED',
}

function mountReceipt(item = receipt) {
  const onView = vi.fn()
  const onDownload = vi.fn(async () => {})
  const onVerify = vi.fn()

  render(
    <MyReceipts
      receipts={[item]}
      onView={onView}
      onDownload={onDownload}
      onVerify={onVerify}
    />,
  )

  return { onView, onDownload, onVerify }
}

describe('consistent receipt request references', () => {
  it('uses the same reference as the dashboard', () => {
    mountReceipt()

    expect(formatRequestReference(requestId))
      .toBe('REQ-76F08E39')

    expect(
      screen.getByText('REQ-76F08E39').textContent,
    ).toBe(formatRequestReference(requestId))
  })

  it('preserves the complete request ID in the reference', () => {
    mountReceipt()

    const reference = screen.getByText('REQ-76F08E39')

    expect(reference.getAttribute('title'))
      .toBe(requestId)

    expect(reference.getAttribute('aria-label'))
      .toBe(requestId)
  })

  it('passes the original receipt to the view action', () => {
    const { onView } = mountReceipt()

    fireEvent.click(
      screen.getByRole('button', {
        name: `View ${requestId}`,
      }),
    )

    expect(onView).toHaveBeenCalledWith(receipt)
  })

  it('passes the original receipt to the download action', () => {
    const { onDownload } = mountReceipt()

    fireEvent.click(
      screen.getByRole('button', {
        name: `Download ${requestId}`,
      }),
    )

    expect(onDownload).toHaveBeenCalledWith(receipt)
  })

  it('passes the original receipt to the verify action', () => {
    const { onVerify } = mountReceipt()

    fireEvent.click(
      screen.getByRole('button', {
        name: `Verify ${requestId}`,
      }),
    )

    expect(onVerify).toHaveBeenCalledWith(receipt)
  })

  it('preserves references outside the canonical UUID format', () => {
    const custom = {
      ...receipt,
      requestId: 'request-example',
    }

    mountReceipt(custom)

    expect(
      screen.getByText('request-example').textContent,
    ).toBe('request-example')
  })
})