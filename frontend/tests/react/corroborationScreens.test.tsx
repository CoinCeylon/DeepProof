import {
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react'

import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import type { ComponentProps } from 'react'

import {
  CorroborationInbox,
  CorroborationReview,
} from '../../src/components/corroboration/CorroborationScreens'

import type {
  CorroborationRequest,
  SubmissionState,
} from '../../src/components/corroboration/CorroborationScreens'

const now = Date.parse('2026-12-05T10:15:00Z')
const expiresAt = '2026-12-05T10:19:30Z'
const expiry = Date.parse(expiresAt)

const request: CorroborationRequest = {
  requestId: 'req_test_1042',
  reference: 'DP-1042',
  requester: 'Taylor Reed',
  expectedSender: 'Priya Shah',
  requestType: 'Bank Transfer',
  channel: 'Email',
  amount: 'USD 4,850',
  recipient: 'Northbridge Supplies',
  account: 'Ending 4821',
  description: 'Invoice NB-208',
  policyVersion: '1',
  expiresAt,
  eligible: true,
  status: 'pending',
}

type ReviewProps = ComponentProps<typeof CorroborationReview>

function reviewProps(
  overrides: Partial<ReviewProps> = {},
): ReviewProps {
  return {
    request,
    now,
    memberName: 'Morgan Ellis',
    deviceName: "Morgan's phone",
    state: 'idle',
    onBack: vi.fn(),
    onSubmit: vi.fn(),
    onCheckStatus: vi.fn(),
    ...overrides,
  }
}

function supportButton() {
  return screen.getByRole('button', {
    name: 'Supports Request',
  })
}

function concernButton() {
  return screen.getByRole('button', {
    name: 'Raises Concern',
  })
}

function expectResponsesDisabled() {
  expect(supportButton()).toBeDisabled()
  expect(concernButton()).toBeDisabled()
}

/*
 * jsdom does not implement all native dialog methods.
 * Follow the existing shared component test convention.
 * Native modal behaviour requires browser validation.
 */
function mockDialogMethods() {
  if (typeof HTMLDialogElement.prototype.showModal !== 'function') {
    Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
      configurable: true,
      writable: true,
      value: function (this: HTMLDialogElement) {
        this.setAttribute('open', '')
      },
    })
  }

  if (typeof HTMLDialogElement.prototype.close !== 'function') {
    Object.defineProperty(HTMLDialogElement.prototype, 'close', {
      configurable: true,
      writable: true,
      value: function (this: HTMLDialogElement) {
        this.removeAttribute('open')
      },
    })
  }

  vi.spyOn(
    HTMLDialogElement.prototype,
    'showModal',
  ).mockImplementation(function (this: HTMLDialogElement) {
    this.setAttribute('open', '')
  })

  vi.spyOn(
    HTMLDialogElement.prototype,
    'close',
  ).mockImplementation(function (this: HTMLDialogElement) {
    this.removeAttribute('open')
  })
}

