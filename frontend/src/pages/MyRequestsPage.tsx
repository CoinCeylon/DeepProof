import { useRequestDirectory } from '../hooks/useRequestDirectory'
import type { RequestDirectory } from '../hooks/useRequestDirectory'
import { RequestCreationWorkflow } from '../components/requests/RequestCreationWorkflow'
import { ConnectedRequestCreation } from '../components/requests/ConnectedRequestCreation'
import type { RequestCreationOptions } from '../components/requests/RequestCreationWorkflow'

import '../styles/myRequests.css'
import { MyRequestsMobileTable } from '../components/requests/MyRequestsMobileTable'
import { useState } from 'react'

import {
  useSearchParams,
  useNavigate,
} from 'react-router'

import {
  Plus,
  RefreshCw,
} from 'lucide-react'

import {
  Button,
  Card,
  PageHeader,
  Input,
  Select,
  Pagination,
  LoadingState,
  EmptyState,
  ErrorState,
  Alert,
} from '../components/ui'

import {
  useMyRequests,
} from '../hooks/useMyRequests'

import {
  filterRequests,
  isPendingRequest,
} from '../utils/requestPresentation'

import type {
  RequestFilter,
  RequestSort,
} from '../utils/requestPresentation'

import {
  RequestTable,
} from '../components/requests/RequestTable'

import '../styles/requestFeatures.css'
import '../styles/dashboard.css'

type PageFilter =
  RequestFilter |
  'pending' |
  'completed'

const PAGE_SIZE = 10

const STATUS_OPTIONS = [
  { value: 'all', label: 'All Statuses' },
  { value: 'pending', label: 'Pending' },
  { value: 'completed', label: 'Completed Lifecycles' },
  { value: 'created', label: 'Created' },
  { value: 'delivered', label: 'Awaiting Verification' },
  { value: 'confirmed', label: 'Sender Confirmed' },
  { value: 'rejected', label: 'Sender Rejected' },
  { value: 'expired', label: 'Expired' },
  { value: 'cancelled', label: 'Cancelled' },
]

const SORT_OPTIONS = [
  { value: 'newest', label: 'Newest First' },
  { value: 'oldest', label: 'Oldest First' },
]

function isPageFilter(
  value: string | null,
): value is PageFilter {
  return STATUS_OPTIONS.some(
    option => option.value === value,
  )
}

export function MyRequestsPage() {
  const query = useMyRequests()

  const directory = useRequestDirectory()
  return <MyRequestsContent {...query} directory={directory} connectedCreation />
}

