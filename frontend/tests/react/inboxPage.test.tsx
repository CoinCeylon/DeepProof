/**
 * DeepProof - Inbox Presentation Tests
 *
 * Frames 11A, 11C and 11D.
 *
 * Independent frontend validation.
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

import { InboxPage } from '../../src/pages/InboxPage'

import type {
  InboxRecord,
} from '../../src/pages/InboxPage'

// 1. Presentation fixtures

const PENDING: InboxRecord = {
  id: 'DP-1040',

  requester: 'Jamie Chen',

  title: 'Bank details confirmation',

  summary:
    'Confirm the account for our next payment.',

  category: 'direct',

  status: 'Pending',

  timeRemaining: '08:32',
}

const COMPLETED: InboxRecord = {
  id: 'DP-1041',

  requester: 'Morgan Ellis',

  title: 'Document access',

  summary:
    'Confirm the request to share the contract.',

  category: 'direct',

  status: 'Completed',

  response: 'Confirmed',
}

const CANCELLED: InboxRecord = {
  id: 'DP-1042',

  requester: 'Alex Morgan',

  title: 'Payment request',

  summary:
    'Confirm the payment information.',

  category: 'direct',

  status: 'Cancelled',

  response: 'No response recorded',

  cancelledAt: '10:05 UTC',
}

const CORROBORATION: InboxRecord = {
  ...PENDING,

  id: 'DP-1043',

  category: 'corroboration',
}

// 2. Rendering helper

function renderInbox(
  records: readonly InboxRecord[] = [
    PENDING,
    COMPLETED,
    CANCELLED,
    CORROBORATION,
  ],
) {
  return render(
    <InboxPage
      records={records}
      preview
    />,
  )
}

function selectStatus(
  value: 'pending' | 'completed',
) {
  fireEvent.change(
    screen.getByLabelText('Status filter'),
    {
      target: { value },
    },
  )
}

// 3. Pending requests

describe('Pending Inbox presentation', () => {
  it('renders the Inbox heading', () => {
    renderInbox()

    expect(
      screen.getByRole('heading', {
        level: 1,
        name: 'Inbox',
      }),
    ).toBeInTheDocument()
  })

  it('selects Pending initially', () => {
    renderInbox()

    expect(
      screen.getByLabelText('Status filter'),
    ).toHaveValue('pending')
  })

  it('renders the required pending columns', () => {
    renderInbox()

    for (const name of [
      'Requester',
      'Request',
      'Time remaining',
      'Status',
      'Action',
    ]) {
      expect(
        screen.getByRole('columnheader', {
          name,
        }),
      ).toBeInTheDocument()
    }
  })

  it('displays pending request information', () => {
    renderInbox()

    expect(
      screen.getAllByText(
        'Bank details confirmation',
      ).length,
    ).toBeGreaterThan(0)

    expect(
      screen.getAllByText('08:32').length,
    ).toBeGreaterThan(0)
  })

  it('provides a Review action', () => {
    renderInbox()

    expect(
      screen.getAllByRole('button', {
        name: 'Review',
      }).length,
    ).toBeGreaterThan(0)
  })

  it('does not show completed activity initially', () => {
    renderInbox()

    expect(
      screen.queryByText('Document access'),
    ).not.toBeInTheDocument()
  })

  it('does not duplicate the status filter with tabs', () => {
    renderInbox()

    expect(
      screen.queryByRole('button', {
        name: 'Pending',
      }),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: 'Completed',
      }),
    ).not.toBeInTheDocument()
  })
})

// 4. Completed activity

describe('Completed Inbox presentation', () => {
  it('switches through the status dropdown', () => {
    renderInbox()

    selectStatus('completed')

    expect(
      screen.getByLabelText('Status filter'),
    ).toHaveValue('completed')

    expect(
      screen.getByRole('columnheader', {
        name: 'Response',
      }),
    ).toBeInTheDocument()
  })

  it('displays the recorded response', () => {
    renderInbox()

    selectStatus('completed')

    expect(
      screen.getAllByText(
        'Confirmed',
      ).length,
    ).toBeGreaterThan(0)
  })

  it('provides View Response', () => {
    renderInbox()

    selectStatus('completed')

    expect(
      screen.getAllByRole('button', {
        name: 'View Response',
      }).length,
    ).toBeGreaterThan(0)
  })

  it('does not provide new Review actions', () => {
    renderInbox()

    selectStatus('completed')

    expect(
      screen.queryAllByRole('button', {
        name: 'Review',
      }),
    ).toHaveLength(0)
  })
})

// 5. Cancellation

describe('Cancelled activity presentation', () => {
  it('displays cancellation separately', () => {
    renderInbox()

    selectStatus('completed')

    expect(
      screen.getAllByText(
        'Cancelled by requester',
      ).length,
    ).toBeGreaterThan(0)
  })

  it('displays the cancellation timestamp', () => {
    renderInbox()

    selectStatus('completed')

    expect(
      screen.getAllByText(
        '10:05 UTC',
      ).length,
    ).toBeGreaterThan(0)
  })

  it('provides View Details', () => {
    renderInbox()

    selectStatus('completed')

    expect(
      screen.getAllByRole('button', {
        name: 'View Details',
      }).length,
    ).toBeGreaterThan(0)
  })

  it('preserves a previously recorded response', () => {
    renderInbox([
      {
        ...CANCELLED,
        response: 'Confirmed',
      },
    ])

    selectStatus('completed')

    expect(
      screen.getAllByText(
        'Confirmed',
      ).length,
    ).toBeGreaterThan(0)

    expect(
      screen.getAllByText(
        'Cancelled',
      ).length,
    ).toBeGreaterThan(0)
  })
})

// 6. Category selection

describe('Inbox category selection', () => {
  it('selects Direct Requests initially', () => {
    renderInbox()

    expect(
      screen.getByRole('button', {
        name: 'Direct Requests',
      }),
    ).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })

  it('switches to corroboration examples', () => {
    renderInbox()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Corroboration',
      }),
    )

    expect(
      screen.getByRole('button', {
        name: 'Corroboration',
      }),
    ).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })
})

// 7. Empty and unavailable states

describe('Inbox presentation states', () => {
  it('displays the empty pending state', () => {
    renderInbox([])

    expect(
      screen.getByText(
        'You have no pending requests.',
      ),
    ).toBeInTheDocument()
  })

  it('displays the empty completed state', () => {
    renderInbox([])

    selectStatus('completed')

    expect(
      screen.getByText(
        'You have no completed requests.',
      ),
    ).toBeInTheDocument()
  })

  it('distinguishes unavailable information', () => {
    render(<InboxPage />)

    expect(
      screen.getByText(
        'Inbox information is unavailable',
      ),
    ).toBeInTheDocument()
  })
})

// 8. Pagination

describe('Inbox pagination', () => {
  it('uses ten records per page', () => {
    const records = Array.from(
      { length: 12 },
      (_, index) => ({
        ...PENDING,

        id: `DP-${index}`,
      }),
    )

    renderInbox(records)

    expect(
      screen.getByText('Page 1 of 2'),
    ).toBeInTheDocument()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Next',
      }),
    )

    expect(
      screen.getByText('Page 2 of 2'),
    ).toBeInTheDocument()
  })

  it('resets pagination when status changes', () => {
    const records = Array.from(
      { length: 12 },
      (_, index) => ({
        ...PENDING,

        id: `DP-${index}`,
      }),
    )

    renderInbox(records)

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Next',
      }),
    )

    selectStatus('completed')
    selectStatus('pending')

    expect(
      screen.getByText('Page 1 of 2'),
    ).toBeInTheDocument()
  })
})
