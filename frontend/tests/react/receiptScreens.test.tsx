import { describe, expect, it, vi } from 'vitest'

import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'

import {
  MyReceipts,
  ReceiptTabs,
  VerifyReceipt,
} from '../../src/components/receipts/ReceiptScreens'

import type {
  ReceiptListItem,
} from '../../src/components/receipts/ReceiptScreens'

import type {
  ReceiptResultPresentation,
} from '../../src/components/receipts/ReceiptVerificationResult'

import {
  prepareReceiptInput,
  validateReceiptJson,
  validateReceiptFile,
  MAX_RECEIPT_BYTES,
} from '../../src/components/receipts/receiptInput'

import {
  createUnavailableReceiptChecks,
} from '../../src/components/receipts/receiptVerification'

const raw = '{ "demoReceipt": "DP-1041" }'

const result: ReceiptResultPresentation = {
  requestId: 'DP-1041',
  validity: 'unavailable',
  originalOutcome: 'rejected',
  currentTrust: 'unavailable',
  checks: createUnavailableReceiptChecks(),
  metadata: {},
}

const receipts: ReceiptListItem[] = [
  {
    receiptId: 'demo-1',
    requestId: 'DP-1041',
    dateLabel: 'Today 10:15',
    originalOutcome: 'directly-authorised',
    registration: 'CONFIRMED',
  },
  {
    receiptId: 'demo-2',
    requestId: 'DP-1040',
    dateLabel: 'Yesterday',
    originalOutcome: 'rejected',
    registration: 'PENDING',
  },
  {
    receiptId: 'demo-3',
    requestId: 'DP-1038',
    dateLabel: 'Yesterday',
    originalOutcome: 'not-directly-authorised',
    registration: 'CONFIRMED',
  },
]

function manualEntry(value = raw) {
  fireEvent.click(
    screen.getByRole('button', {
      name: 'Enter receipt manually',
    }),
  )

  fireEvent.change(
    screen.getByLabelText('Complete portable receipt JSON'),
    { target: { value } },
  )
}

function submit() {
  fireEvent.click(
    screen.getByRole('button', {
      name: 'Verify Receipt',
    }),
  )
}

describe('Receipt input preservation', () => {
  it.each([
    '',
    ' ',
    '{',
    'null',
    '[]',
    '"receipt"',
    '42',
    '{}',
  ])('refuses invalid input %s', (value) => {
    expect(() => validateReceiptJson(value)).toThrow()
  })

  it('preserves the original JSON text exactly', () => {
    expect(
      prepareReceiptInput(raw, {}).originalJson,
    ).toBe(raw)
  })

  it('refuses oversized JSON', () => {
    expect(() =>
      validateReceiptJson(
        JSON.stringify({
          data: 'a'.repeat(MAX_RECEIPT_BYTES),
        }),
      ),
    ).toThrow(/1 MB/)
  })

  it('refuses a non-JSON file', () => {
    expect(() =>
      validateReceiptFile(
        new File([raw], 'receipt.txt'),
      ),
    ).toThrow(/JSON/)
  })

  it('refuses an empty JSON file', () => {
    expect(() =>
      validateReceiptFile(
        new File([], 'receipt.json'),
      ),
    ).toThrow(/empty/)
  })

  it('refuses uninspectable supplemental metadata', () => {
    expect(() =>
      prepareReceiptInput(raw, { network: 'preprod' }),
    ).toThrow(/schema/)
  })

  it('refuses conflicting metadata', () => {
    expect(() =>
      prepareReceiptInput(
        raw,
        { network: 'mainnet' },
        () => ({ network: 'preprod' }),
      ),
    ).toThrow(/Conflicting/)
  })

  it('does not duplicate included metadata', () => {
    expect(
      prepareReceiptInput(
        raw,
        { network: 'preprod' },
        () => ({ network: 'preprod' }),
      ).supplementalMetadata,
    ).toEqual({})
  })

  it('forwards only missing supplemental metadata', () => {
    expect(
      prepareReceiptInput(
        raw,
        { network: 'preprod', metadataLabel: '2026' },
        () => ({ network: 'preprod' }),
      ).supplementalMetadata,
    ).toEqual({ metadataLabel: '2026' })
  })

  it('does not invent missing metadata', () => {
    expect(
      prepareReceiptInput(raw, {}).supplementalMetadata,
    ).toEqual({})
  })
})