export function MyRequestsContent({
  state,
  refresh,
  creationOptions,
  connectedCreation = false,
  directory,
}: ReturnType<typeof useMyRequests> & {
  creationOptions?: RequestCreationOptions
  connectedCreation?: boolean
  directory?: RequestDirectory
}) {
  const [
    searchParams,
    setSearchParams,
  ] = useSearchParams()
  const navigate = useNavigate()



  const [previewComplete, setPreviewComplete] = useState(false)

  const [search, setSearch] = useState('')

  const [sort, setSort] =
    useState<RequestSort>('newest')

  const [page, setPage] = useState(1)

  const statusParam =
    searchParams.get('status')

  const filter: PageFilter =
    isPageFilter(statusParam)
      ? statusParam
      : 'all'

  const creationRequested =
    searchParams.get('create') === 'true'

  const requests =
    state.status === 'success'
      ? state.data.requests
      : []

  const lifecycleRequests =
    filter === 'pending'
      ? requests.filter(isPendingRequest)
      : filter === 'completed'
        ? requests.filter(
            request => !isPendingRequest(request),
          )
        : requests

  const exactFilter: RequestFilter =
    filter === 'pending' ||
    filter === 'completed'
      ? 'all'
      : filter

  const matchingRequestIds = new Set(
    filterRequests(
      lifecycleRequests,
      search,
      exactFilter,
      sort,
    ).map(request => request.requestId),
  )

  const normalizedSearch = search.trim().toLowerCase()

  const filteredRequests = filterRequests(
    lifecycleRequests,
    '',
    exactFilter,
    sort,
  ).filter(request =>
    matchingRequestIds.has(request.requestId) ||
    (
      directory?.ready === true &&
      normalizedSearch.length > 0 &&
      directory.resolveMemberName(
        request.circleId,
        request.expectedSenderId,
      ) !== 'Name unavailable' &&
      directory.resolveMemberName(
        request.circleId,
        request.expectedSenderId,
      ).toLowerCase().includes(normalizedSearch)
    ),
  )

  const pageCount = Math.ceil(
    filteredRequests.length / PAGE_SIZE,
  )

  const currentPage = Math.min(
    page,
    Math.max(1, pageCount),
  )

  const firstIndex =
    (currentPage - 1) * PAGE_SIZE

  const visibleRequests =
    filteredRequests.slice(
      firstIndex,
      firstIndex + PAGE_SIZE,
    )

  function updateFilter(value: string) {
    if (!isPageFilter(value)) {
      return
    }

    setPage(1)

    setSearchParams(previous => {
      const next = new URLSearchParams(previous)

      if (value === 'all') {
        next.delete('status')
      } else {
        next.set('status', value)
      }

      return next
    })
  }

  function updateCreation(open: boolean) {
    setSearchParams(previous => {
      const next = new URLSearchParams(previous)

      if (open) {
        next.set('create', 'true')
      } else {
        next.delete('create')
      }

      return next
    })
  }

  function clearFilters() {
    setSearch('')
    setSort('newest')
    setPage(1)
    updateFilter('all')
  }

  function refreshRequests() {
    setPage(1)
    directory?.refresh()
    refresh()
  }

  return (
    <div className="dp-feature-page dp-my-requests-page">

      <PageHeader
        title="My Requests"
        description="View and manage your verification requests."
        actions={
          <div className="dp-feature-actions dp-my-requests-header-actions">

            <Button
              variant="secondary"
              onClick={refreshRequests}
              disabled={
                state.status === 'loading' ||
                state.status === 'idle'
              }
              leadingIcon={<RefreshCw size={16} aria-hidden="true" />}
            >
              Refresh
            </Button>

            <Button
              onClick={() => updateCreation(true)}
              leadingIcon={<Plus size={18} aria-hidden="true" />}
            >
              Check a Request
            </Button>

          </div>
        }
      />

      {creationRequested && connectedCreation && (
        <ConnectedRequestCreation
          onClose={() => updateCreation(false)}
          onCreated={requestId => {
            refreshRequests()
            navigate(
              `/requests/${encodeURIComponent(requestId)}`,
              { replace: true },
            )
          }}
          onUncertain={() => {
            updateCreation(false)
            refreshRequests()
          }}
        />
      )}

      {creationRequested && !connectedCreation && creationOptions && (
        <RequestCreationWorkflow
          options={creationOptions}
          onClose={() => updateCreation(false)}
          onPreviewComplete={() => {
            updateCreation(false)
            setPreviewComplete(true)
          }}
        />
      )}

      {previewComplete && !connectedCreation && (
        <Alert variant="info" title="Preview completed">
          <p>No request was sent. This was a development preview.</p>
          <Button
            variant="secondary"
            onClick={() => setPreviewComplete(false)}
          >
            Dismiss
          </Button>
        </Alert>
      )}

      {creationRequested && !connectedCreation && !creationOptions && (
        <Alert
          variant="info"
          title="Request creation"
        >
          <p>
            The request creation form is not
            available yet. It will be connected
            during the next implementation phase.
          </p>

          <Button
            variant="secondary"
            onClick={() => updateCreation(false)}
          >
            Close
          </Button>
        </Alert>
      )}

      <Card>
        <div className="dp-request-filters">

          <Input
            label="Search Requests"
            placeholder="Search requests..."
            value={search}
            onChange={event => {
              setSearch(event.target.value)
              setPage(1)
            }}
          />

          <Select
            label="Status"
            options={STATUS_OPTIONS}
            value={filter}
            onChange={event =>
              updateFilter(event.target.value)
            }
          />

          <Select
            label="Sort By"
            options={SORT_OPTIONS}
            value={sort}
            onChange={event => {
              const value = event.target.value

              if (
                value === 'newest' ||
                value === 'oldest'
              ) {
                setSort(value)
                setPage(1)
              }
            }}
          />

        </div>
      </Card>

      <section
        className="dp-feature-section"
        aria-label="Request list"
      >
        <Card>

          {(state.status === 'loading' ||
            state.status === 'idle') && (
            <LoadingState
              message="Loading your requests..."
            />
          )}

          {state.status === 'error' && (
            <ErrorState
              title="Unable to load requests"
              description={state.error.message}
              onRetry={refreshRequests}
            />
          )}

          {state.status === 'success' &&
            requests.length === 0 && (
              <EmptyState
                title="No requests yet"
                description="Create a verification request to get started."
                action={
                  <Button
                    onClick={() =>
                      updateCreation(true)
                    }
                  >
                    Check a Request
                  </Button>
                }
              />
            )}

          {state.status === 'success' &&
            requests.length > 0 &&
            filteredRequests.length === 0 && (
              <EmptyState
                title="No matching requests"
                description="Try changing your search or status filter."
                action={
                  <Button
                    variant="secondary"
                    onClick={clearFilters}
                  >
                    Clear Filters
                  </Button>
                }
              />
            )}

          {state.status === 'success' &&
            filteredRequests.length > 0 && (
              <>

                <div
                  className="dp-request-list-summary"
                  aria-live="polite"
                >
                  Showing {firstIndex + 1}–
                  {firstIndex + visibleRequests.length}
                  {' '}of {filteredRequests.length}
                  {' '}requests
                </div>

                <RequestTable
                  requests={visibleRequests}
                  caption="My verification requests"
                  {...(directory ? { directory } : {})}
                />
<MyRequestsMobileTable
      requests={visibleRequests}
      {...(directory ? { directory } : {})}
    />

                <Pagination
                  page={currentPage}
                  pageCount={pageCount}
                  onPageChange={setPage}
                />

              </>
            )}

        </Card>
      </section>

      <aside className="dp-request-notice">
        Request statuses are not verification results. Open a request to view its verification status.
      </aside>

    </div>
  )
}