describe('Person 4 corroboration review', () => {
  beforeEach(() => {
    mockDialogMethods()
  })

  it('renders locked request details', () => {
    render(<CorroborationReview {...reviewProps()} />)

    for (const value of [
      request.reference,
      request.requester,
      request.expectedSender,
      request.requestType,
      request.channel,
      request.amount,
      request.recipient,
      request.account,
      request.description,
    ]) {
      expect(screen.getByText(value)).toBeInTheDocument()
    }

    expect(
      screen.getByText('Policy Version 1'),
    ).toBeInTheDocument()
  })

  it('distinguishes corroboration from authorisation', () => {
    render(<CorroborationReview {...reviewProps()} />)

    expect(
      screen.getByText('Your role: Corroborator'),
    ).toBeInTheDocument()

    expect(
      screen.getByText(/Corroboration is not direct authorisation/),
    ).toBeInTheDocument()
  })

  it('renders established eligibility', () => {
    render(<CorroborationReview {...reviewProps()} />)

    expect(
      screen.getByText('Active membership'),
    ).toBeInTheDocument()

    expect(
      screen.getByText('Valid credential'),
    ).toBeInTheDocument()

    expect(
      screen.getByText("Circle-trusted device: Morgan's phone"),
    ).toBeInTheDocument()
  })

  it('disables both responses when ineligible', () => {
    render(
      <CorroborationReview
        {...reviewProps({
          request: { ...request, eligible: false },
        })}
      />,
    )

    expect(
      screen.getByRole('alert'),
    ).toHaveTextContent('Eligibility has not been established.')

    expectResponsesDisabled()
  })

  it('displays countdown and explicit UTC expiry', () => {
    render(<CorroborationReview {...reviewProps()} />)

    expect(screen.getByText('04:30')).toBeInTheDocument()

    expect(
      screen.getByText('Expires at 10:19:30 UTC'),
    ).toBeInTheDocument()
  })

  it('enables both responses for an eligible pending request', () => {
    render(<CorroborationReview {...reviewProps()} />)

    expect(supportButton()).toBeEnabled()
    expect(concernButton()).toBeEnabled()
  })

  it('disables submission at exact expiry', () => {
    render(
      <CorroborationReview
        {...reviewProps({ now: expiry })}
      />,
    )

    expect(screen.getByText('00:00')).toBeInTheDocument()

    expect(
      screen.getByText('Submission window expired.'),
    ).toBeInTheDocument()

    expectResponsesDisabled()
  })

  it('fails closed when expiry is unavailable', () => {
    render(
      <CorroborationReview
        {...reviewProps({
          request: { ...request, expiresAt: 'invalid' },
        })}
      />,
    )

    expect(
      screen.getByText('Expiry time unavailable'),
    ).toBeInTheDocument()

    expectResponsesDisabled()
  })

  it('submits the exact supporting response after confirmation', () => {
    const props = reviewProps()

    render(<CorroborationReview {...props} />)

    fireEvent.click(supportButton())

    expect(
      screen.getByText('Submit supporting response?'),
    ).toBeInTheDocument()

    expect(props.onSubmit).not.toHaveBeenCalled()

    fireEvent.click(
      screen.getByRole('button', { name: 'Submit Response' }),
    )

    expect(props.onSubmit).toHaveBeenCalledTimes(1)
    expect(props.onSubmit).toHaveBeenCalledWith('SUPPORTS_REQUEST')
  })

  it('submits the exact concern response after confirmation', () => {
    const props = reviewProps()

    render(<CorroborationReview {...props} />)

    fireEvent.click(concernButton())

    expect(
      screen.getByText('Submit concern?'),
    ).toBeInTheDocument()

    expect(props.onSubmit).not.toHaveBeenCalled()

    fireEvent.click(
      screen.getByRole('button', { name: 'Submit Response' }),
    )

    expect(props.onSubmit).toHaveBeenCalledTimes(1)
    expect(props.onSubmit).toHaveBeenCalledWith('RAISES_CONCERN')
  })

  it('cancels confirmation without submitting', () => {
    const props = reviewProps()

    render(<CorroborationReview {...props} />)

    fireEvent.click(supportButton())

    fireEvent.click(
      screen.getByRole('button', { name: 'Cancel' }),
    )

    expect(
      screen.queryByRole('button', { name: 'Submit Response' }),
    ).not.toBeInTheDocument()

    expect(props.onSubmit).not.toHaveBeenCalled()
    expect(supportButton()).toBeEnabled()
  })

  it('blocks confirmation when expiry occurs while open', () => {
    const props = reviewProps()

    const { rerender } = render(
      <CorroborationReview {...props} />,
    )

    fireEvent.click(supportButton())

    expect(
      screen.getByRole('button', { name: 'Submit Response' }),
    ).toBeInTheDocument()

    rerender(
      <CorroborationReview {...props} now={expiry} />,
    )

    expect(
      screen.queryByRole('button', { name: 'Submit Response' }),
    ).not.toBeInTheDocument()

    expectResponsesDisabled()
    expect(props.onSubmit).not.toHaveBeenCalled()
  })

  it('blocks confirmation when eligibility is withdrawn', () => {
    const props = reviewProps()

    const { rerender } = render(
      <CorroborationReview {...props} />,
    )

    fireEvent.click(concernButton())

    rerender(
      <CorroborationReview
        {...props}
        request={{ ...request, eligible: false }}
      />,
    )

    expect(
      screen.queryByRole('button', { name: 'Submit Response' }),
    ).not.toBeInTheDocument()

    expectResponsesDisabled()
    expect(props.onSubmit).not.toHaveBeenCalled()
  })

  it.each<SubmissionState>([
    'processing',
    'rejected',
    'uncertain',
  ])('disables new responses in %s state', (state) => {
    render(
      <CorroborationReview {...reviewProps({ state })} />,
    )

    expectResponsesDisabled()
  })

  it('requires reconciliation for an uncertain submission', () => {
    const props = reviewProps({ state: 'uncertain' })

    render(<CorroborationReview {...props} />)

    expect(
      screen.getByText('Submission Status Uncertain'),
    ).toBeInTheDocument()

    fireEvent.click(
      screen.getByRole('button', { name: 'Check Status' }),
    )

    expect(props.onCheckStatus).toHaveBeenCalledTimes(1)
    expect(props.onSubmit).not.toHaveBeenCalled()
    expectResponsesDisabled()
  })

  it('requires eligibility recheck after rejection', () => {
    const props = reviewProps({ state: 'rejected' })

    render(<CorroborationReview {...props} />)

    expect(
      screen.getByText('Response Not Accepted'),
    ).toBeInTheDocument()

    fireEvent.click(
      screen.getByRole('button', { name: 'Recheck Eligibility' }),
    )

    expect(props.onCheckStatus).toHaveBeenCalledTimes(1)
    expect(props.onSubmit).not.toHaveBeenCalled()
    expectResponsesDisabled()
  })

  it.each([
    ['SUPPORTS_REQUEST', 'Supporting response recorded.'],
    ['RAISES_CONCERN', 'Concern response recorded.'],
  ] as const)(
    'preserves accepted %s as read-only evidence',
    (acceptedResponse, message) => {
      const props = reviewProps({
        state: 'accepted',
        acceptedResponse,
        request: { ...request, status: 'completed' },
      })

      render(<CorroborationReview {...props} />)

      expect(screen.getByText(message)).toBeInTheDocument()

      expect(
        screen.getByText(/accepted response is read-only/),
      ).toBeInTheDocument()

      expect(
        screen.queryByRole('button', { name: 'Supports Request' }),
      ).not.toBeInTheDocument()

      expect(
        screen.queryByRole('button', { name: 'Raises Concern' }),
      ).not.toBeInTheDocument()

      fireEvent.click(
        screen.getByRole('button', {
          name: 'View Accepted Response',
        }),
      )

      expect(props.onCheckStatus).toHaveBeenCalledTimes(1)
      expect(props.onSubmit).not.toHaveBeenCalled()
    },
  )

  it('does not invent missing accepted response details', () => {
    render(
      <CorroborationReview
        {...reviewProps({ state: 'accepted' })}
      />,
    )

    expect(
      screen.getByText('Accepted response details unavailable.'),
    ).toBeInTheDocument()
  })

  it('returns to the inbox through the supplied callback', () => {
    const props = reviewProps()

    render(<CorroborationReview {...props} />)

    fireEvent.click(
      screen.getByRole('button', { name: 'Back to Inbox' }),
    )

    expect(props.onBack).toHaveBeenCalledTimes(1)
  })
})

