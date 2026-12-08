/**
 * DeepProof - Inbox
 *
 * Frame 11A - Pending direct requests.
 * Frame 11C - Completed activity.
 * Frame 11D - Completed activity with cancellation.
 *
 * Independent frontend presentation using
 * shared components and design tokens.
 *
 * Authoritative data integration is deferred.
 */

import { useState, type ReactNode } from 'react'

import { BackgroundWaves } from '../components/common/BackgroundWaves'

import {
  Button,
  Card,
  DataTable,
  Dialog,
  EmptyState,
  Pagination,
  Select,
} from '../components/ui'

import type {
  DataTableColumn,
} from '../components/ui'

import './inbox-page.css'

// 1. Presentation types

export type InboxFilter =
  | 'pending'
  | 'completed'

export type InboxCategory =
  | 'direct'
  | 'corroboration'

export type InboxStatus =
  | 'Pending'
  | 'Completed'
  | 'Cancelled'
  | 'Expired'

export interface InboxRecord {
  readonly id: string
  readonly requester: string
  readonly title: string
  readonly summary: string

  readonly category: InboxCategory
  readonly status: InboxStatus

  readonly timeRemaining?: string

  readonly response?:
    | 'Confirmed'
    | 'Rejected'
    | 'Recorded'
    | 'No response recorded'

  readonly completedAt?: string
  readonly cancelledAt?: string
}

interface InboxPageProps {
  readonly records?: readonly InboxRecord[] | undefined
  readonly initialFilter?: InboxFilter
  readonly initialCategory?: InboxCategory
  readonly embeddedPreview?: boolean
  readonly preview?: boolean
  readonly loading?: boolean
  readonly error?: string | undefined
  readonly onRefresh?: () => void
  readonly renderCorroboration?: (onBack: () => void) => ReactNode

  readonly onReviewDirect?:
    (record: InboxRecord) => void
}

// 2. Presentation settings

const PAGE_SIZE = 10

const STATUS_OPTIONS = [
  {
    value: 'pending',
    label: 'Pending',
  },
  {
    value: 'completed',
    label: 'Completed',
  },
]

// 3. Request information

function RequestInformation({
  record,
}: {
  readonly record: InboxRecord
}) {
  return (
    <div className="inbox-request-information">
      <strong>{record.title}</strong>

      <p>{record.summary}</p>
    </div>
  )
}

// 4. Lifecycle status

function StatusIndicator({
  record,
}: {
  readonly record: InboxRecord
}) {
  return (
    <div className="inbox-status-information">
      <span
        className={
          `inbox-status inbox-status--${record.status.toLowerCase()}`
        }
      >
        {record.status === 'Completed'
  ? record.response ?? 'Completed'
  : record.status === 'Cancelled'
    ? 'Cancelled – No response'
    : record.status === 'Expired'
      ? 'Expired – No response'
      : record.status}
      </span>

      {record.status === 'Cancelled' && (
        <span className="inbox-secondary-text">
          Cancelled by requester
        </span>
      )}
    </div>
  )
}

// 5. Response or remaining time

function RecordInformation({
  record,
  filter,
}: {
  readonly record: InboxRecord
  readonly filter: InboxFilter
}) {
  if (filter === 'pending') {
    return (
      <span className="inbox-countdown">
        {record.timeRemaining ?? '—'}
      </span>
    )
  }

  return (
    <div className="inbox-response-information">
      <span>
        {record.cancelledAt ?? record.completedAt ?? 'Unavailable'}
      </span>

      {record.status === 'Cancelled' &&
        record.cancelledAt && (
          <span className="inbox-secondary-text">
            {record.cancelledAt}
          </span>
        )}
    </div>
  )
}

// 6. Record action

function RecordAction({
  record,
  onSelect,
}: {
  readonly record: InboxRecord
  readonly onSelect:
    (record: InboxRecord) => void
}) {
  const isPending =
    record.status === 'Pending'

  const hasResponse =
    record.response !== undefined &&
    record.response !== 'No response recorded'

  const label = isPending
    ? 'Review'
    : record.status === 'Cancelled' ||
        !hasResponse
      ? 'View Details'
      : 'View Response'

  return (
    <Button
      variant={
        isPending
          ? 'primary'
          : 'secondary'
      }
      className={
        isPending
          ? 'inbox-review-button'
          : 'inbox-history-button'
      }
      onClick={() => onSelect(record)}
    >
      {label}
    </Button>
  )
}

// 7. Desktop request table

