import {
  getPreviewScenario as getConnectedPreviewScenario,
} from '../../src/mocks/requestDetailsMockData'

import {
  previewEvidence as connectedPreviewEvidence,
} from '../../src/mocks/previewVerificationEvidence'

import {
  DEMO_RECEIPTS as connectedDemoReceipts,
} from '../../src/mocks/receiptPreviewFixtures'

import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router'

import { RequestTechnicalDetails } from '../../src/components/requests/RequestTechnicalDetails'
import { RequestResultActions } from '../../src/components/requests/RequestResultActions'
import { RequestResultBanner } from '../../src/components/requests/RequestResultBanner'
import { RequestResultGuidance } from '../../src/components/requests/RequestResultGuidance'
import { VerificationPanels } from '../../src/components/requests/VerificationPanels'

import {
  getPreviewScenario,
  type PreviewScenario,
} from '../../src/mocks/requestDetailsMockData'

import { previewEvidence } from '../../src/mocks/previewVerificationEvidence'

afterEach(cleanup)

type FinalScenario = Exclude<PreviewScenario, 'waiting'>

function renderTechnical(
  scenario: FinalScenario,
  initiallyExpanded = false,
  evidence = previewEvidence[scenario],
) {
  const { details, waitingStatus } = getPreviewScenario(scenario)

  return render(
    <RequestTechnicalDetails
      details={details}
      status={waitingStatus}
      evidence={evidence}
      initiallyExpanded={initiallyExpanded}
    />,
  )
}

describe('Frame 14A-1 - expanded technical details', () => {
  it('starts collapsed by default', () => {
    const { container } = renderTechnical('authorised')
    expect(container.querySelector('details')?.open).toBe(false)
  })

  it('supports an initially expanded presentation', () => {
    const { container } = renderTechnical('authorised', true)
    expect(container.querySelector('details')?.open).toBe(true)
  })

  it.each([
    'Applicable Policy Version',
    'Digital Signature',
    'Request Integrity',
    'Device Trust at Signing',
    'Device Trust at Acceptance',
    'Current Device Trust',
    'Midnight - Direct Response',
    'Midnight - Corroboration',
    'Proof Verification Mode',
    'Receipt Availability',
    'Cardano Registration',
    'Network',
  ])('preserves technical field %s', (label) => {
    renderTechnical('authorised', true)
    expect(screen.getAllByText(label).length).toBeGreaterThan(0)
  })

  it('preserves pending Cardano registration', () => {
    renderTechnical('rejected', true)
    expect(screen.getByText('Pending')).toBeTruthy()
  })

  it('preserves confirmed Cardano registration for direct authorisation', () => {
    renderTechnical('authorised', true)
    expect(screen.getByText('Confirmed')).toBeTruthy()
  })

  it('preserves confirmed registration without granting direct authorisation', () => {
    renderTechnical('corroborated', true)
    expect(screen.getByText('Confirmed')).toBeTruthy()
  })

  it('discloses simulated evidence', () => {
    renderTechnical('authorised', true)
    expect(
      screen.getAllByText(/Simulated evidence/).length,
    ).toBeGreaterThan(0)
  })

  it('preserves direct authorisation as the original outcome', () => {
    const { waitingStatus } = getPreviewScenario('authorised')

    render(
      <>
        <RequestResultBanner status={waitingStatus} />
        <RequestResultGuidance status={waitingStatus} />
      </>,
    )

    expect(screen.getByText('Directly Authorised')).toBeTruthy()
    expect(
      screen.getByText('Review the details and receipt before acting.'),
    ).toBeTruthy()
  })
})

