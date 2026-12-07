/**
 * DeepProof - Verification Result
 * Presentation Regression Tests
 *
 * Frames 14A, 14A-1, 14B and 14D.
 *
 * Tests supplied presentation information
 * without evaluating verification evidence.
 */

import {
  describe,
  expect,
  it,
} from 'vitest'

import {
  fireEvent,
  render,
  screen,
} from '@testing-library/react'

import {
  MemoryRouter,
} from 'react-router'

import {
  VerificationResultPage,
  getProofPresentationLabel,
} from '../../src/pages/VerificationResultPage'

import type {
  VerificationOutcome,
  VerificationResultPresentation,
} from '../../src/pages/VerificationResultPage'

// 1. Example result fixture

const RESULT:
  VerificationResultPresentation = {
    outcome: 'DIRECTLY_AUTHORISED',

    explanation:
      'The expected sender confirmed this example request.',

    requestId: 'DP-TEST-001',

    expectedSender: 'Jamie Chen',

    amount: 'LKR 25,000.00',

    destination:
      'Example account ending in 4821',

    requester: 'Alex Morgan',

    channel: 'Text message',

    requestDescription:
      'Confirm example payment details.',

    directResponse: {
      label: 'Confirmed',

      description:
        'An example direct response was accepted.',

      tone: 'positive',
    },

    corroboration: {
      label: 'Not required',

      description:
        'Direct confirmation takes precedence.',

      tone: 'neutral',
    },

    integrity: {
      label: 'Integrity verified',

      description:
        'The example response matches the request.',

      tone: 'positive',
    },

    deviceValidation: {
      label: 'Trusted device',

      description:
        'The example device was trusted at acceptance.',

      tone: 'positive',
    },

    technical: {
      policyVersion: '1',

      directMidnightRequired: false,

      signatureVerification:
        'Verified - example result',

      historicalDeviceTrust:
        'Trusted at acceptance',

      currentDeviceTrust:
        'Unavailable',

      corroborationProof: {
        verificationMode: null,

        proofVerificationStatus:
          'NOT_APPLICABLE',
      },

      cardanoStatus:
        'Example receipt available',
    },

    receiptStatus: 'available',

    guidance:
      'Review this example verification record.',
  }

// 2. Rendering helper

function renderResult(
  presentation:
    VerificationResultPresentation =
      RESULT,

  initiallyExpanded = false,
) {
  return render(
    <MemoryRouter>
      <VerificationResultPage
        presentation={presentation}
        initiallyExpanded={
          initiallyExpanded
        }
        preview
      />
    </MemoryRouter>,
  )
}

// 3. Result presentation

describe(
  'Verification result presentation',
  () => {
    it(
      'renders Request Details',
      () => {
        renderResult()

        expect(
          screen.getByRole('heading', {
            level: 1,
            name: 'Request Details',
          }),
        ).toBeInTheDocument()
      },
    )

    const outcomes: readonly {
      outcome: VerificationOutcome
      label: string
    }[] = [
      {
        outcome: 'DIRECTLY_AUTHORISED',
        label: 'Directly Authorised',
      },
      {
        outcome: 'REJECTED',
        label: 'Rejected',
      },
      {
        outcome: 'UNVERIFIED',
        label: 'Unverified',
      },
    ]

    for (const item of outcomes) {
      it(
        `renders ${item.outcome}`,
        () => {
          renderResult({
            ...RESULT,

            outcome: item.outcome,
          })

          expect(
            screen.getByRole('heading', {
              name: item.label,
            }),
          ).toBeInTheDocument()
        },
      )
    }

    it(
      'displays locked request information',
      () => {
        renderResult()

        expect(
          screen.getByText('Locked request'),
        ).toBeInTheDocument()

        expect(
          screen.getByText(
            'Request DP-TEST-001',
          ),
        ).toBeInTheDocument()
      },
    )

    it(
      'displays all four verification checks',
      () => {
        renderResult()

        for (const name of [
          'Direct response',
          'Corroboration',
          'Integrity',
          'Device validation',
        ]) {
          expect(
            screen.getByRole('heading', {
              name,
            }),
          ).toBeInTheDocument()
        }
      },
    )

    it(
      'does not offer new decision submission',
      () => {
        renderResult()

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
      },
    )

    it(
      'does not fabricate an unavailable result',
      () => {
        render(
          <MemoryRouter>
            <VerificationResultPage />
          </MemoryRouter>,
        )

        expect(
          screen.getByText(
            'Verification result unavailable',
          ),
        ).toBeInTheDocument()
      },
    )
  },
)

// 4. Technical details

