if (typeof HTMLDialogElement.prototype.showModal !== 'function') {
  Object.defineProperty(
    HTMLDialogElement.prototype,
    'showModal',
    {
      configurable: true,
      writable: true,
      value: function (this: HTMLDialogElement) {
        this.setAttribute('open', '')
      },
    },
  )
}

if (typeof HTMLDialogElement.prototype.close !== 'function') {
  Object.defineProperty(
    HTMLDialogElement.prototype,
    'close',
    {
      configurable: true,
      writable: true,
      value: function (this: HTMLDialogElement) {
        this.removeAttribute('open')
        this.dispatchEvent(new Event('close'))
      },
    },
  )
}

import {
  cleanup,
  act,
  waitFor,
  fireEvent,
  render,
  screen,
} from '@testing-library/react'

import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  MemoryRouter,
  Route,
  Routes,
} from 'react-router'

import {
  ConsolidatedCorroborationReviewPage,
} from '../../src/pages/ConsolidatedCorroborationReviewPage'

import type {
  CorroborationOpportunity,
} from '../../src/services/corroborationQueryApi'

const mocks = vi.hoisted(() => ({
  auth: vi.fn(),
  review: vi.fn(),
  credential: vi.fn(),
  reviewRefresh: vi.fn(),
  credentialRefresh: vi.fn(),
  execute: vi.fn(),
  recover: vi.fn(),
}))

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: mocks.auth,
}))

vi.mock('../../src/hooks/useCorroborationQueries', () => ({
  useCorroborationReview: mocks.review,
  useCorroborationOpportunities: vi.fn(),
}))

vi.mock('../../src/hooks/useCredentialStatus', () => ({
  useCredentialStatus: mocks.credential,
}))

import {
  getCorroborationAttempt,
} from '../../src/services/corroborationAttemptGuard'

import type {
  CorroborationPendingAttempt,
  CorroborationWorkflowContext,
} from '../../src/services/corroborationSubmissionWorkflow'

import type {
  CorroborationAcceptance,
} from '../../src/services/corroborationAcceptanceContract'

vi.mock(
  '../../src/services/corroborationSubmissionWorkflow',
  () => ({
    executeCorroborationWorkflow: mocks.execute,
  }),
)

vi.mock(
  '../../src/services/corroborationAcceptanceApi',
  () => ({
    recoverCorroborationAcceptance: mocks.recover,
  }),
)

import type {
  CorroborationResponse,
} from '../../src/services/corroborationReadinessApi'

const requestId =
  'req_1898e038-453f-4cb0-a95e-5aa836ec0530'

const identity = {
  userId: 'usr_corroborator',
  deviceId: 'dev_corroborator',
  memberId: 'mem_corroborator',
  circleId: 'circle_test',
  simulated: false,
  membershipStatus: 'ACTIVE',
  deviceStatus: 'ACTIVE',
  circleTrustStatus: 'TRUSTED',
  verificationAccessGranted: true,
}

let record: CorroborationOpportunity

function account(overrides = {}) {
  return {
    identity,
    isAuthenticated: true,
    sessionVersion: 1,
    apiClient: { request: vi.fn() },
    sessionSignal: new AbortController().signal,
    ...overrides,
  }
}

function review(data: unknown = record) {
  return {
    state: {
      status: 'success',
      data,
    },
    refresh: mocks.reviewRefresh,
  }
}

function credential(overrides = {}) {
  return {
    phase: 'ready',
    data: {
      ready: true,
      status: 'READY',
      expiresAt: new Date(
        Date.now() + 3600000,
      ).toISOString().replace(/\.\d{3}Z$/, 'Z'),
    },
    refresh: mocks.credentialRefresh,
    ...overrides,
  }
}

function view(id = requestId) {
  return (
    <MemoryRouter
      initialEntries={[`/review/${id}`]}
    >
      <Routes>
        <Route
          path="/review/:requestId"
          element={
            <ConsolidatedCorroborationReviewPage />
          }
        />
      </Routes>
    </MemoryRouter>
  )
}