describe('My Receipts', () => {
  function renderList(
    items: ReceiptListItem[] = receipts,
  ) {
    const onView = vi.fn()
    const onDownload = vi.fn()
    const onVerify = vi.fn()

    render(
      <MyReceipts
        receipts={items}
        onView={onView}
        onDownload={onDownload}
        onVerify={onVerify}
      />,
    )

    return { onView, onDownload, onVerify }
  }

  it('renders the three original outcomes', () => {
    renderList()

    expect(
      screen.getByText('Directly Authorised'),
    ).toBeInTheDocument()

    expect(
      screen.getByText('Rejected'),
    ).toBeInTheDocument()

    expect(
      screen.getByText('Not Directly Authorised'),
    ).toBeInTheDocument()
  })

  it('renders five table columns', () => {
    renderList()

    expect(
      screen.getAllByRole('columnheader'),
    ).toHaveLength(5)
  })

  it('renders the receipt count', () => {
    renderList()

    expect(
      screen.getByText('Showing 3 receipts'),
    ).toBeInTheDocument()
  })

  it('renders an empty state', () => {
    renderList([])

    expect(
      screen.getByText('No receipts available.'),
    ).toBeInTheDocument()
  })

  it('delegates view to the parent', () => {
    const { onView } = renderList()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'View DP-1041',
      }),
    )

    expect(onView).toHaveBeenCalledWith(receipts[0])
  })

  it('delegates verification of a rejected receipt', () => {
    const { onVerify } = renderList()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Verify DP-1040',
      }),
    )

    expect(onVerify).toHaveBeenCalledWith(receipts[1])
  })

  it('delegates download', async () => {
    const { onDownload } = renderList()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Download DP-1038',
      }),
    )

    await waitFor(() => {
      expect(onDownload).toHaveBeenCalledWith(receipts[2])
    })
  })

  it('reports download failure', async () => {
    render(
      <MyReceipts
        receipts={receipts}
        onView={vi.fn()}
        onVerify={vi.fn()}
        onDownload={vi.fn().mockRejectedValue(
          new Error('Network error'),
        )}
      />,
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Download DP-1041',
      }),
    )

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent('Receipt download failed')
  })

  it('does not render stale rows while loading', () => {
    render(
      <MyReceipts
        receipts={receipts}
        loading
        onView={vi.fn()}
        onDownload={vi.fn()}
        onVerify={vi.fn()}
      />,
    )

    expect(
      screen.queryByRole('table'),
    ).not.toBeInTheDocument()

    expect(screen.getByRole('status')).toBeInTheDocument()
  })

  it('renders navigation without owning the router', () => {
    const onChange = vi.fn()

    render(
      <ReceiptTabs active="list" onChange={onChange} />,
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Verify Receipt',
      }),
    )

    expect(onChange).toHaveBeenCalledWith('verify')
  })
})

