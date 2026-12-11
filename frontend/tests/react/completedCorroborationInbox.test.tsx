import {
  cleanup,
  fireEvent,
  render,
  screen,
} from '@testing-library/react'

import {
  afterEach,
  describe,
  expect,
  it,
} from 'vitest'

import { InboxPage } from '../../src/pages/InboxPage'

import {
  toCompletedCorroborationInboxRecord,
} from '../../src/pages/ConsolidatedInboxPage'

import type {
  CompletedCorroboration,
} from '../../src/services/corroborationQueryApi'

const record: CompletedCorroboration = {
  requestId: 'req_1898e038-453f-4cb0-a95e-5aa836ec0530',
  requesterId: 'usr_history_requester',
  expectedSenderId: 'usr_sender',
  requestType: 'money',
  amountMinor: 10000,
  currency: 'LKR',
  requestStatus: 'delivered',
  policyVersion: 2,
  response: 'SUPPORTS_REQUEST',
  acceptedAt: '2026-12-09T12:30:00Z',
  policyDecisionId: 'decision_history',
  proofStatus: 'VERIFIED',
}

if (!HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute('open', '')
  }
}

if (!HTMLDialogElement.prototype.close) {
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute('open')
    this.dispatchEvent(new Event('close'))
  }
}

afterEach(cleanup)

describe('Completed corroboration inbox', () => {
  it.each([
    ['delivered', 'Completed'],
    ['confirmed', 'Completed'],
    ['rejected', 'Completed'],
    ['cancelled', 'Cancelled'],
    ['expired', 'Expired'],
  ] as const)(
    'preserves acceptance for %s requests',
    (requestStatus, expectedStatus) => {
      const result = toCompletedCorroborationInboxRecord({
        ...record,
        requestStatus,
      })

      expect(result.status).toBe(expectedStatus)
      expect(result.category).toBe('corroboration')
      expect(result.response).toBe('Supports Request')
      expect(result.proofStatus).toBe('VERIFIED')
      expect(result.policyVersion).toBe(2)
      expect(result.completedAt).toBeTruthy()
      expect(result.outcome).toBeUndefined()
      expect(result.cancelledAt).toBeUndefined()
    },
  )

  it('preserves a concern independently of request outcome', () => {
    const result = toCompletedCorroborationInboxRecord({
      ...record,
      requestStatus: 'confirmed',
      response: 'RAISES_CONCERN',
    })

    expect(result.response).toBe('Raises Concern')
    expect(result.outcome).toBeUndefined()
  })

  function view() {
    return (
      <InboxPage
        preview={false}
        initialCategory="corroboration"
        initialFilter="completed"
        corroborationHistoryEnabled
        corroborationHistoryRecords={[
          toCompletedCorroborationInboxRecord(record),
        ]}
      />
    )
  }

  it('shows the authoritative completed response', () => {
    render(view())

    expect(
      screen.getAllByText('Name unavailable').length,
    ).toBeGreaterThan(0)
    expect(
      screen.queryAllByText('usr_history_requester'),
    ).toHaveLength(0)

    expect(
      screen.getAllByText('Supports Request').length,
    ).toBeGreaterThan(0)

    expect(
      screen.queryByRole('button', { name: 'Review' }),
    ).toBeNull()
  })

  it('opens a read-only historical record', () => {
    render(view())

    fireEvent.click(
      screen.getAllByRole('button', {
        name: 'View Response',
      })[0]!,
    )

    expect(screen.getByText('Midnight Proof')).toBeTruthy()
    expect(screen.getByText('Verified')).toBeTruthy()
    expect(screen.getByText('decision_history')).toBeTruthy()

    expect(
      screen.queryByRole('button', {
        name: 'Supports Request',
      }),
    ).toBeNull()

    expect(
      screen.queryByRole('button', {
        name: 'Raises Concern',
      }),
    ).toBeNull()
  })

  it('hides history during refresh', () => {
    const result = render(view())

    result.rerender(
      <InboxPage
        initialCategory="corroboration"
        initialFilter="completed"
        corroborationHistoryEnabled
        corroborationHistoryLoading
        corroborationHistoryRecords={[
          toCompletedCorroborationInboxRecord(record),
        ]}
      />,
    )

    expect(
      screen.queryByText('usr_history_requester'),
    ).toBeNull()
  })

  it('hides history after retrieval failure', () => {
    const result = render(view())

    result.rerender(
      <InboxPage
        initialCategory="corroboration"
        initialFilter="completed"
        corroborationHistoryEnabled
        corroborationHistoryError="History unavailable"
        corroborationHistoryRecords={[
          toCompletedCorroborationInboxRecord(record),
        ]}
      />,
    )

    expect(screen.getByRole('alert')).toBeTruthy()

    expect(
      screen.queryByText('usr_history_requester'),
    ).toBeNull()
  })

  it('does not expose history when access is disabled', () => {
    render(
      <InboxPage
        initialCategory="corroboration"
        initialFilter="completed"
        corroborationHistoryEnabled={false}
        corroborationHistoryRecords={[
          toCompletedCorroborationInboxRecord(record),
        ]}
      />,
    )

    expect(
      screen.queryByText('usr_history_requester'),
    ).toBeNull()
  })

  it('separates pending and completed corroboration', () => {
    render(
      <InboxPage
        initialCategory="corroboration"
        initialFilter="pending"
        corroborationHistoryEnabled
        corroborationHistoryRecords={[
          toCompletedCorroborationInboxRecord(record),
        ]}
        renderCorroboration={() => <p>Pending opportunities</p>}
      />,
    )

    expect(screen.getByText('Pending opportunities')).toBeTruthy()

    fireEvent.change(
      screen.getByLabelText('Status filter'),
      { target: { value: 'completed' } },
    )

    expect(
      screen.queryByText('Pending opportunities'),
    ).toBeNull()

    expect(
      screen.getAllByText('Name unavailable').length,
    ).toBeGreaterThan(0)
    expect(
      screen.queryAllByText('usr_history_requester'),
    ).toHaveLength(0)
  })
})