describe('Person 4 corroboration inbox', () => {
  const completed: CorroborationRequest = {
    ...request,
    requestId: 'req_completed',
    reference: 'DP-1043',
    status: 'completed',
  }

  const unavailable: CorroborationRequest = {
    ...request,
    requestId: 'req_unavailable',
    reference: 'DP-1044',
    status: 'unavailable',
  }

  function renderInbox(
    requests: readonly CorroborationRequest[] = [
      request,
      completed,
      unavailable,
    ],
    currentTime = now,
  ) {
    const onReview = vi.fn()
    const onDirectRequests = vi.fn()

    render(
      <CorroborationInbox
        requests={requests}
        now={currentTime}
        onReview={onReview}
        onDirectRequests={onDirectRequests}
      />,
    )

    return { onReview, onDirectRequests }
  }

  it('renders an accessible corroboration table', () => {
    renderInbox()

    expect(
      screen.getByRole('table', {
        name: 'Corroboration requests',
      }),
    ).toBeInTheDocument()
  })

  it('defaults to pending requests', () => {
    renderInbox()

    expect(screen.getByText('DP-1042')).toBeInTheDocument()
    expect(screen.queryByText('DP-1043')).not.toBeInTheDocument()
    expect(screen.queryByText('DP-1044')).not.toBeInTheDocument()
  })

  it('opens the selected pending request', () => {
    const { onReview } = renderInbox()

    fireEvent.click(
      screen.getByRole('button', { name: 'Review' }),
    )

    expect(onReview).toHaveBeenCalledTimes(1)
    expect(onReview).toHaveBeenCalledWith(request.requestId)
  })

  it('allows completed response access after expiry', () => {
    const { onReview } = renderInbox([completed], expiry + 1)

    fireEvent.change(
      screen.getByLabelText('Status'),
      { target: { value: 'completed' } },
    )

    const button = screen.getByRole('button', {
      name: 'View Response',
    })

    expect(button).toBeEnabled()

    fireEvent.click(button)

    expect(onReview).toHaveBeenCalledWith(completed.requestId)
  })

  it('disables unavailable request review', () => {
    renderInbox()

    fireEvent.change(
      screen.getByLabelText('Status'),
      { target: { value: 'unavailable' } },
    )

    expect(
      screen.getByRole('button', { name: 'Review' }),
    ).toBeDisabled()
  })

  it('disables expired pending request review', () => {
    renderInbox([request], expiry)

    expect(
      screen.getByRole('button', { name: 'Review' }),
    ).toBeDisabled()
  })

  it('disables ineligible pending request review', () => {
    renderInbox([{ ...request, eligible: false }])

    expect(
      screen.getByRole('button', { name: 'Review' }),
    ).toBeDisabled()
  })

  it('shows all request statuses when selected', () => {
    renderInbox()

    fireEvent.change(
      screen.getByLabelText('Status'),
      { target: { value: 'all' } },
    )

    const table = screen.getByRole('table')

    for (const reference of ['DP-1042', 'DP-1043', 'DP-1044']) {
      expect(
        within(table).getByText(reference),
      ).toBeInTheDocument()
    }
  })

  it('shows an empty state when no requests match', () => {
    renderInbox([])

    expect(
      screen.getByText('No matching corroboration requests.'),
    ).toBeInTheDocument()
  })

  it('delegates direct request navigation', () => {
    const { onDirectRequests } = renderInbox()

    fireEvent.click(
      screen.getByRole('button', { name: 'Direct Requests' }),
    )

    expect(onDirectRequests).toHaveBeenCalledTimes(1)
  })
})

