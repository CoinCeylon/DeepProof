import { describe, expect, it } from 'vitest'

import {
  fireEvent,
  render,
  screen,
} from '@testing-library/react'

import {
  ReceiptTechnicalDetails,
} from '../../src/components/receipts/ReceiptTechnicalDetails'

import type {
  ReceiptTechnicalMetadata,
} from '../../src/components/receipts/ReceiptTechnicalDetails'

const metadata: ReceiptTechnicalMetadata = {
  receiptId: 'demo-receipt-1041',
  receiptVersion: '1.0',
  policyVersion: 1,
  commitment: 'a'.repeat(64),
  network: 'Preprod testnet',
  metadataLabel: '2026',
  registration: 'CONFIRMED',
  transactionHash: 'b'.repeat(64),
  saltIncluded: true,
  midnightDirect: 'Not Required',
  midnightCorroboration: 'Verified, where applicable',
}

function valueFor(label: string) {
  const term = screen.getByText(label, {
    exact: true,
    selector: 'dt',
  })

  return term.nextElementSibling
}

describe('Receipt technical details', () => {
  it('starts with technical details collapsed', () => {
    const { container } = render(
      <ReceiptTechnicalDetails metadata={metadata} />,
    )

    expect(
      container.querySelector('details'),
    ).not.toHaveAttribute('open')
  })

  it('uses a native expandable details control', () => {
    const { container } = render(
      <ReceiptTechnicalDetails metadata={metadata} />,
    )

    const summary = container.querySelector('summary')

    expect(summary).toHaveTextContent('Technical details')

    if (!summary) {
      throw new Error('Summary missing')
    }

    fireEvent.click(summary)

    expect(
      container.querySelector('details'),
    ).toHaveAttribute('open')
  })

  it('renders all eleven Figma metadata fields', () => {
    const { container } = render(
      <ReceiptTechnicalDetails metadata={metadata} />,
    )

    expect(container.querySelectorAll('dt')).toHaveLength(11)
    expect(container.querySelectorAll('dd')).toHaveLength(11)
  })

  it('preserves the supplied receipt identity', () => {
    render(<ReceiptTechnicalDetails metadata={metadata} />)

    expect(valueFor('Receipt ID')).toHaveTextContent(
      'demo-receipt-1041',
    )
  })

  it('preserves the receipt version', () => {
    render(<ReceiptTechnicalDetails metadata={metadata} />)

    expect(valueFor('Receipt version')).toHaveTextContent(
      '1.0',
    )
  })

  it('preserves the applicable policy version', () => {
    render(<ReceiptTechnicalDetails metadata={metadata} />)

    expect(
      valueFor('Applicable policy version'),
    ).toHaveTextContent('v1')
  })

  it('preserves the complete commitment', () => {
    render(<ReceiptTechnicalDetails metadata={metadata} />)

    expect(valueFor('Receipt commitment')).toHaveTextContent(
      'a'.repeat(64),
    )
  })

  it('preserves the complete transaction hash', () => {
    render(<ReceiptTechnicalDetails metadata={metadata} />)

    expect(valueFor('Transaction hash')).toHaveTextContent(
      'b'.repeat(64),
    )
  })

  it('preserves network and metadata label', () => {
    render(<ReceiptTechnicalDetails metadata={metadata} />)

    expect(valueFor('Cardano network')).toHaveTextContent(
      'Preprod testnet',
    )

    expect(valueFor('Metadata label')).toHaveTextContent(
      '2026',
    )
  })

  it('does not invent missing receipt metadata', () => {
    const { container } = render(
      <ReceiptTechnicalDetails metadata={{}} />,
    )

    for (const value of container.querySelectorAll('dd')) {
      expect(value).toHaveTextContent('Not available')
    }
  })

  it('does not invent a policy version', () => {
    render(
      <ReceiptTechnicalDetails
        metadata={{ policyVersion: -1 }}
      />,
    )

    expect(
      valueFor('Applicable policy version'),
    ).toHaveTextContent('Not available')
  })

  it('reports salt inclusion without displaying the salt', () => {
    render(<ReceiptTechnicalDetails metadata={metadata} />)

    expect(valueFor('Salt')).toHaveTextContent(
      'Included in portable JSON',
    )
  })

  it('reports explicitly missing salt', () => {
    render(
      <ReceiptTechnicalDetails
        metadata={{ saltIncluded: false }}
      />,
    )

    expect(valueFor('Salt')).toHaveTextContent(
      'Not included in portable JSON',
    )
  })

  it('distinguishes unknown salt inclusion', () => {
    render(<ReceiptTechnicalDetails metadata={{}} />)

    expect(valueFor('Salt')).toHaveTextContent(
      'Not available',
    )
  })

  it('preserves separate Midnight proof information', () => {
    render(<ReceiptTechnicalDetails metadata={metadata} />)

    expect(
      valueFor('Midnight - Direct response'),
    ).toHaveTextContent('Not Required')

    expect(
      valueFor('Midnight - Corroboration'),
    ).toHaveTextContent('Verified, where applicable')
  })

  it.each([
    ['PENDING', 'Pending'],
    ['CONFIRMED', 'Confirmed'],
    ['FAILED', 'Failed'],
    ['UNAVAILABLE', 'Unavailable'],
  ] as const)(
    'preserves registration state %s',
    (registration, label) => {
      render(
        <ReceiptTechnicalDetails
          metadata={{ registration }}
        />,
      )

      expect(
        valueFor('Cardano registration'),
      ).toHaveTextContent(label)
    },
  )

  it.each([
    'PENDING',
    'UNAVAILABLE',
  ] as const)(
    'requires reconciliation for %s',
    registration => {
      render(
        <ReceiptTechnicalDetails
          metadata={{ registration }}
        />,
      )

      expect(
        screen.getByText(/Check status and reconcile/),
      ).toBeInTheDocument()
    },
  )

  it('requires matching commitment exclusion before retry', () => {
    render(
      <ReceiptTechnicalDetails
        metadata={{ registration: 'FAILED' }}
      />,
    )

    expect(
      screen.getByText(
        /no matching commitment exists/,
      ),
    ).toBeInTheDocument()
  })

  it('does not expose a transaction retry action', () => {
    const { container } = render(
      <ReceiptTechnicalDetails
        metadata={{ registration: 'FAILED' }}
      />,
    )

    expect(
      container.querySelectorAll('button'),
    ).toHaveLength(0)
  })

  it('keeps all metadata read-only', () => {
    const { container } = render(
      <ReceiptTechnicalDetails metadata={metadata} />,
    )

    expect(
      container.querySelectorAll(
        'input, textarea, select, [contenteditable="true"]',
      ),
    ).toHaveLength(0)
  })

  it('discloses simulated metadata', () => {
    render(
      <ReceiptTechnicalDetails
        metadata={metadata}
        simulated
      />,
    )

    expect(
      screen.getByText(/Simulated receipt metadata/),
    ).toBeInTheDocument()
  })

  it('does not equate registration with commitment validity', () => {
    render(<ReceiptTechnicalDetails metadata={metadata} />)

    expect(
      screen.getByText(
        /registration and receipt commitment verification are separate/,
      ),
    ).toBeInTheDocument()
  })
})