describe('Verify Receipt workflow', () => {
  it('starts with JSON file upload', () => {
    render(
      <VerifyReceipt verifyReceipt={vi.fn()} />,
    )

    expect(
      screen.getByLabelText('Choose JSON File'),
    ).toBeInTheDocument()
  })

  it('refuses empty input without calling verification', () => {
    const verifyReceipt = vi.fn()

    render(
      <VerifyReceipt verifyReceipt={verifyReceipt} />,
    )

    submit()

    expect(screen.getByRole('alert')).toBeInTheDocument()
    expect(verifyReceipt).not.toHaveBeenCalled()
  })

  it('refuses malformed manual JSON', () => {
    const verifyReceipt = vi.fn()

    render(
      <VerifyReceipt verifyReceipt={verifyReceipt} />,
    )

    manualEntry('{')
    submit()

    expect(screen.getByRole('alert')).toHaveTextContent(
      'malformed',
    )

    expect(verifyReceipt).not.toHaveBeenCalled()
  })

  it('forwards original manual JSON unchanged', async () => {
    const verifyReceipt = vi.fn().mockResolvedValue(result)

    render(
      <VerifyReceipt verifyReceipt={verifyReceipt} />,
    )

    manualEntry()
    submit()

    await screen.findByRole('region', {
      name: 'Receipt Verification Result',
    })

    expect(verifyReceipt).toHaveBeenCalledWith(
      {
        originalJson: raw,
        supplementalMetadata: {},
      },
      expect.any(AbortSignal),
    )
  })

  it('loads an uploaded JSON file', async () => {
    const verifyReceipt = vi.fn().mockResolvedValue(result)

    render(
      <VerifyReceipt verifyReceipt={verifyReceipt} />,
    )

    fireEvent.change(
      screen.getByLabelText('Choose JSON File'),
      {
        target: {
          files: [new File([raw], 'receipt.json')],
        },
      },
    )

    await screen.findByText('receipt.json')
    submit()

    await screen.findByRole('region', {
      name: 'Receipt Verification Result',
    })

    expect(verifyReceipt).toHaveBeenCalledWith(
      {
        originalJson: raw,
        supplementalMetadata: {},
      },
      expect.any(AbortSignal),
    )
  })

  it('loads a dropped JSON file', async () => {
    render(
      <VerifyReceipt verifyReceipt={vi.fn()} />,
    )

    const zone = screen.getByText(
      'Drag and drop a JSON file or browse',
    ).parentElement

    if (!zone) {
      throw new Error('Drop zone missing')
    }

    fireEvent.drop(zone, {
      dataTransfer: {
        files: [new File([raw], 'dropped.json')],
      },
    })

    expect(
      await screen.findByText('dropped.json'),
    ).toBeInTheDocument()
  })

  it('refuses multiple dropped files', () => {
    render(
      <VerifyReceipt verifyReceipt={vi.fn()} />,
    )

    const zone = screen.getByText(
      'Drag and drop a JSON file or browse',
    ).parentElement

    if (!zone) {
      throw new Error('Drop zone missing')
    }

    fireEvent.drop(zone, {
      dataTransfer: {
        files: [
          new File([raw], 'one.json'),
          new File([raw], 'two.json'),
        ],
      },
    })

    expect(screen.getByRole('alert')).toHaveTextContent(
      'exactly one',
    )
  })

  it('protects included metadata from editing', () => {
    render(
      <VerifyReceipt
        verifyReceipt={vi.fn()}
        inspectMetadata={() => ({ network: 'preprod' })}
      />,
    )

    manualEntry()

    expect(
      screen.getByLabelText('Cardano network'),
    ).toHaveValue('preprod')

    expect(
      screen.getByLabelText('Cardano network'),
    ).toHaveAttribute('readonly')
  })

  it('forwards manually supplied missing metadata', async () => {
    const verifyReceipt = vi.fn().mockResolvedValue(result)

    render(
      <VerifyReceipt
        verifyReceipt={verifyReceipt}
        inspectMetadata={() => ({ network: 'preprod' })}
      />,
    )

    manualEntry()

    fireEvent.change(
      screen.getByLabelText('Metadata label'),
      { target: { value: '2026' } },
    )

    submit()

    await screen.findByRole('region', {
      name: 'Receipt Verification Result',
    })

    expect(verifyReceipt).toHaveBeenCalledWith(
      {
        originalJson: raw,
        supplementalMetadata: { metadataLabel: '2026' },
      },
      expect.any(AbortSignal),
    )
  })

  it('does not enable unconfigured metadata entry', () => {
    render(
      <VerifyReceipt verifyReceipt={vi.fn()} />,
    )

    manualEntry()

    expect(
      screen.queryByLabelText('Cardano network'),
    ).not.toBeInTheDocument()
  })

  it('reports verification failure without inventing a result', async () => {
    render(
      <VerifyReceipt
        verifyReceipt={vi.fn().mockRejectedValue(
          new Error('Unavailable'),
        )}
      />,
    )

    manualEntry()
    submit()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent('No verification result is available')

    expect(
      screen.queryByRole('region', {
        name: 'Receipt Verification Result',
      }),
    ).not.toBeInTheDocument()
  })

  it('blocks duplicate verification submissions', async () => {
    const verifyReceipt = vi.fn(
      () => new Promise<ReceiptResultPresentation>(() => {}),
    )

    render(
      <VerifyReceipt verifyReceipt={verifyReceipt} />,
    )

    manualEntry()
    submit()

    const button = screen.getByRole('button', {
      name: 'Verifying...',
    })

    expect(button).toBeDisabled()
    fireEvent.click(button)

    expect(verifyReceipt).toHaveBeenCalledTimes(1)
  })

  it('aborts verification when cleared', () => {
    const verifyReceipt = vi.fn(
      (
        input: unknown,
        signal: AbortSignal,
      ) => {
        expect(input).toEqual({
          originalJson: raw,
          supplementalMetadata: {},
        })

        expect(signal.aborted).toBe(false)

        return new Promise<ReceiptResultPresentation>(() => {})
      },
    )

    render(
      <VerifyReceipt verifyReceipt={verifyReceipt} />,
    )

    manualEntry()
    submit()

    const signal = verifyReceipt.mock.calls[0]?.[1]

    fireEvent.click(
      screen.getByRole('button', { name: 'Clear' }),
    )

    expect(signal?.aborted).toBe(true)
  })

  it('ignores stale verification responses after clearing', async () => {
    let resolveResult:
      ((value: ReceiptResultPresentation) => void) |
      undefined

    const verifyReceipt = vi.fn(
      () => new Promise<ReceiptResultPresentation>(
        (resolve) => {
          resolveResult = resolve
        },
      ),
    )

    render(
      <VerifyReceipt verifyReceipt={verifyReceipt} />,
    )

    manualEntry()
    submit()

    fireEvent.click(
      screen.getByRole('button', { name: 'Clear' }),
    )

    await act(async () => {
      resolveResult?.(result)
    })

    expect(
      screen.queryByRole('region', {
        name: 'Receipt Verification Result',
      }),
    ).not.toBeInTheDocument()
  })

  it('resets input and result when verifying another receipt', async () => {
    render(
      <VerifyReceipt
        verifyReceipt={vi.fn().mockResolvedValue(result)}
      />,
    )

    manualEntry()
    submit()

    await screen.findByRole('region', {
      name: 'Receipt Verification Result',
    })

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Verify Another Receipt',
      }),
    )

    expect(
      screen.queryByRole('region', {
        name: 'Receipt Verification Result',
      }),
    ).not.toBeInTheDocument()

    expect(
      screen.getByLabelText('Choose JSON File'),
    ).toBeInTheDocument()
  })

  it('discloses simulated operation', () => {
    render(
      <VerifyReceipt
        simulated
        verifyReceipt={vi.fn()}
      />,
    )

    expect(
      screen.getByText(/Live receipt verification is not enabled/),
    ).toBeInTheDocument()
  })

  it('supports receipt JSON provided by the parent', () => {
    render(
      <VerifyReceipt
        initialJson={raw}
        verifyReceipt={vi.fn()}
      />,
    )

    expect(
      screen.getByLabelText('Complete portable receipt JSON'),
    ).toHaveValue(raw)
  })
})