import { describe, expect, it, vi } from 'vitest'

import {
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react'

import {
  ReceiptPreview,
} from '../../src/mocks/receiptPreview'

import {
  DEMO_RECEIPTS,
  createDemoReceiptJson,
  createDemoResult,
  inspectDemoMetadata,
  verifyDemoReceipt,
} from '../../src/mocks/receiptPreviewFixtures'

import {
  validateReceiptJson,
} from '../../src/components/receipts/receiptInput'

import {
  VerifyReceipt,
} from '../../src/components/receipts/ReceiptScreens'

function fixture(index = 0) {
  const receipt = DEMO_RECEIPTS[index]

  if (!receipt) {
    throw new Error('Demo receipt missing')
  }

  return receipt
}

describe('Receipt JSON safeguards', () => {
  it.each([
    '{"id":1,"id":2}',
    '{"id":1,"\\u0069d":2}',
    '{"nested":{"id":1,"id":2}}',
    '{"items":[{"id":1,"id":2}]}',
    '{"id":1,"nested":{},"id":2}',
  ])('rejects duplicate keys: %s', (raw) => {
    expect(() => validateReceiptJson(raw)).toThrow(
      /duplicate object keys/,
    )
  })

  it.each([
    '{"id":1,"nested":{"id":2}}',
    '{"items":[{"id":1},{"id":2}]}',
    '{"message":"{ not an object }","id":1}',
    '{"message":"escaped \\" quote","id":1}',
  ])('accepts distinct valid keys: %s', (raw) => {
    expect(() => validateReceiptJson(raw)).not.toThrow()
  })

  it('hydrates metadata from initial JSON', () => {
    render(
      <VerifyReceipt
        initialJson={createDemoReceiptJson(fixture())}
        inspectMetadata={inspectDemoMetadata}
        verifyReceipt={verifyDemoReceipt}
      />,
    )

    expect(
      screen.getByLabelText('Cardano network'),
    ).toHaveValue('preprod')

    expect(
      screen.getByLabelText('Cardano network'),
    ).toHaveAttribute('readonly')
  })

  it('restores file input focus after manual reset', () => {
    render(
      <VerifyReceipt
        initialJson={createDemoReceiptJson(fixture())}
        verifyReceipt={verifyDemoReceipt}
      />,
    )

    fireEvent.click(
      screen.getByRole('button', { name: 'Clear' }),
    )

    expect(
      screen.getByLabelText('Choose JSON File'),
    ).toHaveFocus()
  })
})

describe('Controlled receipt fixtures', () => {
  it('marks exported JSON as demo only', () => {
    expect(
      JSON.parse(createDemoReceiptJson(fixture())),
    ).toMatchObject({
      demoOnly: true,
      format: 'deepproof-ui-preview-v1',
    })
  })

  it('preserves independent original outcome', () => {
    const result = createDemoResult(fixture(2))

    expect(result.validity).toBe('valid')
    expect(result.originalOutcome).toBe(
      'not-directly-authorised',
    )
  })

  it('does not claim pending commitment is confirmed', () => {
    const result = createDemoResult(fixture(1))

    expect(result.validity).toBe('unavailable')
    expect(result.originalOutcome).toBe('rejected')
    expect(result.checks.cardanoCommitmentValid).toBe(
      'unavailable',
    )
  })

  it('verifies only an exact controlled fixture', async () => {
    const result = await verifyDemoReceipt(
      {
        originalJson: createDemoReceiptJson(fixture()),
        supplementalMetadata: {},
      },
      new AbortController().signal,
    )

    expect(result.validity).toBe('valid')
  })

  it.each([
    '{"receiptId":"DEMO-RECEIPT-1041"}',
    '{"demoOnly":true}',
    '{"requestId":"DP-1041"}',
  ])('does not verify unknown JSON: %s', async (raw) => {
    const result = await verifyDemoReceipt(
      {
        originalJson: raw,
        supplementalMetadata: {},
      },
      new AbortController().signal,
    )

    expect(result.validity).toBe('unavailable')
    expect(result.originalOutcome).toBe('unavailable')

    expect(
      Object.values(result.checks).every(
        (state) => state === 'unavailable',
      ),
    ).toBe(true)
  })

  it('does not verify altered fixture JSON', async () => {
    const raw = createDemoReceiptJson(fixture()).replace(
      'directly-authorised',
      'rejected',
    )

    const result = await verifyDemoReceipt(
      {
        originalJson: raw,
        supplementalMetadata: {},
      },
      new AbortController().signal,
    )

    expect(result.validity).toBe('unavailable')
  })

  it('does not verify a fixture with added metadata', async () => {
    const result = await verifyDemoReceipt(
      {
        originalJson: createDemoReceiptJson(fixture()),
        supplementalMetadata: {
          transactionHash: 'different',
        },
      },
      new AbortController().signal,
    )

    expect(result.validity).toBe('unavailable')
  })

  it('refuses aborted verification', async () => {
    const controller = new AbortController()
    controller.abort()

    await expect(
      verifyDemoReceipt(
        {
          originalJson: createDemoReceiptJson(fixture()),
          supplementalMetadata: {},
        },
        controller.signal,
      ),
    ).rejects.toThrow()
  })
})

describe('Independent receipt preview', () => {
  it('starts with three receipts', () => {
    render(<ReceiptPreview />)

    expect(
      screen.getByText('Showing 3 receipts'),
    ).toBeInTheDocument()

    expect(
      screen.getByText(/Synthetic receipts and simulated/),
    ).toBeInTheDocument()
  })

  it('opens and closes receipt details', () => {
    render(<ReceiptPreview />)

    fireEvent.click(
      screen.getByRole('button', {
        name: 'View DP-1041',
      }),
    )

    expect(
      screen.getByRole('region', {
        name: 'Selected receipt details',
      }),
    ).toBeInTheDocument()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Close receipt details',
      }),
    )

    expect(
      screen.queryByRole('region', {
        name: 'Selected receipt details',
      }),
    ).not.toBeInTheDocument()
  })

  it('opens verification with selected receipt JSON', async () => {
    render(<ReceiptPreview />)

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Verify DP-1041',
      }),
    )

    const form = screen.getByRole('region', {
      name: 'Verify Receipt',
    })

    expect(
      within(form).getByLabelText(
        'Complete portable receipt JSON',
      ),
    ).toHaveValue(createDemoReceiptJson(fixture()))

    fireEvent.click(
      within(form).getByRole('button', {
        name: 'Verify Receipt',
      }),
    )

    expect(
      await screen.findByRole('region', {
        name: 'Receipt Verification Result',
      }),
    ).toBeInTheDocument()
  })

  it('resets preview to the receipt list', () => {
    render(<ReceiptPreview />)

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Verify DP-1041',
      }),
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Reset preview',
      }),
    )

    expect(
      screen.getByText('Showing 3 receipts'),
    ).toBeInTheDocument()
  })

  it('keeps verification injectable without live calls', () => {
    const verify = vi.fn()

    render(<VerifyReceipt verifyReceipt={verify} />)

    expect(verify).not.toHaveBeenCalled()
  })
})