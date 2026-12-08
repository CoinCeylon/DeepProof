import { describe, expect, it, vi } from 'vitest'

import {
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react'

import {
  ReceiptVerificationResult,
} from '../../src/components/receipts/ReceiptVerificationResult'

import type {
  ReceiptResultPresentation,
} from '../../src/components/receipts/ReceiptVerificationResult'

import {
  createUnavailableReceiptChecks,
} from '../../src/components/receipts/receiptVerification'

const result: ReceiptResultPresentation = {
  requestId: 'DP-1041',
  validity: 'valid',
  originalOutcome: 'directly-authorised',
  currentTrust: 'trusted',
  checks: {
    signatureValid: 'passed',
    requestBindingValid: 'passed',
    validWhenSigned: 'passed',
    trustedNow: 'passed',
    cardanoCommitmentValid: 'passed',
    historicalAcceptanceValid: 'passed',
    outcomeConsistencyValid: 'passed',
  },
  metadata: {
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
  },
}

function renderResult(
  overrides: Partial<ReceiptResultPresentation> = {},
) {
  return render(
    <ReceiptVerificationResult
      result={{ ...result, ...overrides }}
      onVerifyAnother={vi.fn()}
    />,
  )
}

function verdict(label: string) {
  return screen.getByText(label, {
    selector: 'dt',
    exact: true,
  }).nextElementSibling
}

function checkRow(label: string) {
  const row = screen.getByText(label, {
    exact: true,
    selector: 'strong',
  }).closest('li')

  if (!row) {
    throw new Error(`Missing check row: ${label}`)
  }

  return within(row)
}

describe('Receipt verification result composition', () => {
  it('renders the accessible result region', () => {
    renderResult()

    expect(
      screen.getByRole('region', {
        name: 'Receipt Verification Result',
      }),
    ).toBeInTheDocument()
  })

  it('renders the three independent verdict fields', () => {
    renderResult()

    expect(verdict('Receipt validity')).toHaveTextContent(
      'Valid',
    )

    expect(verdict('Original outcome')).toHaveTextContent(
      'Directly Authorised',
    )

    expect(verdict('Current device trust')).toHaveTextContent(
      'Trusted',
    )
  })

  it('preserves the request and version reference', () => {
    renderResult()

    expect(
      screen.getByText(
        'Request DP-1041 · Receipt 1.0 · Policy v1',
      ),
    ).toBeInTheDocument()
  })

  it.each([
    ['Digital signature', 'Valid'],
    ['Request integrity', 'Passed'],
    ['Device trust at signing', 'Trusted'],
    ['Current device trust', 'Trusted'],
    ['Cardano commitment', 'Confirmed'],
    ['Historical backend acceptance', 'Accepted'],
    ['Outcome / policy consistency', 'Passed'],
  ])(
    'renders Figma label %s with state %s',
    (label, state) => {
      renderResult()

      expect(
        checkRow(label).getByText(state, { exact: true }),
      ).toBeInTheDocument()
    },
  )

  it('preserves failed checks in receipt label mode', () => {
    renderResult({
      checks: {
        ...result.checks,
        signatureValid: 'failed',
      },
    })

    expect(
      checkRow('Digital signature').getByText('Failed'),
    ).toBeInTheDocument()
  })

  it('preserves unavailable checks in receipt label mode', () => {
    renderResult({
      checks: createUnavailableReceiptChecks(),
      validity: 'unavailable',
    })

    expect(
      checkRow('Cardano commitment').getByText('Unavailable'),
    ).toBeInTheDocument()
  })

  it('preserves not-applicable checks', () => {
    renderResult({
      checks: {
        ...result.checks,
        trustedNow: 'not-applicable',
      },
    })

    expect(
      checkRow('Current device trust').getByText(
        'Not applicable',
      ),
    ).toBeInTheDocument()
  })

  it('does not infer receipt validity from passed checks', () => {
    renderResult({
      validity: 'unavailable',
    })

    expect(verdict('Receipt validity')).toHaveTextContent(
      'Unavailable',
    )
  })

  it('preserves an explicit invalid receipt verdict', () => {
    renderResult({
      validity: 'invalid',
    })

    expect(verdict('Receipt validity')).toHaveTextContent(
      'Invalid',
    )
  })

  it('preserves a rejected original outcome on a valid receipt', () => {
    renderResult({
      originalOutcome: 'rejected',
    })

    expect(verdict('Receipt validity')).toHaveTextContent(
      'Valid',
    )

    expect(verdict('Original outcome')).toHaveTextContent(
      'Rejected',
    )

    expect(
      screen.getByText(/does not reverse that outcome/),
    ).toBeInTheDocument()
  })

  it('does not convert corroboration into direct authorisation', () => {
    renderResult({
      originalOutcome: 'not-directly-authorised',
    })

    expect(verdict('Original outcome')).toHaveTextContent(
      'Not Directly Authorised',
    )

    expect(
      screen.getByText(
        /Obtain a fresh direct response before acting/,
      ),
    ).toBeInTheDocument()
  })

  it('keeps historical validity separate from current trust', () => {
    renderResult({
      currentTrust: 'not-trusted',
      checks: {
        ...result.checks,
        trustedNow: 'failed',
      },
    })

    expect(verdict('Receipt validity')).toHaveTextContent(
      'Valid',
    )

    expect(verdict('Current device trust')).toHaveTextContent(
      'Not trusted',
    )

    expect(
      checkRow('Device trust at signing').getByText('Trusted'),
    ).toBeInTheDocument()
  })

  it('preserves unavailable original outcome', () => {
    renderResult({
      originalOutcome: 'unavailable',
    })

    expect(verdict('Original outcome')).toHaveTextContent(
      'Unavailable',
    )
  })

  it('does not infer missing current trust', () => {
    renderResult({
      currentTrust: 'unavailable',
    })

    expect(verdict('Current device trust')).toHaveTextContent(
      'Unavailable',
    )
  })

  it('warns against relying on an invalid receipt', () => {
    renderResult({
      validity: 'invalid',
    })

    expect(
      screen.getByText(
        /Do not rely on this receipt as verified evidence/,
      ),
    ).toBeInTheDocument()
  })

  it('renders separate Midnight evidence', () => {
    renderResult()

    const midnight = within(
      screen.getByRole('region', {
        name: 'Midnight evidence',
      }),
    )

    expect(
      midnight.getByText('Not Required'),
    ).toBeInTheDocument()

    expect(
      midnight.getByText('Verified, where applicable'),
    ).toBeInTheDocument()
  })

  it('does not invent missing Midnight evidence', () => {
    renderResult({
      metadata: {},
    })

    const midnight = within(
      screen.getByRole('region', {
        name: 'Midnight evidence',
      }),
    )

    expect(
      midnight.getAllByText('Unavailable'),
    ).toHaveLength(2)
  })

  it('reuses expandable technical metadata', () => {
    const { container } = renderResult()

    const details = container.querySelector('details')
    const summary = details?.querySelector('summary')

    expect(details).not.toHaveAttribute('open')

    if (!summary) {
      throw new Error('Technical details summary missing')
    }

    fireEvent.click(summary)

    expect(details).toHaveAttribute('open')

    expect(
      screen.getByText('demo-receipt-1041'),
    ).toBeInTheDocument()
  })

  it('discloses simulated verification results', () => {
    render(
      <ReceiptVerificationResult
        result={result}
        simulated
        onVerifyAnother={vi.fn()}
      />,
    )

    expect(
      screen.getByRole('status'),
    ).toHaveTextContent(
      'No live verification has been performed',
    )
  })

  it('does not display a demo notice by default', () => {
    renderResult()

    expect(
      screen.queryByText(/DEMO ONLY/),
    ).not.toBeInTheDocument()
  })

  it('delegates Verify Another Receipt to its parent', () => {
    const onVerifyAnother = vi.fn()

    render(
      <ReceiptVerificationResult
        result={result}
        onVerifyAnother={onVerifyAnother}
      />,
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Verify Another Receipt',
      }),
    )

    expect(onVerifyAnother).toHaveBeenCalledTimes(1)
  })

  it('does not invent missing receipt versions', () => {
    renderResult({
      metadata: {},
    })

    expect(
      screen.getByText(
        'Request DP-1041 · Receipt Unavailable · Policy Unavailable',
      ),
    ).toBeInTheDocument()
  })

  it('does not display unsupported runtime verdicts as valid', () => {
    renderResult({
      validity: 'unknown' as ReceiptResultPresentation['validity'],
    })

    expect(verdict('Receipt validity')).toHaveTextContent(
      'Unavailable',
    )
  })

  it('does not treat inherited object properties as verdicts', () => {
    renderResult({
      validity: 'constructor' as ReceiptResultPresentation['validity'],
    })

    expect(verdict('Receipt validity')).toHaveTextContent(
      'Unavailable',
    )
  })
})