describe('Frame 14C - not directly authorised', () => {
  it('preserves the distinct original outcome', () => {
    const { waitingStatus } = getPreviewScenario('corroborated')

    render(<RequestResultBanner status={waitingStatus} />)

    expect(screen.getByText('Not Directly Authorised')).toBeTruthy()
    expect(screen.queryByText('Directly Authorised')).toBeNull()
  })

  it('requires a fresh direct response before acting', () => {
    const { waitingStatus } = getPreviewScenario('corroborated')

    render(<RequestResultGuidance status={waitingStatus} />)

    expect(
      screen.getByText('Obtain a fresh direct response before acting.'),
    ).toBeTruthy()
  })

  it('distinguishes corroborator signatures from sender signatures', () => {
    renderTechnical('corroborated', true)

    expect(
      screen.getByText(/No direct sender signature was accepted/),
    ).toBeTruthy()

    expect(
      screen.getByText('Corroboration signatures valid'),
    ).toBeTruthy()
  })

  it('does not apply the no-sender-signature note to direct authorisation', () => {
    renderTechnical('authorised', true)

    expect(
      screen.queryByText(/No direct sender signature was accepted/),
    ).toBeNull()
  })

  it('preserves supporting evidence without granting authorisation', () => {
    const { waitingStatus } = getPreviewScenario('corroborated')

    render(
      <VerificationPanels
        status={waitingStatus}
        evidence={previewEvidence.corroborated}
      />,
    )

    expect(
      screen.getByText(/does not constitute direct authorisation/),
    ).toBeTruthy()

    expect(
      screen.getByRole('progressbar').getAttribute('aria-valuenow'),
    ).toBe('100')
  })
})

describe('Cancellation receipt safeguards', () => {
  it('overrides stale available receipt metadata', () => {
    renderTechnical('cancelled', true, {
      ...previewEvidence.cancelled,
      receiptAvailability: 'Available',
      cardanoRegistration: 'Confirmed',
      network: 'Preprod testnet',
    })

    expect(
      screen.getByText('No verification receipt issued'),
    ).toBeTruthy()

    expect(screen.queryByText('Available')).toBeNull()
    expect(screen.queryByText('Confirmed')).toBeNull()
    expect(screen.queryByText('Preprod testnet')).toBeNull()
    expect(screen.getAllByText('Not applicable').length).toBeGreaterThanOrEqual(2)
  })

  it('preserves historical evidence after cancellation', () => {
    renderTechnical('cancelled', true)

    expect(
      screen.getByText(/Previously accepted evidence and proofs are preserved/),
    ).toBeTruthy()
  })
})

describe('Request-bound receipt action interface', () => {
  function renderActions(
    scenario: PreviewScenario,
    availability?: 'available' | 'unavailable',
    mismatched = false,
  ) {
    const { waitingStatus } = getPreviewScenario(scenario)
    const onPreviewReceipt = vi.fn()
    const onViewReceipt = vi.fn()

    const evidenceProps = scenario === 'waiting'
      ? {}
      : { evidence: previewEvidence[scenario] }

    const accessProps = availability === undefined
      ? {}
      : {
          receiptAccess: {
            requestId: mismatched
              ? 'different-request'
              : waitingStatus.requestId,
            availability,
            onViewReceipt,
          },
        }

    render(
      <MemoryRouter>
        <RequestResultActions
          status={waitingStatus}
          onPreviewReceipt={onPreviewReceipt}
          {...evidenceProps}
          {...accessProps}
        />
      </MemoryRouter>,
    )

    return { onPreviewReceipt, onViewReceipt }
  }

  it.each([
    'authorised',
    'rejected',
    'corroborated',
  ] as const)('delegates receipt access for %s', (scenario) => {
    const { onViewReceipt, onPreviewReceipt } =
      renderActions(scenario, 'available')

    fireEvent.click(screen.getByRole('button', { name: 'View Receipt' }))

    expect(onViewReceipt).toHaveBeenCalledTimes(1)
    expect(onPreviewReceipt).not.toHaveBeenCalled()
  })

  it('refuses unavailable receipt access', () => {
    const { onViewReceipt, onPreviewReceipt } =
      renderActions('authorised', 'unavailable')

    const button = screen.getByRole('button', {
      name: 'View Receipt',
    }) as HTMLButtonElement

    expect(button.disabled).toBe(true)
    fireEvent.click(button)

    expect(onViewReceipt).not.toHaveBeenCalled()
    expect(onPreviewReceipt).not.toHaveBeenCalled()
  })

  it('refuses a receipt belonging to another request', () => {
    const { onViewReceipt, onPreviewReceipt } =
      renderActions('authorised', 'available', true)

    const button = screen.getByRole('button', {
      name: 'View Receipt',
    }) as HTMLButtonElement

    expect(button.disabled).toBe(true)
    fireEvent.click(button)

    expect(onViewReceipt).not.toHaveBeenCalled()
    expect(onPreviewReceipt).not.toHaveBeenCalled()
  })

  it('never exposes receipt access for cancelled requests', () => {
    const { onViewReceipt, onPreviewReceipt } =
      renderActions('cancelled', 'available')

    expect(
      screen.queryByRole('button', { name: 'View Receipt' }),
    ).toBeNull()

    expect(
      screen.getByRole('link', { name: 'Back to My Requests' }),
    ).toBeTruthy()

    expect(onViewReceipt).not.toHaveBeenCalled()
    expect(onPreviewReceipt).not.toHaveBeenCalled()
  })

  it('does not expose receipt access before finalisation', () => {
    const { onViewReceipt } = renderActions('waiting', 'available')

    expect(
      screen.queryByRole('button', { name: 'View Receipt' }),
    ).toBeNull()

    expect(onViewReceipt).not.toHaveBeenCalled()
  })

  it('preserves the existing development preview callback', () => {
    const { onPreviewReceipt, onViewReceipt } =
      renderActions('authorised')

    fireEvent.click(screen.getByRole('button', { name: 'View Receipt' }))

    expect(onPreviewReceipt).toHaveBeenCalledTimes(1)
    expect(onViewReceipt).not.toHaveBeenCalled()
  })
})