function assertHidden() {
  expect(
    screen.queryByText('Locked Request Details'),
  ).not.toBeInTheDocument()

  expect(
    screen.queryByText('Name unavailable'),
  ).not.toBeInTheDocument()

  expect(
    screen.queryByRole('button', {
      name: 'Supports Request',
    }),
  ).not.toBeInTheDocument()
}

function assertDisabled() {
  expect(
    screen.getByRole('button', {
      name: 'Supports Request',
    }),
  ).toBeDisabled()

  expect(
    screen.getByRole('button', {
      name: 'Raises Concern',
    }),
  ).toBeDisabled()
}

beforeEach(() => {
  vi.clearAllMocks()
  mocks.execute.mockReset()
  mocks.recover.mockReset()

  record = {
    requestId,
    requesterId: 'usr_requester_private',
    expectedSenderId: 'usr_expected_sender',
    requestType: 'money',
    amountMinor: 10000,
    currency: 'LKR',
    createdAt: new Date(
      Date.now() - 60000,
    ).toISOString().replace(/\.\d{3}Z$/, 'Z'),
    expiresAt: new Date(
      Date.now() + 540000,
    ).toISOString().replace(/\.\d{3}Z$/, 'Z'),
    policyVersion: 1,
    eligible: true,
  }

  mocks.auth.mockReturnValue(account())
  mocks.review.mockReturnValue(review())
  mocks.credential.mockReturnValue(credential())
})

afterEach(() => {
  cleanup()
})