function InboxTable({
  records,
  filter,
  onSelect,
}: {
  readonly records: readonly InboxRecord[]
  readonly filter: InboxFilter

  readonly onSelect:
    (record: InboxRecord) => void
}) {
  const columns:
    DataTableColumn<InboxRecord>[] = [
      {
        key: 'requester',
        header: 'Requester',

        render: record => (
          <strong className="inbox-requester">
            {record.requester}
          </strong>
        ),
      },
      {
        key: 'request',
        header: 'Request',

        render: record => (
          <RequestInformation
            record={record}
          />
        ),
      },
      {
        key: 'response',

        header:
          filter === 'pending'
            ? 'Time remaining'
            : 'Completed at',

        render: record => (
          <RecordInformation
            record={record}
            filter={filter}
          />
        ),
      },
      {
        key: 'status',
        header: 'Status',

        render: record => (
          <StatusIndicator
            record={record}
          />
        ),
      },
      {
        key: 'action',
        header: 'Action',
        align: 'center',

        render: record => (
          <RecordAction
            record={record}
            onSelect={onSelect}
          />
        ),
      },
    ]

  return (
    <div className="inbox-desktop-records">
      <DataTable
        caption={
          filter === 'pending'
            ? 'Pending requests'
            : 'Completed activity'
        }
        columns={columns}
        rows={records}
        getRowKey={record => record.id}
      />
    </div>
  )
}

// 8. Responsive mobile request cards

function InboxCards({
  records,
  filter,
  onSelect,
}: {
  readonly records: readonly InboxRecord[]
  readonly filter: InboxFilter

  readonly onSelect:
    (record: InboxRecord) => void
}) {
  return (
    <div className="inbox-mobile-records">
      {records.map(record => (
        <Card
          key={record.id}
          className="inbox-mobile-card"
          padding="md"
        >
          <div className="inbox-card-top">
            <strong className="inbox-requester">
              {record.requester}
            </strong>

            <StatusIndicator
              record={record}
            />
          </div>

          <RequestInformation
            record={record}
          />

          <div className="inbox-card-bottom">
            <div className="inbox-card-metadata">
              <span className="inbox-field-label">
                {filter === 'pending'
                  ? 'Time remaining'
                  : 'Completed at'}
              </span>

              <RecordInformation
                record={record}
                filter={filter}
              />
            </div>

            <RecordAction
              record={record}
              onSelect={onSelect}
            />
          </div>
        </Card>
      ))}
    </div>
  )
}

// 9. Inbox page