describe('FE05D.3 - connected demonstration receipt identity', () => {
  it.each([
    ['authorised', 'DP-1041', 'directly-authorised', 'CONFIRMED', 'Confirmed'],
    ['rejected', 'DP-1040', 'rejected', 'PENDING', 'Pending'],
    ['corroborated', 'DP-1038', 'not-directly-authorised', 'CONFIRMED', 'Confirmed'],
  ] as const)(
    'binds %s to its matching demonstration receipt',
    (scenario, requestId, outcome, registration, registrationLabel) => {
      const { details, waitingStatus } =
        getConnectedPreviewScenario(scenario)

      expect(details.request.requestId).toBe(requestId)
      expect(waitingStatus.requestId).toBe(requestId)
      expect(waitingStatus.isFinal).toBe(true)

      const matching = connectedDemoReceipts.filter(
        (receipt) => receipt.requestId === requestId,
      )

      expect(matching).toHaveLength(1)
      expect(matching[0]?.originalOutcome).toBe(outcome)
      expect(matching[0]?.registration).toBe(registration)

      expect(
        connectedPreviewEvidence[scenario].cardanoRegistration,
      ).toBe(registrationLabel)

      expect(
        connectedPreviewEvidence[scenario].receiptAvailability,
      ).toBe('Available')
    },
  )

  it.each([
    'waiting',
    'cancelled',
    'unverified',
    'insufficient',
  ] as const)(
    'does not associate %s with an unrelated demo receipt',
    (scenario) => {
      const { details, waitingStatus } =
        getConnectedPreviewScenario(scenario)

      expect(details.request.requestId).toBe(
        waitingStatus.requestId,
      )

      expect(
        connectedDemoReceipts.some(
          (receipt) =>
            receipt.requestId === waitingStatus.requestId,
        ),
      ).toBe(false)
    },
  )

  it('preserves cancellation without receipt issuance', () => {
    const { waitingStatus } =
      getConnectedPreviewScenario('cancelled')

    expect(waitingStatus.requestStatus).toBe('cancelled')

    expect(
      connectedPreviewEvidence.cancelled.receiptAvailability,
    ).toBe('No verification receipt issued')
  })

  it.each(['unverified', 'insufficient'] as const)(
    'does not fabricate receipt availability for %s',
    (scenario) => {
      expect(
        connectedPreviewEvidence[scenario].receiptAvailability,
      ).toBe('Unavailable in this demo')
    },
  )

  it('keeps all demonstration receipt identifiers unique', () => {
    const identifiers = connectedDemoReceipts.map(
      (receipt) => receipt.receiptId,
    )

    expect(new Set(identifiers).size).toBe(identifiers.length)
  })

  it('keeps all demonstration receipt request bindings unique', () => {
    const identifiers = connectedDemoReceipts.map(
      (receipt) => receipt.requestId,
    )

    expect(new Set(identifiers).size).toBe(identifiers.length)
  })

  it('explicitly identifies simulated Midnight verification', () => {
    expect(
      connectedPreviewEvidence.authorised.proofMode,
    ).toBe(
      'Simulated - genuine verification pending integration',
    )
  })
})