describe('production corroboration review', () => {
  it('renders authorised request information', () => {
    render(view())

    expect(
      screen.getByText('Locked Request Details'),
    ).toBeInTheDocument()

    expect(
      screen.getAllByText('Name unavailable')[0],
    ).toBeInTheDocument()

    expect(
      screen.getByText('Expected Sender').parentElement!.querySelector('dd'),
    ).toHaveTextContent('Name unavailable')

    expect(
      screen.getByText('Requester').parentElement!.querySelector('dd'),
    ).toHaveTextContent('Name unavailable')

    expect(
      screen.queryAllByText('usr_expected_sender'),
    ).toHaveLength(0)

    expect(
      screen.queryAllByText('usr_requester_private'),
    ).toHaveLength(0)

    expect(
      screen.getByText('Valid credential'),
    ).toBeInTheDocument()

    expect(mocks.review).toHaveBeenCalledWith(requestId)

    expect(
      screen.getByRole('button', {
        name: 'Supports Request',
      }),
    ).toBeEnabled()

    expect(
      screen.getByRole('button', {
        name: 'Raises Concern',
      }),
    ).toBeEnabled()
  })

  it.each([
    ['Supports Request', 'Submit supporting response?'],
    ['Raises Concern', 'Submit concern?'],
  ])('opens the correct confirmation for %s', (action, title) => {
    render(view())

    fireEvent.click(
      screen.getByRole('button', {
        name: action,
      }),
    )

    expect(
      screen.getByRole('dialog'),
    ).toBeInTheDocument()

    expect(
      screen.getByText(title),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: 'Submit Response',
      }),
    ).toBeEnabled()
  })

  it('cancels confirmation without submitting a response', () => {
    render(view())

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Supports Request',
      }),
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Cancel',
      }),
    )

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: 'Supports Request',
      }),
    ).toBeEnabled()

    expect(
      screen.queryByText('Response Accepted'),
    ).not.toBeInTheDocument()
  })

  it('invalidates an open confirmation after credential revocation', () => {
    const { rerender } = render(view())

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Supports Request',
      }),
    )

    expect(
      screen.getByRole('dialog'),
    ).toBeInTheDocument()

    mocks.credential.mockReturnValue(credential({
      data: {
        ready: false,
        status: 'REVOKED',
        expiresAt: null,
      },
    }))

    rerender(view())

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()

    assertDisabled()
  })

  it('invalidates an open confirmation after session invalidation', () => {
    const { rerender } = render(view())

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Raises Concern',
      }),
    )

    expect(
      screen.getByRole('dialog'),
    ).toBeInTheDocument()

    mocks.auth.mockReturnValue(account({
      identity: null,
      isAuthenticated: false,
      sessionVersion: 2,
    }))

    rerender(view())

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()

    assertHidden()
  })

  it.each([
    ['unauthenticated', { isAuthenticated: false }],
    ['missing identity', { identity: null }],
    ['simulated account', {
      identity: { ...identity, simulated: true },
    }],
    ['inactive membership', {
      identity: {
        ...identity,
        membershipStatus: 'SUSPENDED',
      },
    }],
    ['inactive device', {
      identity: {
        ...identity,
        deviceStatus: 'REVOKED',
      },
    }],
    ['untrusted device', {
      identity: {
        ...identity,
        circleTrustStatus: 'UNTRUSTED',
      },
    }],
    ['verification access refused', {
      identity: {
        ...identity,
        verificationAccessGranted: false,
      },
    }],
  ])('hides request data for %s', (_label, overrides) => {
    mocks.auth.mockReturnValue(account(overrides))

    render(view())

    assertHidden()
  })

  it.each([
    'userId',
    'deviceId',
    'circleId',
    'memberId',
  ])('rejects a missing account identifier: %s', field => {
    mocks.auth.mockReturnValue(account({
      identity: {
        ...identity,
        [field]: null,
      },
    }))

    render(view())

    assertHidden()
  })

  it('rejects an aborted session', () => {
    const controller = new AbortController()

    controller.abort()

    mocks.auth.mockReturnValue(account({
      sessionSignal: controller.signal,
    }))

    render(view())

    assertHidden()
  })

  it.each([
    'requesterId',
    'expectedSenderId',
  ])('excludes the request participant: %s', field => {
    mocks.review.mockReturnValue(review({
      ...record,
      [field]: identity.userId,
    }))

    render(view())

    assertHidden()
  })

  it('rejects a review for another request', () => {
    mocks.review.mockReturnValue(review({
      ...record,
      requestId: 'req_other',
    }))

    render(view())

    assertHidden()
  })

  it('rejects an expired request', () => {
    mocks.review.mockReturnValue(review({
      ...record,
      expiresAt: new Date(
        Date.now() - 1000,
      ).toISOString().replace(/\.\d{3}Z$/, 'Z'),
    }))

    render(view())

    assertHidden()
  })

  it.each([
    'idle',
    'loading',
    'error',
  ])('hides request data during retrieval state %s', status => {
    mocks.review.mockReturnValue({
      state: {
        status,
        data: record,
        error: new Error('PRIVATE_BACKEND_ERROR'),
      },
      refresh: mocks.reviewRefresh,
    })

    render(view())

    assertHidden()

    expect(
      screen.queryByText('PRIVATE_BACKEND_ERROR'),
    ).not.toBeInTheDocument()
  })

  it.each([
    ['loading', { phase: 'loading' }],
    ['error', { phase: 'error' }],
    ['missing', {
      data: {
        ready: false,
        status: 'MISSING',
        expiresAt: null,
      },
    }],
    ['revoked', {
      data: {
        ready: false,
        status: 'REVOKED',
        expiresAt: null,
      },
    }],
    ['expired', {
      data: {
        ready: true,
        status: 'READY',
        expiresAt: '2000-01-01T00:00:00Z',
      },
    }],
    ['inconsistent ready flag', {
      data: {
        ready: false,
        status: 'READY',
        expiresAt: '2099-01-01T00:00:00Z',
      },
    }],
    ['missing expiry', {
      data: {
        ready: true,
        status: 'READY',
        expiresAt: null,
      },
    }],
  ])('does not claim valid credentials for %s', (_label, overrides) => {
    mocks.credential.mockReturnValue(
      credential(overrides),
    )

    render(view())

    expect(
      screen.getByText('Locked Request Details'),
    ).toBeInTheDocument()

    expect(
      screen.queryByText('Valid credential'),
    ).not.toBeInTheDocument()

    assertDisabled()
  })

  it('refreshes review and credential independently', () => {
    render(view())

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Refresh Eligibility and Credential Status',
      }),
    )

    expect(
      mocks.reviewRefresh,
    ).toHaveBeenCalledTimes(1)

    expect(
      mocks.credentialRefresh,
    ).toHaveBeenCalledTimes(1)
  })

  it('removes previous request details after retrieval failure', () => {
    const { rerender } = render(view())

    expect(
      screen.getAllByText('Name unavailable')[0],
    ).toBeInTheDocument()

    mocks.review.mockReturnValue({
      state: { status: 'error' },
      refresh: mocks.reviewRefresh,
    })

    rerender(view())

    assertHidden()
  })

  it('removes request details after session invalidation', () => {
    const { rerender } = render(view())

    expect(
      screen.getAllByText('Name unavailable')[0],
    ).toBeInTheDocument()

    mocks.auth.mockReturnValue(account({
      identity: null,
      isAuthenticated: false,
      sessionVersion: 2,
    }))

    rerender(view())

    assertHidden()
  })

  it('removes the valid credential indicator after revocation', () => {
    const { rerender } = render(view())

    expect(
      screen.getByText('Valid credential'),
    ).toBeInTheDocument()

    mocks.credential.mockReturnValue(credential({
      data: {
        ready: false,
        status: 'REVOKED',
        expiresAt: null,
      },
    }))

    rerender(view())

    expect(
      screen.queryByText('Valid credential'),
    ).not.toBeInTheDocument()

    assertDisabled()
  })
})


