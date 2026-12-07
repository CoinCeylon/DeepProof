/**
 * DeepProof - Independent Frontend Preview
 *
 * Development-only frontend presentation.
 *
 * Contains example information for Person 5
 * screens without accessing protected backend
 * records or performing verification operations.
 */

import { StrictMode } from 'react'

import { createRoot } from 'react-dom/client'

import {
  MemoryRouter,
  Route,
  Routes,
  Link,
  generatePath,
} from 'react-router'

import { AppLayout } from './components/layout/AppLayout'

import { HomePage } from './pages/HomePage'
import { TechnicalOverviewPage } from './pages/TechnicalOverviewPage'
import { CircleRulesPage } from './pages/CircleRulesPage'
import { OnboardingStatusPage } from './pages/OnboardingStatusPage'
import { InboxPage } from './pages/InboxPage'
import { VerificationResultPage } from './pages/VerificationResultPage'
import { ProfilePage } from './pages/ProfilePage'

import type {
  OnboardingPresentation,
} from './pages/OnboardingStatusPage'

import type {
  InboxRecord,
  InboxFilter,
} from './pages/InboxPage'

import type {
  VerificationOutcome,
  VerificationResultPresentation,
} from './pages/VerificationResultPage'

import type {
  ProfilePresentation,
  ProfileDialogType,
} from './pages/ProfilePage'

import {
  useNavigate,
  useParams,
} from 'react-router'

import {
  SenderReviewPage,
} from './pages/SenderReviewPage'

import type {
  SenderReviewPresentation,
  SenderReviewDialog,
} from './pages/SenderReviewPage'

import { ROUTES } from './routes/paths'

import './index.css'

// 1. Supported independent preview frames

const SUPPORTED_FRAMES = [
  'home',
  'technical',
  '07',
  '11A',
  '11C',
  '11D',
  '14A',
  '12',
  '12A',
  '12B',
  '14B',
  '14D',
  '16C',
  '18',
  '18A',
  '18B',
  '18C',
] as const

type PreviewFrame =
  (typeof SUPPORTED_FRAMES)[number]

// 2. Onboarding example information

const ONBOARDING_PREVIEW:
  OnboardingPresentation = {
    circleName: 'My Trusted Circle',

    membership: {
      label: 'Awaiting approval',

      description:
        'Your membership request is awaiting administrator approval.',

      tone: 'pending',
    },

    device: {
      label: 'Registered, trust pending',

      description:
        'Your device is registered and awaiting approval from your trusted circle.',

      tone: 'pending',
    },

    credential: {
      label: 'Not provisioned',

      description:
        'Your verification credential has not yet been prepared. You need a valid credential to provide supporting responses.',

      tone: 'neutral',
    },

    access: {
      label: 'Verification restricted',

      description:
        'Verification requests and responses are unavailable until your membership and device approval requirements are satisfied.',

      tone: 'restricted',
    },

    canContinue: false,

    canRetryProvisioning: false,
  }

// 3. Frame 11A - Pending direct requests

const PENDING_REQUESTS:
  readonly InboxRecord[] = [
    {
      id: 'DP-1040',

      requester: 'Jamie Chen',

      title: 'Bank details confirmation',

      summary:
        'Confirm the account for our next payment.',

      category: 'direct',

      status: 'Pending',

      timeRemaining: '08:32',
    },
    {
      id: 'DP-1041',

      requester: 'Morgan Ellis',

      title: 'Document access',

      summary:
        'Confirm the request to share the contract.',

      category: 'direct',

      status: 'Pending',

      timeRemaining: '06:15',
    },
  ]

// 4. Frame 11C - Completed activity