export function InboxPage({
  records,
  initialFilter = 'pending',
  initialCategory = 'direct',
  embeddedPreview = false,
  preview = false,
  loading = false,
  error,
  onRefresh,
  renderCorroboration,
  onReviewDirect,
}: InboxPageProps) {
  const [category, setCategory] =
    useState<InboxCategory>(initialCategory)

  const [filter, setFilter] =
    useState<InboxFilter>(initialFilter)

  const [page, setPage] =
    useState(1)

  const [
    selectedRecord,
    setSelectedRecord,
  ] = useState<InboxRecord | null>(
    null,
  )

  const filteredRecords =
    (records ?? []).filter(record => {
      const categoryMatches =
        record.category === category

      const statusMatches =
        filter === 'pending'
          ? record.status === 'Pending'
          : record.status !== 'Pending'

      return categoryMatches &&
        statusMatches
    })

  const pageCount = Math.ceil(
    filteredRecords.length / PAGE_SIZE,
  )

  const currentPage = Math.min(
    page,
    Math.max(1, pageCount),
  )

  const visibleRecords =
    filteredRecords.slice(
      (currentPage - 1) * PAGE_SIZE,
      currentPage * PAGE_SIZE,
    )

  function selectRecord(
    record: InboxRecord,
  ) {
    if (
      record.category === 'direct' &&
      record.status === 'Pending' &&
      onReviewDirect
    ) {
      onReviewDirect(record)
      return
    }

    setSelectedRecord(record)
  }

  function changeFilter(value: string) {
    if (
      value !== 'pending' &&
      value !== 'completed'
    ) {
      return
    }

    setFilter(value)
    setPage(1)
    setSelectedRecord(null)
  }

  function changeCategory(
    value: InboxCategory,
  ) {
    setCategory(value)
    setPage(1)
    setSelectedRecord(null)
  }



  return (
    <section
      className="inbox-page"
      aria-labelledby="inbox-heading"
    >
      {preview && !embeddedPreview && (<div
        className="inbox-background"
        aria-hidden="true"
      >
        <BackgroundWaves />
      </div>)}

      {/* 10. Page introduction */}

      <div className="inbox-heading">
        <h1 id="inbox-heading">
          Inbox
        </h1>

        <p>
          Review verification requests from your trusted circle.
        </p>
      </div>

      {/* 11. Category and status controls */}

      <div className="inbox-filter-row">
        <div
          className="inbox-category-controls"
          role="group"
          aria-label="Request category"
        >
          <button
            type="button"
            aria-pressed={
              category === 'direct'
            }
            onClick={() =>
              changeCategory('direct')
            }
          >
            Direct Requests
          </button>

          <button
            type="button"
            aria-pressed={
              category === 'corroboration'
            }
            onClick={() =>
              changeCategory('corroboration')
            }
          >
            Corroboration
          </button>
        </div>

      </div>

      {category === 'corroboration' && renderCorroboration ? (
        renderCorroboration(() => changeCategory('direct'))
      ) : (
        <>
        <section
        className="inbox-direct-panel"
        aria-labelledby="inbox-direct-heading"
      >
        <div className="inbox-direct-heading">
          <h2 id="inbox-direct-heading">Direct Requests</h2>
          <p>Review and respond to incoming verification requests.</p>
        </div>

<div className="inbox-status-filter">
          <Select
            label="Status filter"
            options={STATUS_OPTIONS}
            value={filter}
            onChange={event =>
              changeFilter(event.target.value)
            }
          />
        </div>

      {/* 12. Inbox content */}

      {loading && filter === 'pending' ? (
        <Card padding="lg">
          <p role="status">Loading direct requests...</p>
        </Card>
      ) : !preview && filter === 'completed' ? (
        <Card padding="lg">
          <EmptyState
            title="Completed activity unavailable"
            description="The current backend does not provide completed or cancelled Inbox history."
          />
        </Card>
      ) : error ? (
        <Card padding="lg">
          <p role="alert">{error}</p>
          {onRefresh && (
            <Button variant="secondary" onClick={onRefresh}>
              Retry
            </Button>
          )}
        </Card>
      ) : records === undefined ? (
        <Card
          className="inbox-empty-card"
          padding="lg"
        >
          <EmptyState
            title="Inbox information is unavailable"
            description="Please check again later."
          />
        </Card>
      ) : filteredRecords.length === 0 ? (
        <Card
          className="inbox-empty-card"
          padding="lg"
        >
          <EmptyState
            title={
              filter === 'pending'
                ? 'You have no pending requests.'
                : 'You have no completed requests.'
            }
            description={
              filter === 'pending'
                ? 'New requests will appear here when they are available.'
                : 'Your completed activity will appear here.'
            }
            action={
              <Button
                variant="ghost"
                onClick={() =>
                  changeFilter(
                    filter === 'pending'
                      ? 'completed'
                      : 'pending',
                  )
                }
              >
                {filter === 'pending'
                  ? 'View completed requests'
                  : 'View pending requests'}
              </Button>
            }
          />
        </Card>
      ) : (
        <>
          <InboxTable
            records={visibleRecords}
            filter={filter}
            onSelect={selectRecord}
          />

          <InboxCards
            records={visibleRecords}
            filter={filter}
            onSelect={selectRecord}
          />
        </>
      )}

      {/* 13. Pagination */}

      {pageCount > 1 && (
        <div className="inbox-pagination">
          <Pagination
            page={currentPage}
            pageCount={pageCount}
            onPageChange={setPage}
            label="Inbox pagination"
          />
        </div>
      )}

      {/* 14. Request guidance */}

      <p className="inbox-guidance">
        {filter === 'pending'
          ? 'Requests must be reviewed before they expire.'
          : 'Completed requests remain available for reference. Cancelled requests cannot accept new responses.'}
      </p>
      </section>

      {/* 15. Read-only details presentation */}

      {selectedRecord && (
        <Dialog
          open
          title={
            selectedRecord.status === 'Pending'
              ? 'Request preview'
              : selectedRecord.status ===
                  'Cancelled'
                ? 'Cancelled request details'
                : selectedRecord.response ===
                    undefined ||
                    selectedRecord.response ===
                      'No response recorded'
                  ? 'Request details'
                  : 'Recorded response'
          }
          onClose={() =>
            setSelectedRecord(null)
          }
        >
          <div className="inbox-dialog-content">
            <RequestInformation
              record={selectedRecord}
            />

            <dl className="inbox-detail-list">
              <div>
                <dt>Requester</dt>

                <dd>
                  {selectedRecord.requester}
                </dd>
              </div>

              <div>
                <dt>Request ID</dt>

                <dd>
                  {selectedRecord.id}
                </dd>
              </div>

              <div>
                <dt>Status</dt>

                <dd>
                  <StatusIndicator
                    record={selectedRecord}
                  />
                </dd>
              </div>

              {selectedRecord.status !==
                'Pending' && (
                  <div>
                    <dt>Response</dt>

                    <dd>
                      {selectedRecord.response ??
                        'No response recorded'}
                    </dd>
                  </div>
                )}

              {selectedRecord.cancelledAt && (
                <div>
                  <dt>Cancelled at</dt>

                  <dd>
                    {selectedRecord.cancelledAt}
                  </dd>
                </div>
              )}
            </dl>

            {selectedRecord.status ===
              'Cancelled' && (
                <p>
                  This request cannot accept
                  new responses. Previously
                  recorded responses remain
                  part of its history.
                </p>
              )}

            {preview && (
              <p className="inbox-secondary-text">
                Example information only.
                No verification decision
                will be submitted.
              </p>
            )}
          </div>
        </Dialog>
      )}
        </>
      )}
    </section>
  )
}