function makeConnectedAttempt(
  context: CorroborationWorkflowContext,
): CorroborationPendingAttempt {
  return {
    idempotencyKey: 'connected-corroboration-key-0001',
    expectation: {
      ...context,
      proof: {
        proof: 'AAAA',
        circle_id: context.circleId,
        action: 'CORROBORATE',
        request_id: context.requestId,
        request_hash: 'a'.repeat(64),
        challenge_id: 'challenge-test',
        challenge_commitment: 'b'.repeat(64),
        policy_version: context.policyVersion,
        response: context.response,
      },
    },
  }
}

function makeConnectedAcceptance(
  context: CorroborationWorkflowContext,
): CorroborationAcceptance {
  const expiry = Date.parse(context.expiresAt)

  const timestamp = (offset: number) =>
    new Date(expiry - offset)
      .toISOString()
      .replace(/\.\d{3}Z$/, 'Z')

  return {
    success: true,
    submissionId:
      'sub_12345678-1234-4234-8234-123456789abc',
    requestId: context.requestId,
    decision: 'CORROBORATED',
    response: context.response,
    evidence: {
      signedPayload: {
        version: 1,
        requestId: context.requestId,
        requestHash: 'a'.repeat(64),
        requesterId: context.requesterId,
        expectedSenderId: context.expectedSenderId,
        corroboratorId: context.memberId,
        deviceId: context.deviceId,
        decision: 'CORROBORATED',
        response: context.response,
        challengeId: 'challenge-test',
        challengeCommitment: 'b'.repeat(64),
        policyVersion: context.policyVersion,
        expiresAt: context.expiresAt,
        signedAt: timestamp(300000),
      },
      signature: btoa('\0'.repeat(64)),
      verified: true,
      eligible: true,
      receivedAt: timestamp(299000),
      acceptedAt: timestamp(298000),
      policyDecisionId: 'policy-decision-test',
    },
  }
}

function confirmResponse(
  response: CorroborationResponse,
) {
  fireEvent.click(
    screen.getByRole('button', {
      name: response === 'SUPPORTS_REQUEST'
        ? 'Supports Request'
        : 'Raises Concern',
    }),
  )

  fireEvent.click(
    screen.getByRole('button', {
      name: 'Submit Response',
    }),
  )
}