describe(
  'Expanded technical information',
  () => {
    it(
      'starts collapsed by default',
      () => {
        renderResult()

        expect(
          screen.getByRole('button', {
            name: /technical details/i,
          }),
        ).toHaveAttribute(
          'aria-expanded',
          'false',
        )
      },
    )

    it(
      'supports initial expansion',
      () => {
        renderResult(RESULT, true)

        expect(
          screen.getByRole('button', {
            name: /technical details/i,
          }),
        ).toHaveAttribute(
          'aria-expanded',
          'true',
        )

        expect(
          screen.getByRole('heading', {
            name: 'Verification information',
          }),
        ).toBeVisible()
      },
    )

    it(
      'expands and collapses on interaction',
      () => {
        renderResult()

        const toggle =
          screen.getByRole('button', {
            name: /technical details/i,
          })

        fireEvent.click(toggle)

        expect(toggle)
          .toHaveAttribute(
            'aria-expanded',
            'true',
          )

        fireEvent.click(toggle)

        expect(toggle)
          .toHaveAttribute(
            'aria-expanded',
            'false',
          )
      },
    )

    it(
      'keeps proof and receipt information separate',
      () => {
        renderResult(RESULT, true)

        expect(
          screen.getByRole('heading', {
            name: 'Corroboration proof',
          }),
        ).toBeVisible()

        expect(
          screen.getByRole('heading', {
            name: 'Receipt information',
          }),
        ).toBeVisible()
      },
    )
  },
)

// 5. Midnight presentation distinctions

describe(
  'Proof verification labels',
  () => {
    it(
      'identifies genuine Midnight verification',
      () => {
        expect(
          getProofPresentationLabel({
            verificationMode:
              'REAL_MIDNIGHT',

            proofVerificationStatus:
              'VERIFIED',
          }),
        ).toBe(
          'Genuine Midnight verified',
        )
      },
    )

    it(
      'identifies simulated verification',
      () => {
        expect(
          getProofPresentationLabel({
            verificationMode:
              'SIMULATED',

            proofVerificationStatus:
              'VERIFIED',
          }),
        ).toBe(
          'Simulated verification',
        )
      },
    )

    it(
      'identifies local prototype verification',
      () => {
        expect(
          getProofPresentationLabel({
            verificationMode:
              'LOCAL_MIDNIGHT_PROTOTYPE',

            proofVerificationStatus:
              'VERIFIED',
          }),
        ).toBe(
          'Local prototype verification',
        )
      },
    )

    it(
      'does not interpret missing proof as success',
      () => {
        expect(
          getProofPresentationLabel(null),
        ).toBe(
          'Verification information unavailable',
        )
      },
    )

    it(
      'does not claim genuine verification when mode is missing',
      () => {
        expect(
          getProofPresentationLabel({
            verificationMode: null,

            proofVerificationStatus:
              'VERIFIED',
          }),
        ).toBe(
          'Verification mode unavailable',
        )
      },
    )

    it(
      'identifies pending verification',
      () => {
        expect(
          getProofPresentationLabel({
            verificationMode:
              'REAL_MIDNIGHT',

            proofVerificationStatus:
              'PENDING',
          }),
        ).toBe(
          'Verification pending',
        )
      },
    )

    it(
      'identifies rejected proof verification',
      () => {
        expect(
          getProofPresentationLabel({
            verificationMode:
              'REAL_MIDNIGHT',

            proofVerificationStatus:
              'REJECTED',
          }),
        ).toBe(
          'Proof verification rejected',
        )
      },
    )

    it(
      'identifies unavailable verification',
      () => {
        expect(
          getProofPresentationLabel({
            verificationMode: null,

            proofVerificationStatus:
              'UNAVAILABLE',
          }),
        ).toBe(
          'Verification unavailable',
        )
      },
    )

    it(
      'identifies an explicitly non-applicable proof',
      () => {
        expect(
          getProofPresentationLabel({
            verificationMode: null,

            proofVerificationStatus:
              'NOT_APPLICABLE',
          }),
        ).toBe('Not applicable')
      },
    )
  },
)

// 6. Receipt presentation

describe(
  'Receipt availability',
  () => {
    it(
      'enables an available example receipt',
      () => {
        renderResult()

        expect(
          screen.getByRole('button', {
            name: 'View Receipt',
          }),
        ).toBeEnabled()
      },
    )

    it(
      'disables a pending receipt',
      () => {
        renderResult({
          ...RESULT,

          receiptStatus: 'pending',
        })

        expect(
          screen.getByRole('button', {
            name: 'View Receipt',
          }),
        ).toBeDisabled()
      },
    )

    it(
      'does not expose an unavailable verification record',
      () => {
        renderResult({
          ...RESULT,

          outcome: 'UNVERIFIED',

          receiptStatus:
            'unavailable',
        })

        expect(
          screen.getByRole('button', {
            name: 'View Verification Record',
          }),
        ).toBeDisabled()
      },
    )
  },
)