/**
 * DeepProof - Sender Review React Tests
 *
 * Frame 12 presentation and eligibility.
 * Native dialog interactions are tested
 * separately in Chromium.
 */

import {
  describe,
  expect,
  it,
} from 'vitest'

import {
  render,
  screen,
} from '@testing-library/react'

import { MemoryRouter } from 'react-router'

import {
  SenderReviewPage,
  canReviewRespond,
} from '../../src/pages/SenderReviewPage'

import type {
  SenderReviewPresentation,
  SenderReviewState,
} from '../../src/pages/SenderReviewPage'

// 1. Example presentation fixture

const REVIEW:
  SenderReviewPresentation = {
    requestId: 'DP-1040',

    challengeId: 'ch_example',

    requesterName: 'Jamie Chen',

    expectedSenderName: 'Taylor Reed',

    requestType:
      'Bank details confirmation',

    channel: 'Text message',

    amount: 'USD 4,850.00',

    destination:
      'Northbridge Supplies',

    description:
      'Confirm the account for our next payment.',

    deviceName:
      'Taylor Reed - Registered device',

    deviceRequirement:
      'Example circle-trusted responding device.',

    timeRemaining: '08:32',

    expiresAt: '10:25 UTC',

    canRespond: true,

    state: 'ready',
  }

// 2. Rendering helper

function renderReview(
  presentation:
    SenderReviewPresentation =
      REVIEW,

  preview = true,
) {
  return render(
    <MemoryRouter>
      <SenderReviewPage
        presentation={presentation}
        preview={preview}
      />
    </MemoryRouter>,
  )
}

// 3. Read-only request presentation

describe(
  'Sender Review presentation',
  () => {
    it(
      'renders the Review Request heading',
      () => {
        renderReview()

        expect(
          screen.getByRole('heading', {
            level: 1,
            name: 'Review Request',
          }),
        ).toBeInTheDocument()
      },
    )

    it(
      'shows the locked request identifier',
      () => {
        renderReview()

        expect(
          screen.getByText(
            'Request DP-1040',
          ),
        ).toBeInTheDocument()

        expect(
          screen.getByText(
            'Locked request',
          ),
        ).toBeInTheDocument()
      },
    )

    it(
      'identifies the correct participants',
      () => {
        renderReview()

        expect(
          screen.getByRole('heading', {
            name:
              'Jamie Chen to Taylor Reed',
          }),
        ).toBeInTheDocument()
      },
    )

    it(
      'displays the supplied amount',
      () => {
        renderReview()

        expect(
          screen.getByText(
            'USD 4,850.00',
          ),
        ).toBeInTheDocument()
      },
    )

    it(
      'displays the supplied destination',
      () => {
        renderReview()

        expect(
          screen.getByText(
            'Northbridge Supplies',
          ),
        ).toBeInTheDocument()
      },
    )

    it(
      'does not make locked fields editable',
      () => {
        renderReview()

        expect(
          screen.queryByRole('textbox'),
        ).not.toBeInTheDocument()
      },
    )

    it(
      'shows the responding device',
      () => {
        renderReview()

        expect(
          screen.getByRole('heading', {
            name: 'Response Device',
          }),
        ).toBeInTheDocument()

        expect(
          screen.getByText(
            REVIEW.deviceName,
          ),
        ).toBeInTheDocument()
      },
    )

    it(
      'shows the supplied countdown',
      () => {
        renderReview()

        expect(
          screen.getByText('08:32'),
        ).toBeInTheDocument()
      },
    )

    it(
      'shows the supplied expiry',
      () => {
        renderReview()

        expect(
          screen.getByText(
            'Expires: 10:25 UTC',
          ),
        ).toBeInTheDocument()
      },
    )

    it(
      'provides a link back to Inbox',
      () => {
        renderReview()

        expect(
          screen.getByRole('link', {
            name: 'Back to Inbox',
          }),
        ).toHaveAttribute(
          'href',
          '/inbox',
        )
      },
    )
  },
)

// 4. Decision eligibility