function configureConnectedAcceptance() {
  mocks.execute.mockImplementation(
    async (_api, context, options) => {
      options.assertCurrent()
      options.reserveAttempt(
        makeConnectedAttempt(context),
      )

      return {
        status: 'accepted',
        acceptance: makeConnectedAcceptance(context),
      }
    },
  )
}

function configureConnectedUncertainty() {
  mocks.execute.mockImplementation(
    async (_api, context, options) => {
      options.assertCurrent()
      options.reserveAttempt(
        makeConnectedAttempt(context),
      )

      return { status: 'uncertain' }
    },
  )
}

describe('production submission and recovery connection', () => {
  it.each([
    'SUPPORTS_REQUEST',
    'RAISES_CONCERN',
  ] as const)(
    'submits and displays validated %s acceptance',
    async response => {
      const auth = account()
      mocks.auth.mockReturnValue(auth)

      configureConnectedAcceptance()

      render(view())
      confirmResponse(response)

      expect(
        await screen.findByText('Response Accepted'),
      ).toBeInTheDocument()

      expect(mocks.execute).toHaveBeenCalledTimes(1)

      expect(mocks.execute).toHaveBeenCalledWith(
        auth.apiClient,
        {
          requestId,
          userId: identity.userId,
          deviceId: identity.deviceId,
          memberId: identity.memberId,
          circleId: identity.circleId,
          requesterId: record.requesterId,
          expectedSenderId: record.expectedSenderId,
          policyVersion: record.policyVersion,
          expiresAt: record.expiresAt,
          response,
        },
        expect.objectContaining({
          signal: auth.sessionSignal,
          assertCurrent: expect.any(Function),
          reserveAttempt: expect.any(Function),
        }),
      )

      expect(
        getCorroborationAttempt(
          auth.sessionSignal,
          requestId,
        )?.status,
      ).toBe('accepted')

      expect(
        screen.getByText('Verified'),
      ).toBeInTheDocument()

      expect(
        screen.getByText('policy-decision-test'),
      ).toBeInTheDocument()

      expect(
        screen.queryByRole('button', {
          name: 'Supports Request',
        }),
      ).not.toBeInTheDocument()

      expect(
        screen.queryByRole('button', {
          name: 'Raises Concern',
        }),
      ).not.toBeInTheDocument()

      expect(
        screen.queryByText('Request Authorised'),
      ).not.toBeInTheDocument()
    },
  )

  it('does not submit when confirmation is cancelled', () => {
    render(view())

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Supports Request',
      }),
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Cancel',
      }),
    )

    expect(mocks.execute).not.toHaveBeenCalled()
    expect(mocks.recover).not.toHaveBeenCalled()
  })

  it('preserves accepted evidence after pending review disappears', async () => {
    configureConnectedAcceptance()

    const { rerender } = render(view())

    confirmResponse('SUPPORTS_REQUEST')

    await screen.findByText('Response Accepted')

    mocks.review.mockReturnValue({
      state: { status: 'error' },
      refresh: mocks.reviewRefresh,
    })

    rerender(view())

    expect(
      screen.getByText('Response Accepted'),
    ).toBeInTheDocument()

    expect(mocks.execute).toHaveBeenCalledTimes(1)
  })

  it('preserves accepted evidence after request expiry', async () => {
    configureConnectedAcceptance()

    const { rerender } = render(view())

    confirmResponse('RAISES_CONCERN')

    await screen.findByText('Response Accepted')

    mocks.review.mockReturnValue(review({
      ...record,
      expiresAt: '2000-01-01T00:00:00Z',
    }))

    rerender(view())

    expect(
      screen.getByText('Response Accepted'),
    ).toBeInTheDocument()
  })

  it('recovers the exact original attempt without resubmission', async () => {
    const auth = account()
    mocks.auth.mockReturnValue(auth)

    configureConnectedUncertainty()

    render(view())
    confirmResponse('SUPPORTS_REQUEST')

    await screen.findByText('Submission Status Uncertain')

    const stored = getCorroborationAttempt(
      auth.sessionSignal,
      requestId,
    )

    expect(stored?.status).toBe('uncertain')

    if (stored?.status !== 'uncertain') {
      throw new Error('Original attempt unavailable.')
    }

    expect(
      screen.queryByText('Response Accepted'),
    ).not.toBeInTheDocument()

    mocks.recover.mockResolvedValue(
      makeConnectedAcceptance(
        stored.attempt.expectation,
      ),
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Check Status',
      }),
    )

    await screen.findByText('Response Accepted')

    expect(mocks.recover).toHaveBeenCalledExactlyOnceWith(
      auth.apiClient,
      stored.attempt.expectation,
      stored.attempt.idempotencyKey,
      auth.sessionSignal,
    )

    expect(mocks.execute).toHaveBeenCalledTimes(1)
  })

  it('keeps replacement responses blocked after failed recovery', async () => {
    configureConnectedUncertainty()

    mocks.recover.mockRejectedValue(
      new Error('Recovery unavailable'),
    )

    render(view())
    confirmResponse('RAISES_CONCERN')

    await screen.findByText('Submission Status Uncertain')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Check Status',
      }),
    )

    await waitFor(() => {
      expect(mocks.recover).toHaveBeenCalledTimes(1)

      expect(
        screen.getByText('Submission Status Uncertain'),
      ).toBeInTheDocument()
    })

    expect(mocks.execute).toHaveBeenCalledTimes(1)

    expect(
      screen.queryByRole('button', {
        name: 'Supports Request',
      }),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByText('Response Accepted'),
    ).not.toBeInTheDocument()
  })

  it('does not display malformed acceptance as success', async () => {
    mocks.execute.mockImplementation(
      async (_api, context, options) => {
        options.assertCurrent()
        options.reserveAttempt(
          makeConnectedAttempt(context),
        )

        const valid = makeConnectedAcceptance(context)

        return {
          status: 'accepted',
          acceptance: {
            ...valid,
            evidence: {
              ...valid.evidence,
              signedPayload: {
                ...valid.evidence.signedPayload,
                deviceId: 'another-device',
              },
            },
          },
        }
      },
    )

    render(view())
    confirmResponse('SUPPORTS_REQUEST')

    await screen.findByText('Submission Status Uncertain')

    expect(
      screen.queryByText('Response Accepted'),
    ).not.toBeInTheDocument()
  })

  it('hides accepted evidence when authenticated scope changes', async () => {
    const auth = account()
    mocks.auth.mockReturnValue(auth)

    configureConnectedAcceptance()

    const { rerender } = render(view())

    confirmResponse('SUPPORTS_REQUEST')

    await screen.findByText('Response Accepted')

    mocks.auth.mockReturnValue({
      ...auth,
      identity: {
        ...identity,
        deviceId: 'another-device',
      },
    })

    rerender(view())

    expect(
      screen.queryByText('Response Accepted'),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByText('policy-decision-test'),
    ).not.toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: 'Check Status',
      }),
    ).toBeDisabled()
  })

  it('does not publish a delayed acceptance after session invalidation', async () => {
    const session = new AbortController()

    const auth = account({
      sessionSignal: session.signal,
    })

    mocks.auth.mockReturnValue(auth)

    let complete: (() => void) | undefined

    mocks.execute.mockImplementation(
      async (_api, context, options) => {
        options.assertCurrent()

        options.reserveAttempt(
          makeConnectedAttempt(context),
        )

        await new Promise<void>(resolve => {
          complete = resolve
        })

        return {
          status: 'accepted',
          acceptance: makeConnectedAcceptance(context),
        }
      },
    )

    const { rerender } = render(view())

    confirmResponse('SUPPORTS_REQUEST')

    await screen.findByText('Processing Response')

    await act(async () => {
      session.abort()

      mocks.auth.mockReturnValue(account({
        identity: null,
        isAuthenticated: false,
        sessionVersion: 2,
      }))

      rerender(view())

      complete?.()
    })

    expect(
      screen.queryByText('Response Accepted'),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByText('policy-decision-test'),
    ).not.toBeInTheDocument()

    assertHidden()
  })
})
