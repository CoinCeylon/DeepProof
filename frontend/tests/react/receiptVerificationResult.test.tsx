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

function verdict(label: string): Element {
  const value = screen.getByText(label, {
    selector: 'dt',
    exact: true,
  }).nextElementSibling

  if (value === null) {
    throw new Error(`Missing verdict value: ${label}`)
  }

  return value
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

describe('Applicable verification summary integration', () => {
  it('displays passing applicable checks independently', () => {
    renderResult({
      validity: 'unavailable',
      applicableChecksSummary: 'passed',
    })

    expect(
      verdict('Applicable verification checks'),
    ).toHaveTextContent('All applicable checks passed')

    expect(
      verdict('Receipt validity'),
    ).toHaveTextContent('Unavailable')
  })

  it('displays failed applicable checks', () => {
    renderResult({
      validity: 'unavailable',
      applicableChecksSummary: 'failed',
    })

    expect(
      verdict('Applicable verification checks'),
    ).toHaveTextContent(
      'One or more applicable checks failed',
    )
  })

  it('displays incomplete applicable checks', () => {
    renderResult({
      validity: 'unavailable',
      applicableChecksSummary: 'unavailable',
    })

    expect(
      verdict('Applicable verification checks'),
    ).toHaveTextContent('Applicable checks incomplete')
  })

  it('preserves the independent current trust result', () => {
    renderResult({
      validity: 'unavailable',
      applicableChecksSummary: 'passed',
      currentTrust: 'not-trusted',
    })

    expect(
      verdict('Applicable verification checks'),
    ).toHaveTextContent('All applicable checks passed')

    expect(
      verdict('Current device trust'),
    ).toHaveTextContent(/not trusted/i)
  })

  it('does not invent an authoritative verdict', () => {
    renderResult({
      validity: 'unavailable',
      applicableChecksSummary: 'passed',
    })

    expect(
      screen.getByText(
        /authoritative overall receipt validity verdict/i,
      ),
    ).toBeInTheDocument()

    expect(
      screen.getByText(
        'Do not rely on this receipt as verified evidence.',
      ),
    ).toBeInTheDocument()
  })

  it('does not fabricate a summary for legacy results', () => {
    renderResult()

    expect(
      screen.queryByText('Applicable verification checks'),
    ).not.toBeInTheDocument()
  })

  it('does not accept unsupported runtime summary values', () => {
    renderResult({
      validity: 'unavailable',
      applicableChecksSummary:
        'unknown' as NonNullable<ReceiptResultPresentation['applicableChecksSummary']>,
    })

    expect(
      verdict('Applicable verification checks'),
    ).toHaveTextContent('Applicable checks incomplete')
  })
})


describe('Distinct unverified receipt presentation', () => {
  it('displays the unverified outcome separately', () => {
    renderResult({
      originalOutcome: 'unverified',
      validity: 'unavailable',
      currentTrust: 'not-applicable',
    })

    expect(
      verdict('Original outcome'),
    ).toHaveTextContent(/^Unverified$/)

    expect(
      verdict('Current device trust'),
    ).toHaveTextContent(/not applicable/i)
  })

  it('does not describe an unverified outcome as corroborated', () => {
    renderResult({
      originalOutcome: 'unverified',
    })

    expect(
      screen.queryByText(
        /Corroboration is not direct authorisation/i,
      ),
    ).not.toBeInTheDocument()

    expect(
      screen.getByText(
        /The recorded original outcome is unverified/i,
      ),
    ).toBeInTheDocument()
  })

  it('preserves corroboration-specific guidance', () => {
    renderResult({
      originalOutcome: 'not-directly-authorised',
    })

    expect(
      screen.getByText(
        /Corroboration is not direct authorisation/i,
      ),
    ).toBeInTheDocument()
  })

  it('does not turn an unverified outcome into authorisation', () => {
    renderResult({
      originalOutcome: 'unverified',
      validity: 'valid',
    })

    expect(
      screen.getByText(
        /No direct authorisation is established/i,
      ),
    ).toBeInTheDocument()
  })
})


describe('Authoritative receipt validity presentation', () => {
  it('displays a valid historical receipt', () => {
    renderResult({
      validity: 'valid',
      applicableChecksSummary: 'passed',
    })

    expect(
      verdict('Receipt validity'),
    ).toHaveTextContent(/^Valid$/)

    // Batch 66B6D18L2E - presentation regression
    expect(verdict('Receipt validity')).toHaveAttribute(
      'data-validity',
      'valid',
    )
    expect(verdict('Receipt validity')).toHaveClass(
      'dp-receipt-validity-value',
    )
    expect(verdict('Receipt validity').textContent?.trim()).toBe(
      'Valid',
    )
    expect(
      verdict('Receipt validity').querySelectorAll(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveLength(1)
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveAttribute('aria-hidden', 'true')
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      )?.textContent,
    ).toBe('')

    expect(
      screen.queryByText(
        'Do not rely on this receipt as verified evidence.',
      ),
    ).not.toBeInTheDocument()
  })

  it('displays an invalid historical receipt', () => {
    renderResult({
      validity: 'invalid',
      applicableChecksSummary: 'failed',
    })

    expect(
      verdict('Receipt validity'),
    ).toHaveTextContent(/^Invalid$/)

    // Batch 66B6D18L2E - presentation regression
    expect(verdict('Receipt validity')).toHaveAttribute(
      'data-validity',
      'invalid',
    )
    expect(verdict('Receipt validity')).toHaveClass(
      'dp-receipt-validity-value',
    )
    expect(verdict('Receipt validity').textContent?.trim()).toBe(
      'Invalid',
    )
    expect(
      verdict('Receipt validity').querySelectorAll(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveLength(1)
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveAttribute('aria-hidden', 'true')
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      )?.textContent,
    ).toBe('')

    expect(
      screen.getByText(
        'Do not rely on this receipt as verified evidence.',
      ),
    ).toBeInTheDocument()
  })

  it('preserves an unavailable authoritative verdict', () => {
    renderResult({
      validity: 'unavailable',
      applicableChecksSummary: 'passed',
    })

    expect(
      verdict('Receipt validity'),
    ).toHaveTextContent(/^Unavailable$/)

    // Batch 66B6D18L2E - presentation regression
    expect(verdict('Receipt validity')).toHaveAttribute(
      'data-validity',
      'unavailable',
    )
    expect(verdict('Receipt validity')).toHaveClass(
      'dp-receipt-validity-value',
    )
    expect(verdict('Receipt validity').textContent?.trim()).toBe(
      'Unavailable',
    )
    expect(
      verdict('Receipt validity').querySelectorAll(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveLength(1)
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveAttribute('aria-hidden', 'true')
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      )?.textContent,
    ).toBe('')

    expect(
      screen.getByText(
        /authoritative overall receipt validity verdict/i,
      ),
    ).toBeInTheDocument()
  })

  it('preserves validity independently of later device distrust', () => {
    renderResult({
      validity: 'valid',
      currentTrust: 'not-trusted',
      applicableChecksSummary: 'passed',
    })

    expect(
      verdict('Receipt validity'),
    ).toHaveTextContent(/^Valid$/)

    // Batch 66B6D18L2E - presentation regression
    expect(verdict('Receipt validity')).toHaveAttribute(
      'data-validity',
      'valid',
    )
    expect(verdict('Receipt validity')).toHaveClass(
      'dp-receipt-validity-value',
    )
    expect(verdict('Receipt validity').textContent?.trim()).toBe(
      'Valid',
    )
    expect(
      verdict('Receipt validity').querySelectorAll(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveLength(1)
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveAttribute('aria-hidden', 'true')
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      )?.textContent,
    ).toBe('')

    expect(
      verdict('Current device trust'),
    ).toHaveTextContent(/not trusted/i)
  })

  it('preserves the original rejected outcome', () => {
    renderResult({
      validity: 'valid',
      originalOutcome: 'rejected',
    })

    expect(
      verdict('Receipt validity'),
    ).toHaveTextContent(/^Valid$/)

    // Batch 66B6D18L2E - presentation regression
    expect(verdict('Receipt validity')).toHaveAttribute(
      'data-validity',
      'valid',
    )
    expect(verdict('Receipt validity')).toHaveClass(
      'dp-receipt-validity-value',
    )
    expect(verdict('Receipt validity').textContent?.trim()).toBe(
      'Valid',
    )
    expect(
      verdict('Receipt validity').querySelectorAll(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveLength(1)
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveAttribute('aria-hidden', 'true')
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      )?.textContent,
    ).toBe('')

    expect(
      verdict('Original outcome'),
    ).toHaveTextContent(/^Rejected$/)
  })

  it('does not convert a valid unverified receipt into authorisation', () => {
    renderResult({
      validity: 'valid',
      originalOutcome: 'unverified',
      currentTrust: 'not-applicable',
    })

    expect(
      verdict('Receipt validity'),
    ).toHaveTextContent(/^Valid$/)

    // Batch 66B6D18L2E - presentation regression
    expect(verdict('Receipt validity')).toHaveAttribute(
      'data-validity',
      'valid',
    )
    expect(verdict('Receipt validity')).toHaveClass(
      'dp-receipt-validity-value',
    )
    expect(verdict('Receipt validity').textContent?.trim()).toBe(
      'Valid',
    )
    expect(
      verdict('Receipt validity').querySelectorAll(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveLength(1)
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveAttribute('aria-hidden', 'true')
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      )?.textContent,
    ).toBe('')

    expect(
      verdict('Original outcome'),
    ).toHaveTextContent(/^Unverified$/)

    expect(
      screen.getByText(
        /No direct authorisation is established/i,
      ),
    ).toBeInTheDocument()
  })

  it('does not convert corroboration into direct authorisation', () => {
    renderResult({
      validity: 'valid',
      originalOutcome: 'not-directly-authorised',
    })

    expect(
      verdict('Receipt validity'),
    ).toHaveTextContent(/^Valid$/)

    // Batch 66B6D18L2E - presentation regression
    expect(verdict('Receipt validity')).toHaveAttribute(
      'data-validity',
      'valid',
    )
    expect(verdict('Receipt validity')).toHaveClass(
      'dp-receipt-validity-value',
    )
    expect(verdict('Receipt validity').textContent?.trim()).toBe(
      'Valid',
    )
    expect(
      verdict('Receipt validity').querySelectorAll(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveLength(1)
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      ),
    ).toHaveAttribute('aria-hidden', 'true')
    expect(
      verdict('Receipt validity').querySelector(
        '.dp-receipt-verdict-symbol',
      )?.textContent,
    ).toBe('')

    expect(
      verdict('Original outcome'),
    ).toHaveTextContent(/^Not Directly Authorised$/)

    expect(
      screen.getByText(
        /Corroboration is not direct authorisation/i,
      ),
    ).toBeInTheDocument()
  })
})
