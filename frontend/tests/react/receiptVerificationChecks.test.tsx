import {
  describe,
  expect,
  it,
} from 'vitest'

import {
  render,
  screen,
  within,
} from '@testing-library/react'

import {
  ReceiptVerificationChecks,
} from '../../src/components/receipts/ReceiptVerificationChecks'

import {
  RECEIPT_CHECKS,
  createUnavailableReceiptChecks,
} from '../../src/components/receipts/receiptVerification'

import type {
  ReceiptCheckResults,
} from '../../src/components/receipts/receiptVerification'

const passedChecks: ReceiptCheckResults = {
  signatureValid: 'passed',
  requestBindingValid: 'passed',
  validWhenSigned: 'passed',
  trustedNow: 'passed',
  cardanoCommitmentValid: 'passed',
  historicalAcceptanceValid: 'passed',
  outcomeConsistencyValid: 'passed',
}

function getCheckRow(label: string) {
  const row = screen.getByText(
    label,
    { exact: true },
  ).closest('li')

  if (!row) {
    throw new Error(`Check row missing: ${label}`)
  }

  return within(row)
}

describe('Person 4 receipt verification checks', () => {
  it('renders the accessible verification checks region', () => {
    render(
      <ReceiptVerificationChecks checks={passedChecks} />,
    )

    expect(
      screen.getByRole('region', {
        name: 'Verification Checks',
      }),
    ).toBeInTheDocument()
  })

  it('renders exactly seven verification rows', () => {
    render(
      <ReceiptVerificationChecks checks={passedChecks} />,
    )

    expect(screen.getAllByRole('listitem')).toHaveLength(7)
  })

  it('preserves every check label', () => {
    render(
      <ReceiptVerificationChecks checks={passedChecks} />,
    )

    for (const check of RECEIPT_CHECKS) {
      expect(
        screen.getByText(check.label, { exact: true }),
      ).toBeInTheDocument()
    }
  })

  it('renders all explicitly passed checks', () => {
    render(
      <ReceiptVerificationChecks checks={passedChecks} />,
    )

    expect(
      screen.getAllByText('Passed', { exact: true }),
    ).toHaveLength(7)
  })

  it('renders unavailable defaults without claiming success', () => {
    render(
      <ReceiptVerificationChecks
        checks={createUnavailableReceiptChecks()}
      />,
    )

    expect(
      screen.getAllByText('Unavailable', { exact: true }),
    ).toHaveLength(7)

    expect(
      screen.queryByText('Passed', { exact: true }),
    ).not.toBeInTheDocument()
  })

  it('explains unavailable verification checks', () => {
    render(
      <ReceiptVerificationChecks
        checks={createUnavailableReceiptChecks()}
      />,
    )

    expect(
      screen.getByText(
        /Unavailable checks are not treated as passed/,
      ),
    ).toBeInTheDocument()
  })

  it('preserves an explicit failed signature', () => {
    render(
      <ReceiptVerificationChecks
        checks={{
          ...passedChecks,
          signatureValid: 'failed',
        }}
      />,
    )

    expect(
      getCheckRow('Digital Signature').getByText('Failed'),
    ).toBeInTheDocument()
  })

  it('distinguishes not applicable from passed', () => {
    render(
      <ReceiptVerificationChecks
        checks={{
          ...passedChecks,
          cardanoCommitmentValid: 'not-applicable',
        }}
      />,
    )

    expect(
      getCheckRow('Cardano Commitment').getByText(
        'Not applicable',
      ),
    ).toBeInTheDocument()

    expect(
      getCheckRow('Cardano Commitment').queryByText(
        'Passed',
      ),
    ).not.toBeInTheDocument()
  })

  it('explains not-applicable check semantics', () => {
    render(
      <ReceiptVerificationChecks
        checks={{
          ...passedChecks,
          cardanoCommitmentValid: 'not-applicable',
        }}
      />,
    )

    expect(
      screen.getByText(
        /Not applicable is distinct from passed or failed/,
      ),
    ).toBeInTheDocument()
  })

  it('preserves historical trust when current trust fails', () => {
    render(
      <ReceiptVerificationChecks
        checks={{
          ...passedChecks,
          trustedNow: 'failed',
        }}
      />,
    )

    expect(
      getCheckRow('Device Trust at Signing').getByText(
        'Passed',
      ),
    ).toBeInTheDocument()

    expect(
      getCheckRow('Current Device Trust').getByText(
        'Failed',
      ),
    ).toBeInTheDocument()
  })

  it('warns about failed current trust', () => {
    render(
      <ReceiptVerificationChecks
        checks={{
          ...passedChecks,
          trustedNow: 'failed',
        }}
      />,
    )

    expect(screen.getByRole('alert')).toHaveTextContent(
      /does not change the historical trust/,
    )
  })

  it('keeps historical acceptance separate from Cardano', () => {
    render(
      <ReceiptVerificationChecks
        checks={{
          ...passedChecks,
          historicalAcceptanceValid: 'failed',
        }}
      />,
    )

    expect(
      getCheckRow('Cardano Commitment').getByText('Passed'),
    ).toBeInTheDocument()

    expect(
      getCheckRow('Historical Acceptance').getByText(
        'Failed',
      ),
    ).toBeInTheDocument()
  })

  it('preserves failed outcome consistency', () => {
    render(
      <ReceiptVerificationChecks
        checks={{
          ...passedChecks,
          outcomeConsistencyValid: 'failed',
        }}
      />,
    )

    expect(
      getCheckRow('Outcome Consistency').getByText('Failed'),
    ).toBeInTheDocument()
  })

  it('discloses simulated evidence explicitly', () => {
    render(
      <ReceiptVerificationChecks
        checks={passedChecks}
        simulated
      />,
    )

    expect(
      screen.getByText(
        /Simulated verification evidence/,
      ),
    ).toBeInTheDocument()
  })

  it('does not add a simulation notice to ordinary presentation', () => {
    render(
      <ReceiptVerificationChecks checks={passedChecks} />,
    )

    expect(
      screen.queryByText(
        /Simulated verification evidence/,
      ),
    ).not.toBeInTheDocument()
  })

  it('does not equate receipt verification with authorisation', () => {
    render(
      <ReceiptVerificationChecks checks={passedChecks} />,
    )

    expect(
      screen.getByText(
        /Receipt verification does not independently/,
      ),
    ).toBeInTheDocument()

    expect(
      screen.queryByText('Directly Authorised', {
        exact: true,
      }),
    ).not.toBeInTheDocument()
  })

  it('updates check states when new results are supplied', () => {
    const { rerender } = render(
      <ReceiptVerificationChecks
        checks={createUnavailableReceiptChecks()}
      />,
    )

    rerender(
      <ReceiptVerificationChecks checks={passedChecks} />,
    )

    expect(
      screen.getAllByText('Passed', { exact: true }),
    ).toHaveLength(7)

    expect(
      screen.queryByText('Unavailable', { exact: true }),
    ).not.toBeInTheDocument()
  })

  it('does not infer success for unsupported runtime values', () => {
    const invalidChecks = {
      ...passedChecks,
      signatureValid: true,
    } as unknown as ReceiptCheckResults

    render(
      <ReceiptVerificationChecks checks={invalidChecks} />,
    )

    expect(
      getCheckRow('Digital Signature').getByText(
        'Unavailable',
      ),
    ).toBeInTheDocument()
  })
})