const COMPLETED_REQUESTS:
  readonly InboxRecord[] = [
    {
      id: 'DP-1037',

      requester: 'Jamie Chen',

      title: 'Bank details confirmation',

      summary:
        'Confirm the account for our next payment.',

      category: 'direct',

      status: 'Completed',

      response: 'Confirmed',
    },
    {
      id: 'DP-1038',

      requester: 'Morgan Ellis',

      title: 'Document access',

      summary:
        'Confirm the request to share the contract.',

      category: 'direct',

      status: 'Completed',

      response: 'Confirmed',
    },
    {
      id: 'DP-1039',

      requester: 'Alex Morgan',

      title: 'Payment request',

      summary:
        'Confirm the payment request.',

      category: 'direct',

      status: 'Completed',

      response: 'Rejected',
    },
  ]

// 5. Frame 11D - Cancelled activity

const CANCELLED_REQUEST:
  InboxRecord = {
    id: 'DP-1042',

    requester: 'Jamie Chen',

    title: 'Payment details confirmation',

    summary:
      'Confirm the payment information.',

    category: 'direct',

    status: 'Cancelled',

    response: 'No response recorded',

    cancelledAt: '10:05 UTC',
  }

// 6. Alternate corroboration examples

const CORROBORATION_REQUESTS:
  readonly InboxRecord[] = [
    {
      id: 'DP-1050',

      requester: 'Jamie Chen',

      title: 'Bank details confirmation',

      summary:
        'Confirm the account for our next payment.',

      category: 'corroboration',

      status: 'Pending',

      timeRemaining: '08:32',
    },
    {
      id: 'DP-1051',

      requester: 'Morgan Ellis',

      title: 'Document access',

      summary:
        'Confirm the request to share the contract.',

      category: 'corroboration',

      status: 'Pending',

      timeRemaining: '11:05',
    },
    {
      id: 'DP-1052',

      requester: 'Jamie Chen',

      title: 'Bank details confirmation',

      summary:
        'Confirm the account for our next payment.',

      category: 'corroboration',

      status: 'Completed',

      response: 'Recorded',
    },
    {
      id: 'DP-1053',

      requester: 'Morgan Ellis',

      title: 'Document access',

      summary:
        'Confirm the request to share the contract.',

      category: 'corroboration',

      status: 'Completed',

      response: 'Recorded',
    },
  ]

// 7. Frame 14A - Directly Authorised

