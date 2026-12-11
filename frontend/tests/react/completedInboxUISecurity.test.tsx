import {
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react'
import {
  beforeEach,
  afterEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'
import {
  InboxPage,
  type InboxRecord,
} from '../../src/pages/InboxPage'


const dialogPrototype = HTMLDialogElement.prototype

let originalShowModal: PropertyDescriptor | undefined
let originalClose: PropertyDescriptor | undefined

beforeEach(() => {
  originalShowModal = Object.getOwnPropertyDescriptor(
    dialogPrototype,
    'showModal',
  )

  originalClose = Object.getOwnPropertyDescriptor(
    dialogPrototype,
    'close',
  )

  Object.defineProperty(dialogPrototype, 'showModal', {
    configurable: true,
    writable: true,
    value: function (this: HTMLDialogElement) {
      this.setAttribute('open', '')
    },
  })

  Object.defineProperty(dialogPrototype, 'close', {
    configurable: true,
    writable: true,
    value: function (this: HTMLDialogElement) {
      if (!this.open) return

      this.removeAttribute('open')
      this.dispatchEvent(new Event('close'))
    },
  })
})

afterEach(() => {
  if (originalShowModal) {
    Object.defineProperty(
      dialogPrototype,
      'showModal',
      originalShowModal,
    )
  } else {
    Reflect.deleteProperty(dialogPrototype, 'showModal')
  }

  if (originalClose) {
    Object.defineProperty(
      dialogPrototype,
      'close',
      originalClose,
    )
  } else {
    Reflect.deleteProperty(dialogPrototype, 'close')
  }
})

const confirmed: InboxRecord = {
  id: 'ch_87654321-4321-4321-8321-cba987654321',
  requester: 'PRIVATE_ACCOUNT_A',
  title: 'Message Verification',
  summary: 'REQ-12345678',
  requestReference: 'REQ-12345678',
  category: 'direct',
  status: 'Completed',
  response: 'Confirmed',
  completedAt: '9 Dec 2026, 12:47 PM',
}

const cancelled: InboxRecord = {
  id: confirmed.id,
  requester: confirmed.requester,
  title: confirmed.title,
  summary: confirmed.summary,
  requestReference: 'REQ-12345678',
  category: 'direct',
  status: 'Cancelled',
  response: 'No response recorded',
  cancelledAt: '9 Dec 2026, 12:45 PM',
}

const pending: InboxRecord = {
  id: 'ch_12345678-1234-4234-8234-123456789abc',
  requester: 'PENDING_REQUESTER',
  title: 'Financial Request',
  summary: 'LKR 25,000.00',
  category: 'direct',
  status: 'Pending',
  timeRemaining: '05:00',
}

function view(
  historyRecords: InboxRecord[],
  options: {
    historyLoading?: boolean
    historyError?: string
    onReviewDirect?: (record: InboxRecord) => void
    onRefreshHistory?: () => void
  } = {},
) {
  return (
    <InboxPage
      preview={false}
      initialFilter="completed"
      records={[pending]}
      historyEnabled
      historyRecords={historyRecords}
      {...options}
    />
  )
}

function openHistory() {
  const buttons = screen.getAllByRole('button', {
    name: /view/i,
  })

  const action = buttons.find(button =>
    /response|details/i.test(button.textContent ?? ''),
  )

  if (!action) {
    throw new Error(
      'Completed history action was not found.',
    )
  }

  fireEvent.click(action)

  return screen.getByRole('dialog')
}

describe('Completed Inbox UI security', () => {
  it('shows completed history separately from pending requests', () => {
    render(view([confirmed]))

    expect(
      screen.getAllByText('PRIVATE_ACCOUNT_A').length,
    ).toBeGreaterThan(0)

    expect(
      screen.queryByText('PENDING_REQUESTER'),
    ).not.toBeInTheDocument()
  })

  it('opens a read-only recorded response', () => {
    const onReviewDirect = vi.fn()

    render(view([confirmed], { onReviewDirect }))

    const dialog = openHistory()

    expect(
      within(dialog).getByText('PRIVATE_ACCOUNT_A'),
    ).toBeInTheDocument()

    expect(
      within(dialog).getAllByText('REQ-12345678').length,
    ).toBeGreaterThan(0)

    expect(dialog.textContent).not.toContain(confirmed.id)

    expect(
      within(dialog).queryByRole('button', {
        name: /^(confirm|reject|submit|authorise)$/i,
      }),
    ).not.toBeInTheDocument()

    expect(onReviewDirect).not.toHaveBeenCalled()
  })

  it('shows cancelled history without a submission action', () => {
    const onReviewDirect = vi.fn()

    render(view([cancelled], { onReviewDirect }))

    const dialog = openHistory()

    expect(
      within(dialog).getByText(/cannot accept/i),
    ).toBeInTheDocument()

    expect(
      within(dialog).queryByRole('button', {
        name: /^(confirm|reject|submit|authorise)$/i,
      }),
    ).not.toBeInTheDocument()

    expect(onReviewDirect).not.toHaveBeenCalled()
  })

  it('closes private history when records are removed', () => {
    const { rerender } = render(view([confirmed]))

    openHistory()

    rerender(view([]))

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByText('PRIVATE_ACCOUNT_A'),
    ).not.toBeInTheDocument()
  })

  it('does not reopen a stale dialog when history returns', () => {
    const { rerender } = render(view([confirmed]))

    openHistory()

    rerender(view([]))
    rerender(view([confirmed]))

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()
  })

  it('hides private history while refreshing', () => {
    const { rerender } = render(view([confirmed]))

    openHistory()

    rerender(view([confirmed], { historyLoading: true }))

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByText('PRIVATE_ACCOUNT_A'),
    ).not.toBeInTheDocument()
  })

  it('does not reopen a dialog after refresh succeeds', () => {
    const { rerender } = render(view([confirmed]))

    openHistory()

    rerender(view([], { historyLoading: true }))
    rerender(view([confirmed]))

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()
  })

  it('hides private history after a retrieval failure', () => {
    const { rerender } = render(view([confirmed]))

    openHistory()

    rerender(view([confirmed], {
      historyError: 'History unavailable.',
    }))

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByText('PRIVATE_ACCOUNT_A'),
    ).not.toBeInTheDocument()
  })

  it('does not reopen a dialog after error recovery', () => {
    const { rerender } = render(view([confirmed]))

    openHistory()

    rerender(view([], {
      historyError: 'History unavailable.',
    }))

    rerender(view([confirmed]))

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()
  })

  it('does not retain a previous account dialog', () => {
    const { rerender } = render(view([confirmed]))

    openHistory()

    rerender(view([]))

    rerender(view([{
      ...confirmed,
      requester: 'ACCOUNT_B',
      id: 'ch_12345678-1234-4234-8234-123456789abc',
    }]))

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByText('PRIVATE_ACCOUNT_A'),
    ).not.toBeInTheDocument()

    expect(
      screen.getAllByText('ACCOUNT_B').length,
    ).toBeGreaterThan(0)
  })
})