describe('Person 4 confirmation invalidation', () => {
  beforeEach(() => {
    mockDialogMethods()
  })

  it('does not reopen confirmation when eligibility returns', () => {
    const props = reviewProps()
    const { rerender } = render(
      <CorroborationReview {...props} />,
    )

    fireEvent.click(supportButton())

    rerender(
      <CorroborationReview
        {...props}
        request={{ ...request, eligible: false }}
      />,
    )

    rerender(<CorroborationReview {...props} />)

    expect(
      screen.queryByRole('button', { name: 'Submit Response' }),
    ).not.toBeInTheDocument()

    expect(props.onSubmit).not.toHaveBeenCalled()
    expect(supportButton()).toBeEnabled()
  })

  it('does not restore confirmation after clock invalidation', () => {
    const props = reviewProps()
    const { rerender } = render(
      <CorroborationReview {...props} />,
    )

    fireEvent.click(concernButton())

    rerender(
      <CorroborationReview {...props} now={expiry} />,
    )

    rerender(<CorroborationReview {...props} />)

    expect(
      screen.queryByRole('button', { name: 'Submit Response' }),
    ).not.toBeInTheDocument()

    expect(props.onSubmit).not.toHaveBeenCalled()
  })

  it('invalidates confirmation when request identity changes', () => {
    const props = reviewProps()
    const { rerender } = render(
      <CorroborationReview {...props} />,
    )

    fireEvent.click(supportButton())

    rerender(
      <CorroborationReview
        {...props}
        request={{ ...request, requestId: 'different_request' }}
      />,
    )

    expect(
      screen.queryByRole('button', { name: 'Submit Response' }),
    ).not.toBeInTheDocument()

    expect(props.onSubmit).not.toHaveBeenCalled()
  })

  it('invalidates confirmation when policy version changes', () => {
    const props = reviewProps()
    const { rerender } = render(
      <CorroborationReview {...props} />,
    )

    fireEvent.click(concernButton())

    rerender(
      <CorroborationReview
        {...props}
        request={{ ...request, policyVersion: '2' }}
      />,
    )

    expect(
      screen.queryByRole('button', { name: 'Submit Response' }),
    ).not.toBeInTheDocument()

    expect(props.onSubmit).not.toHaveBeenCalled()
  })

  it('prevents another submission while parent state remains idle', () => {
    const props = reviewProps()

    render(<CorroborationReview {...props} />)

    fireEvent.click(supportButton())

    fireEvent.click(
      screen.getByRole('button', { name: 'Submit Response' }),
    )

    expectResponsesDisabled()

    fireEvent.click(concernButton())
    fireEvent.click(supportButton())

    expect(props.onSubmit).toHaveBeenCalledTimes(1)

    expect(
      screen.queryByRole('button', { name: 'Submit Response' }),
    ).not.toBeInTheDocument()
  })

  it('permits a fresh confirmation after explicit return to idle', () => {
    const props = reviewProps()
    const { rerender } = render(
      <CorroborationReview {...props} />,
    )

    fireEvent.click(supportButton())

    fireEvent.click(
      screen.getByRole('button', { name: 'Submit Response' }),
    )

    rerender(
      <CorroborationReview {...props} state="processing" />,
    )

    rerender(
      <CorroborationReview {...props} state="rejected" />,
    )

    expectResponsesDisabled()

    rerender(<CorroborationReview {...props} />)

    expect(supportButton()).toBeEnabled()

    fireEvent.click(concernButton())

    expect(
      screen.getByText('Submit concern?'),
    ).toBeInTheDocument()

    expect(props.onSubmit).toHaveBeenCalledTimes(1)
  })

  it('refuses and does not display noncanonical expiry as valid', () => {
    render(
      <CorroborationReview
        {...reviewProps({
          request: {
            ...request,
            expiresAt: '2026-12-05T10:19:30',
          },
        })}
      />,
    )

    expect(
      screen.getByText('Expiry time unavailable'),
    ).toBeInTheDocument()

    expectResponsesDisabled()
  })
})