const AUTHORISED_RESULT:
  VerificationResultPresentation = {
    outcome: 'DIRECTLY_AUTHORISED',

    explanation:
      'The expected sender confirmed this request using a trusted registered device.',

    requestId: 'DP-1040',

    expectedSender: 'Jamie Chen',

    amount: 'LKR 25,000.00',

    destination:
      'Example bank account ending in 4821',

    requester: 'Alex Morgan',

    channel: 'Text message',

    requestDescription:
      'Confirm the payment details before transferring funds.',

    directResponse: {
      label: 'Confirmed',

      description:
        'A valid confirmation from the expected sender was accepted.',

      tone: 'positive',
    },

    corroboration: {
      label: 'Not required',

      description:
        'Direct sender confirmation takes precedence over supporting responses.',

      tone: 'neutral',
    },

    integrity: {
      label: 'Integrity verified',

      description:
        'The accepted response matches the locked request information.',

      tone: 'positive',
    },

    deviceValidation: {
      label: 'Trusted device',

      description:
        'The responding device satisfied the applicable trust requirements when the response was accepted.',

      tone: 'positive',
    },

    technical: {
      policyVersion: '1',

      outcomeReasonCode:
        'Example accepted sender confirmation',

      signatureVerification:
        'Verified - example result',

      requestIntegrity:
        'Matched - example result',

      historicalDeviceTrust:
        'Trusted at acceptance',

      currentDeviceTrust:
        'Unavailable',

      acceptedAt:
        '2026-12-04T10:05:00Z',

      directMidnightRequired: false,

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
      'The expected sender authorised this specific request. Review the details carefully before taking further action. Verification does not guarantee that an external transaction is safe.',
  }

// 8. Frame 14B - Rejected

const REJECTED_RESULT:
  VerificationResultPresentation = {
    ...AUTHORISED_RESULT,

    outcome: 'REJECTED',

    requestId: 'DP-1039',

    explanation:
      'The expected sender rejected this request. The request has not been authorised.',

    directResponse: {
      label: 'Rejected',

      description:
        'A valid rejection from the expected sender was accepted.',

      tone: 'negative',
    },

    corroboration: {
      label: 'Does not override rejection',

      description:
        'Supporting responses cannot override a valid direct sender rejection.',

      tone: 'neutral',
    },

    integrity: {
      label: 'Integrity verified',

      description:
        'The accepted rejection matches the locked request information.',

      tone: 'positive',
    },

    deviceValidation: {
      label: 'Trusted device',

      description:
        'The responding device satisfied the applicable trust requirements when the rejection was accepted.',

      tone: 'positive',
    },

    technical: {
      policyVersion: '1',

      outcomeReasonCode:
        'Example accepted sender rejection',

      signatureVerification:
        'Verified - example result',

      requestIntegrity:
        'Matched - example result',

      historicalDeviceTrust:
        'Trusted at acceptance',

      currentDeviceTrust:
        'Unavailable',

      acceptedAt:
        '2026-12-04T10:08:00Z',

      directMidnightRequired: false,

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
      'Do not proceed based on this request. Contact the expected sender through a trusted communication channel if further clarification is required.',
  }

// 9. Frame 14D - Unverified

const UNVERIFIED_RESULT:
  VerificationResultPresentation = {
    ...AUTHORISED_RESULT,

    outcome: 'UNVERIFIED',

    requestId: 'DP-1043',

    explanation:
      'The request did not receive sufficient accepted verification evidence.',

    directResponse: {
      label: 'No accepted response',

      description:
        'No valid direct sender confirmation or rejection was accepted.',

      tone: 'warning',
    },

    corroboration: {
      label: 'Insufficient corroboration',

      description:
        'The required supporting evidence was not established.',

      tone: 'warning',
    },

    integrity: {
      label: 'Not established',

      description:
        'Accepted response integrity could not be established from the available evidence.',

      tone: 'neutral',
    },

    deviceValidation: {
      label: 'Not established',

      description:
        'No accepted responding device information is available for this result.',

      tone: 'neutral',
    },

    technical: {
      policyVersion: '1',

      outcomeReasonCode:
        'Example insufficient verification evidence',

      signatureVerification:
        'Unavailable',

      requestIntegrity:
        'Unavailable',

      historicalDeviceTrust:
        'Unavailable',

      currentDeviceTrust:
        'Unavailable',

      directMidnightRequired: false,

      corroborationProof: null,

      cardanoStatus:
        'Unavailable',
    },

    receiptStatus: 'unavailable',

    guidance:
      'This request has not been verified. Do not treat the absence of a rejection as authorisation. Contact the expected sender through a trusted channel before proceeding.',
  }

// 10. Outcome preview lookup

const RESULT_PREVIEWS:
  Record<
    VerificationOutcome,
    VerificationResultPresentation
  > = {
    DIRECTLY_AUTHORISED:
      AUTHORISED_RESULT,

    REJECTED:
      REJECTED_RESULT,

    UNVERIFIED:
      UNVERIFIED_RESULT,
  }

// 11. Frame 18 - Profile example information

const PROFILE_PREVIEW:
  ProfilePresentation = {
    fullName: 'Alex Morgan',

    email: 'alex.morgan@example.com',

    credentialStatus: 'READY',

    canEditProfile: true,

    canChangePassword: true,
  }

// 12. Read the requested preview frame

const params =
  new URLSearchParams(
    window.location.search,
  )

const requestedFrame =
  params.get('frame') ?? 'home'

function isSupportedFrame(
  value: string,
): value is PreviewFrame {
  return SUPPORTED_FRAMES.some(
    frame => frame === value,
  )
}

const frame: PreviewFrame | null =
  isSupportedFrame(requestedFrame)
    ? requestedFrame
    : null

// 13. Frame categories

const isInbox =
  frame === '11A' ||
  frame === '11C' ||
  frame === '11D'

const isOutcome =
  frame === '14A' ||
  frame === '14B' ||
  frame === '14D'

const isProfile =
  frame === '18' ||
  frame === '18A' ||
  frame === '18B' ||
  frame === '18C'

// 14. Select the outcome

const selectedOutcome:
  VerificationOutcome =
    frame === '14B'
      ? 'REJECTED'
      : frame === '14D'
        ? 'UNVERIFIED'
        : 'DIRECTLY_AUTHORISED'

const resultPresentation =
  RESULT_PREVIEWS[selectedOutcome]

// 15. Select the initial Profile popup

const initialProfileDialog:
  ProfileDialogType | undefined =
    frame === '18A'
      ? 'edit'
      : frame === '18B'
        ? 'password'
        : frame === '18C'
          ? 'logout'
          : undefined

// 16. Select Inbox status and records

const inboxFilter:
  InboxFilter =
    frame === '11C' ||
    frame === '11D'
      ? 'completed'
      : 'pending'

const inboxRecords:
  readonly InboxRecord[] =
    frame === '11C'
      ? [
          ...PENDING_REQUESTS,
          ...COMPLETED_REQUESTS,
          ...CORROBORATION_REQUESTS,
        ]
      : [
          ...PENDING_REQUESTS,
          ...COMPLETED_REQUESTS,
          CANCELLED_REQUEST,
          ...CORROBORATION_REQUESTS,
        ]

// 17. Initial internal navigation path

const resultPath =
  generatePath(
    ROUTES.REQUEST_DETAILS,
    {
      requestId:
        resultPresentation.requestId,
    },
  )

const isSenderReview =
  frame === '12' ||
  frame === '12A' ||
  frame === '12B'

const initialSenderDialog:
  SenderReviewDialog | undefined =
    frame === '12A'
      ? 'confirm'
      : frame === '12B'
        ? 'reject'
        : undefined

const senderReviewPath =
  generatePath(
    ROUTES.DIRECT_REVIEW,
    {
      challengeId: 'DP-1040',
    },
  )

const initialPath =
  frame === 'technical'
    ? ROUTES.HOW_IT_WORKS
    : isInbox
    ? ROUTES.INBOX
    : isSenderReview
      ? senderReviewPath
      : isOutcome
      ? resultPath
      : isProfile
        ? ROUTES.PROFILE
        : frame === '07'
          ? ROUTES.ONBOARDING_STATUS
          : frame === '16C'
            ? ROUTES.CIRCLE_RULES
            : frame === 'home'
              ? ROUTES.ROOT
              : '/preview-unavailable'

// 18. Unsupported preview destinations

function PreviewUnavailable() {
  return (
    <section
      style={{
        padding: 'var(--dp-space-8)',
      }}
    >
      <h1>
        Screen not included in this preview
      </h1>

      <p>
        This independent preview contains
        the currently implemented frontend
        screens.
      </p>

      <Link
        to={
          frame === null
            ? ROUTES.ROOT
            : initialPath
        }
      >
        Return to preview
      </Link>
    </section>
  )
}

// 19. Independent preview application

// Sender Review preview route.
//
// Resolve the actual selected example record.
// Never treat an unknown ID as another request.

function SenderReviewPreviewRoute() {
  const { challengeId } = useParams()

  const record =
    PENDING_REQUESTS.find(
      item => item.id === challengeId,
    )

  if (!record) {
    return (
      <SenderReviewPage
        key={challengeId ?? 'unavailable'}
        preview
      />
    )
  }

  const paymentRequest =
    record.id === 'DP-1040'

  const presentation:
    SenderReviewPresentation = {
      requestId: record.id,

      // Local example identifier only.
      challengeId: record.id,

      requesterName: record.requester,

      expectedSenderName: 'Taylor Reed',

      requestType: record.title,

      channel: 'Text message',

      amount: paymentRequest
        ? 'USD 4,850.00'
        : 'Amount not applicable',

      destination: paymentRequest
        ? 'Northbridge Supplies'
        : 'Example contract document',

      description: record.summary,

      deviceName:
        'Taylor Reed - Registered device',

      deviceRequirement:
        'Example circle-trusted responding device.',

      timeRemaining:
        record.timeRemaining ?? 'Unavailable',

      expiresAt:
        'Example expiry time - 10:25 UTC',

      canRespond: true,

      state: 'ready',
    }

  return (
    <SenderReviewPage
      key={record.id}
      presentation={presentation}
      {...(
        initialSenderDialog
          ? {
              initialDialog:
                initialSenderDialog,
            }
          : {}
      )}
      preview
    />
  )
}

// Keep Inbox navigation independent from
// the production authentication guards.

function InboxPreviewRoute() {
  const navigate = useNavigate()

  function reviewDirect(
    record: InboxRecord,
  ) {
    navigate(
      generatePath(
        ROUTES.DIRECT_REVIEW,
        {
          challengeId: record.id,
        },
      ),
    )
  }

  return (
    <InboxPage
      records={inboxRecords}
      initialFilter={inboxFilter}
      preview
      onReviewDirect={reviewDirect}
    />
  )
}

export function LocalPreview() {
  return (
    <>
      <div
        style={{
          padding: 'var(--dp-space-2)',

          background: 'var(--dp-bg-subtle)',

          color: 'var(--dp-text-secondary)',

          fontFamily: 'var(--dp-font-body)',

          fontSize: 'var(--dp-text-xs)',

          lineHeight: 'var(--dp-leading-normal)',

          textAlign: 'center',
        }}
      >
        Development preview
        {' - '}
        Example information only
      </div>

      <MemoryRouter
        initialEntries={[initialPath]}
      >
        <Routes>
          {/* 20. Homepage */}

          <Route
            path={ROUTES.ROOT}
            element={<HomePage />}
          />

          <Route
            path={ROUTES.HOW_IT_WORKS}
            element={<TechnicalOverviewPage />}
          />

          {/* 21. Shared authenticated-style layout */}

          <Route element={<AppLayout />}>
            {/* Frame 07 */}

            <Route
              path={ROUTES.ONBOARDING_STATUS}
              element={
                <OnboardingStatusPage
                  presentation={
                    ONBOARDING_PREVIEW
                  }
                />
              }
            />

            {/* Frames 11A, 11C and 11D */}

            <Route
              path={ROUTES.INBOX}
              element={<InboxPreviewRoute />}
            />

            <Route
              path={ROUTES.DIRECT_REVIEW}
              element={
                <SenderReviewPreviewRoute />
              }
            />

            {/* Frames 14A, 14B and 14D */}

            <Route
              path={ROUTES.REQUEST_DETAILS}
              element={
                <VerificationResultPage
                  key={selectedOutcome}
                  presentation={
                    resultPresentation
                  }
                  initiallyExpanded={false}
                  preview
                />
              }
            />

            {/* Frame 16C */}

            <Route
              path={ROUTES.CIRCLE_RULES}
              element={<CircleRulesPage />}
            />

            {/* Frames 18, 18A, 18B and 18C */}

            <Route
              path={ROUTES.PROFILE}
              element={
                <ProfilePage
                  presentation={
                    PROFILE_PREVIEW
                  }
                  {...(
                    initialProfileDialog
                      ? {
                          initialDialog:
                            initialProfileDialog,
                        }
                      : {}
                  )}
                  preview
                />
              }
            />

            {/* Other members' unfinished screens */}

            <Route
              path="*"
              element={
                <PreviewUnavailable />
              }
            />
          </Route>
        </Routes>
      </MemoryRouter>
    </>
  )
}

// 22. Development-only entry point

if (import.meta.env.DEV) {
  createRoot(
    document.getElementById('root')!,
  ).render(
    <StrictMode>
      <LocalPreview />
    </StrictMode>,
  )
}