describe(
  'Sender response eligibility',
  () => {
    it(
      'permits eligible local preview actions',
      () => {
        renderReview()

        expect(
          screen.getByRole('button', {
            name: 'Confirm',
          }),
        ).toBeEnabled()

        expect(
          screen.getByRole('button', {
            name: 'Reject',
          }),
        ).toBeEnabled()
      },
    )

    it(
      'disables actions when eligibility is absent',
      () => {
        renderReview({
          ...REVIEW,

          canRespond: false,
        })

        expect(
          screen.getByRole('button', {
            name: 'Confirm',
          }),
        ).toBeDisabled()

        expect(
          screen.getByRole('button', {
            name: 'Reject',
          }),
        ).toBeDisabled()
      },
    )

    it(
      'does not enable real submissions',
      () => {
        renderReview(REVIEW, false)

        expect(
          screen.getByRole('button', {
            name: 'Confirm',
          }),
        ).toBeDisabled()

        expect(
          screen.getByRole('button', {
            name: 'Reject',
          }),
        ).toBeDisabled()
      },
    )

    it(
      'requires authoritative ready state and eligibility',
      () => {
        expect(
          canReviewRespond(REVIEW),
        ).toBe(true)

        expect(
          canReviewRespond({
            ...REVIEW,

            canRespond: false,
          }),
        ).toBe(false)

        expect(
          canReviewRespond(undefined),
        ).toBe(false)
      },
    )
  },
)

// 5. Alternative lifecycle states

describe(
  'Sender Review lifecycle states',
  () => {
    const STATES: readonly {
      state: SenderReviewState
      heading: string
    }[] = [
      {
        state: 'processing',
        heading: 'Processing',
      },
      {
        state: 'accepted',
        heading: 'Response accepted',
      },
      {
        state: 'failed',
        heading: 'Response not accepted',
      },
      {
        state: 'uncertain',
        heading: 'Acceptance unknown',
      },
      {
        state: 'expired',
        heading: 'Request expired',
      },
      {
        state: 'cancelled',
        heading: 'Request cancelled',
      },
      {
        state: 'restricted',
        heading: 'Response unavailable',
      },
      {
        state: 'unavailable',
        heading: 'Review unavailable',
      },
    ]

    for (const item of STATES) {
      it(
        `renders ${item.state} without new decision actions`,
        () => {
          renderReview({
            ...REVIEW,

            state: item.state,
          })

          expect(
            screen.getByRole('heading', {
              name: item.heading,
            }),
          ).toBeInTheDocument()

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

          expect(
            canReviewRespond({
              ...REVIEW,

              state: item.state,
            }),
          ).toBe(false)
        },
      )
    }

    it(
      'displays zero remaining time for an expired request',
      () => {
        renderReview({
          ...REVIEW,

          state: 'expired',
        })

        expect(
          screen.getByText('00:00'),
        ).toBeInTheDocument()
      },
    )

    it(
      'does not enable unsupported status reconciliation',
      () => {
        renderReview({
          ...REVIEW,

          state: 'uncertain',
        })

        expect(
          screen.getByRole('button', {
            name: 'Check Status',
          }),
        ).toBeDisabled()
      },
    )

    it(
      'does not enable automatic submission retry',
      () => {
        renderReview({
          ...REVIEW,

          state: 'failed',
        })

        expect(
          screen.getByRole('button', {
            name: 'Recheck eligibility',
          }),
        ).toBeDisabled()
      },
    )

    it(
      'preserves an accepted response as read-only',
      () => {
        renderReview({
          ...REVIEW,

          state: 'accepted',

          acceptedDecision:
            'CONFIRMED',
        })

        expect(
          screen.getByText(
            'Response: Confirmed',
          ),
        ).toBeInTheDocument()

        expect(
          screen.getByRole('button', {
            name: 'View Response',
          }),
        ).toBeEnabled()
      },
    )

    it(
      'does not fabricate missing review information',
      () => {
        render(
          <MemoryRouter>
            <SenderReviewPage />
          </MemoryRouter>,
        )

        expect(
          screen.getByText(
            'Review unavailable',
            { exact: true },
          ),
        ).toBeInTheDocument()

        expect(
          screen.queryByRole('button', {
            name: 'Confirm',
          }),
        ).not.toBeInTheDocument()
      },
    )
  },
)

// 6. Separation from Midnight and outcomes

describe(
  'Direct sender scope',
  () => {
    it(
      'does not require Midnight proof generation',
      () => {
        renderReview()

        expect(
          screen.queryByRole('button', {
            name: /generate proof/i,
          }),
        ).not.toBeInTheDocument()

        expect(
          screen.queryByRole('button', {
            name: /retry provisioning/i,
          }),
        ).not.toBeInTheDocument()
      },
    )

    it(
      'does not display a premature verification outcome',
      () => {
        renderReview()

        expect(
          screen.queryByRole('heading', {
            name: 'Directly Authorised',
          }),
        ).not.toBeInTheDocument()

        expect(
          screen.queryByRole('button', {
            name: 'View Receipt',
          }),
        ).not.toBeInTheDocument()
      },
    )
  },
)