import {
  cleanup,
  render,
  screen,
  within,
} from '@testing-library/react'

import {
  afterEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import { MemoryRouter } from 'react-router'

import {
  RequestDetailsContent,
} from '../../src/pages/RequestDetailsPage'

import {
  RequestTechnicalDetails,
} from '../../src/components/requests/RequestTechnicalDetails'

import {
  MobileVerificationSummary,
} from '../../src/components/requests/MobileVerificationSummary'

import {
  getPreviewScenario,
} from '../../src/mocks/requestDetailsMockData'

import {
  decodeRequestDetails,
  decodeWaitingStatus,
  decodeRequestCancellation,
} from '../../src/utils/responseValidators'

import {
  createServerClockSnapshot,
} from '../../src/utils/time'

import type {
  RequestCancellationResponse,
  RequestDetailsResponse,
  WaitingStatusResponse,
} from '../../src/types/request'

afterEach(cleanup)

const ISSUED_AT = '2026-12-09T10:00:00Z'
const CANCELLED_AT = '2026-12-09T10:03:00Z'
const SERVER_TIME = '2026-12-09T10:04:00Z'
const EXPIRES_AT = '2026-12-09T10:10:00Z'
const POLICY_DECISION_ID = 'historical-cancellation-policy-001'

function canonicalScenario(
  name: 'cancelled' | 'waiting',
) {
  const scenario = getPreviewScenario(name)

  const requestId =
    'req_12345678-1234-4234-8234-123456789abc'

  const challengeId =
    'ch_12345678-1234-4234-8234-123456789abc'

  return {
    ...scenario,
    details: {
      ...scenario.details,
      request: {
        ...scenario.details.request,
        requestId,
      },
      challenge: {
        ...scenario.details.challenge,
        challengeId,
        requestId,
      },
    },
    waitingStatus: {
      ...scenario.waitingStatus,
      requestId,
      ...(name === 'waiting'
        ? {
            outcome: 'UNVERIFIED' as const,
            reasonCode: 'AWAITING_RESPONSES',
            isFinal: false,
            canCancel: false,
            canRequestEarlyCorroboration: false,
          }
        : {}),
    },
  }
}

function fixture() {
  const scenario = canonicalScenario('cancelled')

  const cancellation: RequestCancellationResponse = {
    requestId: scenario.details.request.requestId,
    cancelledAt: CANCELLED_AT,
    cancelledBy: scenario.details.request.requesterId,
    cancellationPolicyDecisionId: POLICY_DECISION_ID,
  }

  const details: RequestDetailsResponse = {
    ...scenario.details,
    request: {
      ...scenario.details.request,
      createdAt: ISSUED_AT,
      earlyCorroborationRequestedAt: null,
    },
    challenge: {
      ...scenario.details.challenge,
      issuedAt: ISSUED_AT,
      expiresAt: EXPIRES_AT,
    },
    cancellation: { ...cancellation },
  }

  const status: WaitingStatusResponse = {
    ...scenario.waitingStatus,
    requestId: details.request.requestId,
    serverTime: SERVER_TIME,
    expiresAt: EXPIRES_AT,
    corroborationAvailableAt: '2026-12-09T10:05:00Z',
    earlyCorroborationRequestedAt: null,
    canCancel: false,
    canRequestEarlyCorroboration: false,
    cancellation: { ...cancellation },
  }

  return { details, status, cancellation }
}

describe('Canonical fixture controls', () => {
  it('validates the cancelled baseline before negative tests', () => {
    const { details, status, cancellation } = fixture()

    expect(decodeRequestCancellation(cancellation))
      .toEqual(cancellation)

    expect(decodeRequestDetails(details).request.requestId)
      .toBe(cancellation.requestId)

    expect(decodeWaitingStatus(status).requestId)
      .toBe(cancellation.requestId)
  })

  it('validates the pending baseline before negative tests', () => {
    const pending = canonicalScenario('waiting')

    expect(decodeRequestDetails(pending.details).request.status)
      .toBe('delivered')

    const decoded = decodeWaitingStatus(pending.waitingStatus)

    expect(decoded.requestStatus).toBe('delivered')
    expect(decoded.challengeState).toBe('issued')
    expect(decoded.outcome).toBe('UNVERIFIED')
    expect(decoded.reasonCode).toBe('AWAITING_RESPONSES')
    expect(decoded.isFinal).toBe(false)
    expect(decoded.canCancel).toBe(false)
    expect(decoded.canRequestEarlyCorroboration).toBe(false)
  })
})

describe('Historical cancellation metadata decoding', () => {
  it('preserves the exact persisted cancellation record', () => {
    const { details, status, cancellation } = fixture()

    expect(decodeRequestCancellation(cancellation))
      .toEqual(cancellation)

    expect(decodeRequestDetails(details).cancellation)
      .toEqual(cancellation)

    expect(decodeWaitingStatus(status).cancellation)
      .toEqual(cancellation)
  })

  it('accepts cancellation exactly at challenge issuance', () => {
    const { details, status, cancellation } = fixture()

    const record = {
      ...cancellation,
      cancelledAt: ISSUED_AT,
    }

    expect(
      decodeRequestDetails({
        ...details,
        cancellation: record,
      }).cancellation,
    ).toEqual(record)

    expect(
      decodeWaitingStatus({
        ...status,
        cancellation: record,
      }).cancellation,
    ).toEqual(record)
  })

  it('does not fabricate omitted historical metadata', () => {
    const { details, status } = fixture()

    delete details.cancellation
    delete status.cancellation

    expect(decodeRequestDetails(details).cancellation)
      .toBeUndefined()

    expect(decodeWaitingStatus(status).cancellation)
      .toBeUndefined()
  })

  it('rejects explicit null on cancelled details', () => {
    const { details } = fixture()

    expect(() => decodeRequestDetails({
      ...details,
      cancellation: null,
    })).toThrow()
  })

  it('rejects explicit null on cancelled status', () => {
    const { status } = fixture()

    expect(() => decodeWaitingStatus({
      ...status,
      cancellation: null,
    })).toThrow()
  })

  it.each([
    null,
    false,
    42,
    '',
    [],
    {},
  ])('rejects malformed standalone metadata: %j', (value) => {
    expect(() => decodeRequestCancellation(value)).toThrow()
  })

  it.each([
    'requestId',
    'cancelledAt',
    'cancelledBy',
    'cancellationPolicyDecisionId',
  ] as const)('rejects missing required field %s', (field) => {
    const { cancellation } = fixture()

    const record: Partial<RequestCancellationResponse> = {
      ...cancellation,
    }

    delete record[field]

    expect(() => decodeRequestCancellation(record)).toThrow()
  })

  it.each([
    '',
    'not-a-timestamp',
    '2026-02-30T10:03:00Z',
    '2026-12-09T10:03:00',
    '2026-12-09T10:03:00+01:00',
  ])('rejects invalid cancellation timestamp %s', (value) => {
    const { cancellation } = fixture()

    expect(() => decodeRequestCancellation({
      ...cancellation,
      cancelledAt: value,
    })).toThrow()
  })

  it.each([
    '2026-12-09T09:59:59Z',
    EXPIRES_AT,
    '2026-12-09T10:10:01Z',
  ])('rejects details outside challenge lifetime: %s', (value) => {
    const { details, cancellation } = fixture()

    expect(() => decodeRequestDetails({
      ...details,
      cancellation: {
        ...cancellation,
        cancelledAt: value,
      },
    })).toThrow()
  })

  it.each([
    '2026-12-09T09:59:59Z',
    '2026-12-09T10:04:01Z',
    EXPIRES_AT,
    '2026-12-09T10:10:01Z',
  ])('rejects inconsistent status timestamp: %s', (value) => {
    const { status, cancellation } = fixture()

    expect(() => decodeWaitingStatus({
      ...status,
      cancellation: {
        ...cancellation,
        cancelledAt: value,
      },
    })).toThrow()
  })

  it('rejects a foreign cancellation request in both responses', () => {
    const { details, status, cancellation } = fixture()

    const record = {
      ...cancellation,
      requestId: 'req_87654321-4321-4321-8321-cba987654321',
    }

    expect(() => decodeRequestDetails({
      ...details,
      cancellation: record,
    })).toThrow()

    expect(() => decodeWaitingStatus({
      ...status,
      cancellation: record,
    })).toThrow()
  })

  it('rejects cancellation attributed to another requester', () => {
    const { details, cancellation } = fixture()

    expect(() => decodeRequestDetails({
      ...details,
      cancellation: {
        ...cancellation,
        cancelledBy: 'foreign-requester',
      },
    })).toThrow()
  })

  it('rejects cancellation metadata on a delivered request', () => {
    const { cancellation } = fixture()
    const pending = canonicalScenario('waiting')

    expect(() => decodeRequestDetails({
      ...pending.details,
      cancellation,
    })).toThrow()

    expect(() => decodeWaitingStatus({
      ...pending.waitingStatus,
      cancellation,
    })).toThrow()
  })

  it('preserves explicit null on non-cancelled responses', () => {
    const pending = canonicalScenario('waiting')

    expect(decodeRequestDetails({
      ...pending.details,
      cancellation: null,
    }).cancellation).toBeNull()

    expect(decodeWaitingStatus({
      ...pending.waitingStatus,
      cancellation: null,
    }).cancellation).toBeNull()
  })
})

function renderPage(
  details: RequestDetailsResponse,
  status: WaitingStatusResponse,
  requesterName?: string,
) {
  return render(
    <MemoryRouter>
      <RequestDetailsContent
        details={details}
        waitingStatus={status}
        clock={createServerClockSnapshot(status.serverTime)}
        refresh={vi.fn()}
        {...(requesterName !== undefined
          ? { requesterName }
          : {})}
      />
    </MemoryRouter>,
  )
}

describe('Frame 14E historical cancellation presentation', () => {
  it('displays the persisted timestamp and resolved requester name', () => {
    const { details, status } = fixture()

    renderPage(details, status, 'Original Requester')

    const panel = screen.getByRole('region', {
      name: 'Cancellation details',
    })

    const expectedCancellationTime = new Intl.DateTimeFormat('en-GB', {
      dateStyle: 'medium',
      timeStyle: 'medium',
      timeZone: 'UTC',
    }).format(new Date(CANCELLED_AT))

    expect(within(panel).getByText(expectedCancellationTime))
      .toBeTruthy()

    expect(within(panel).queryByText(CANCELLED_AT))
      .toBeNull()

    expect(within(panel).getByText('Original Requester'))
      .toBeTruthy()

    expect(within(panel).queryByText(SERVER_TIME))
      .toBeNull()
  })

  it('falls back to the persisted requester ID', () => {
    const { details, status, cancellation } = fixture()

    renderPage(details, status)

    const panel = screen.getByRole('region', {
      name: 'Cancellation details',
    })

    expect(within(panel).getByText(cancellation.cancelledBy))
      .toBeTruthy()
  })

  it('shows unavailable metadata without inventing a timestamp', () => {
    const { details, status } = fixture()

    delete details.cancellation
    delete status.cancellation

    renderPage(details, status)

    const panel = screen.getByRole('region', {
      name: 'Cancellation details',
    })

    expect(within(panel).getByText(
      'Historical cancellation details are unavailable.',
    )).toBeTruthy()

    expect(within(panel).queryByText(
      new Intl.DateTimeFormat('en-GB', {
        dateStyle: 'medium',
        timeStyle: 'medium',
        timeZone: 'UTC',
      }).format(new Date(CANCELLED_AT))
    ))
      .toBeNull()

    expect(screen.queryByText(POLICY_DECISION_ID))
      .toBeNull()
  })

  it.each([
    ['requestId', 'req_87654321-4321-4321-8321-cba987654321'],
    ['cancelledBy', 'foreign-requester'],
    ['cancelledAt', '2026-12-09T10:02:00Z'],
    ['cancellationPolicyDecisionId', 'foreign-policy'],
  ] as const)(
    'suppresses mismatched historical field %s',
    (field, value) => {
      const { details, status, cancellation } = fixture()

      status.cancellation = {
        ...cancellation,
        [field]: value,
      }

      renderPage(details, status)

      const panel = screen.getByRole('region', {
        name: 'Cancellation details',
      })

      expect(within(panel).getByText(
        'Historical cancellation details are unavailable.',
      )).toBeTruthy()

      expect(within(panel).queryByText(
      new Intl.DateTimeFormat('en-GB', {
        dateStyle: 'medium',
        timeStyle: 'medium',
        timeZone: 'UTC',
      }).format(new Date(CANCELLED_AT))
    ))
        .toBeNull()

      expect(screen.queryByText(POLICY_DECISION_ID))
        .toBeNull()
    },
  )

  it('does not expose metadata when one response omits it', () => {
    const { details, status } = fixture()

    delete status.cancellation

    renderPage(details, status)

    expect(screen.queryByText(POLICY_DECISION_ID))
      .toBeNull()

    const panel = screen.getByRole('region', {
      name: 'Cancellation details',
    })

    expect(within(panel).queryByText(
      new Intl.DateTimeFormat('en-GB', {
        dateStyle: 'medium',
        timeStyle: 'medium',
        timeZone: 'UTC',
      }).format(new Date(CANCELLED_AT))
    ))
      .toBeNull()
  })

  it('does not expose a cancellation panel on a pending request', () => {
    const { cancellation } = fixture()
    const pending = canonicalScenario('waiting')

    renderPage(
      { ...pending.details, cancellation },
      { ...pending.waitingStatus, cancellation },
    )

    expect(screen.queryByRole('region', {
      name: 'Cancellation details',
    })).toBeNull()

    expect(screen.queryByText(POLICY_DECISION_ID))
      .toBeNull()
  })

  it('preserves the policy decision ID in desktop technical details', () => {
    const { details, status } = fixture()

    render(
      <RequestTechnicalDetails
        details={details}
        status={status}
        initiallyExpanded
      />,
    )

    expect(screen.getByText(POLICY_DECISION_ID))
      .toBeTruthy()
  })

  it('preserves the policy decision ID in mobile technical details', () => {
    const { details, status } = fixture()

    render(
      <MobileVerificationSummary
        details={details}
        status={status}
      />,
    )

    expect(screen.getByText(POLICY_DECISION_ID))
      .toBeTruthy()
  })

  it('does not expose receipt access or new cancellation actions', () => {
    const { details, status } = fixture()

    renderPage(details, status)

    expect(screen.queryByRole('button', {
      name: /view receipt/i,
    })).toBeNull()

    expect(screen.queryByRole('link', {
      name: /view receipt/i,
    })).toBeNull()

    expect(screen.queryByRole('button', {
      name: /cancel request/i,
    })).toBeNull()
  })
})