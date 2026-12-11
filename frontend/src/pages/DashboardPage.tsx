import { useRequestDirectory } from '../hooks/useRequestDirectory'
import type { RequestDirectory } from '../hooks/useRequestDirectory'
import { useState } from 'react'
import { ConnectedRequestCreation } from '../components/requests/ConnectedRequestCreation'
import { RequestCreationWorkflow } from '../components/requests/RequestCreationWorkflow'
import type { RequestCreationOptions } from '../components/requests/RequestCreationWorkflow'

import { DashboardRecentActivity } from '../components/requests/DashboardRecentActivity'

import {
  Link,
  useNavigate,
} from 'react-router'

import {
  ShieldCheck,
  Clock,
  Inbox,
  FileText,
  ArrowRight,
  Plus,
  RefreshCw,
} from 'lucide-react'

import {
  Button,
  Card,
  PageHeader,
  LoadingState,
  EmptyState,
  ErrorState,
} from '../components/ui'

import {
  useMyRequests,
} from '../hooks/useMyRequests'

import {
  getRequestStatistics,
  sortRequests,
} from '../utils/requestPresentation'

import {
  RequestTable,
} from '../components/requests/RequestTable'

import '../styles/requestFeatures.css'
import '../styles/dashboard.css'

export function DashboardPage() {
  const query = useMyRequests()

  const directory = useRequestDirectory()
  return <DashboardContent {...query} connectedCreation directory={directory} />
}

export function DashboardContent({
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
  const navigate = useNavigate()
  const [creationOpen, setCreationOpen] = useState(false)
  const [previewComplete, setPreviewComplete] = useState(false)

  const requests =
    state.status === 'success'
      ? state.data.requests
      : null

  const statistics =
    requests !== null
      ? getRequestStatistics(requests)
      : null

  const recentRequests =
    requests !== null
      ? sortRequests(requests).slice(0, 5)
      : []

  function refreshDashboard() {
    directory?.refresh()
    refresh()
  }

  function openRequestCreation() {
    setPreviewComplete(false); setCreationOpen(true)
  }

  return (
    <div className="dp-feature-page dp-dashboard-page">

      {creationOpen && connectedCreation && (
        <ConnectedRequestCreation
          onClose={() => setCreationOpen(false)}
          onCreated={requestId => {
            setCreationOpen(false)
            refresh()
            navigate(`/requests/${encodeURIComponent(requestId)}`)
          }}
          onUncertain={() => {
            setCreationOpen(false)
            navigate('/requests')
          }}
        />
      )}

      {creationOpen && !connectedCreation && import.meta.env.DEV && creationOptions && (
        <RequestCreationWorkflow
          options={creationOptions}
          onClose={() => setCreationOpen(false)}
          onPreviewComplete={() => {
            setCreationOpen(false)
            setPreviewComplete(true)
          }}
        />
      )}

      {creationOpen && !connectedCreation && (!import.meta.env.DEV || !creationOptions) && (
        <Card>
          <p>Request creation is currently unavailable.</p>
          <Button
            variant="secondary"
            onClick={() => setCreationOpen(false)}
          >
            Close
          </Button>
        </Card>
      )}

      {previewComplete && import.meta.env.DEV && (
        <Card>
          <p role="status">
            Preview submission completed. No real request was created.
          </p>
          <Button
            variant="secondary"
            onClick={() => setPreviewComplete(false)}
          >
            Dismiss
          </Button>
        </Card>
      )}

      {/* 1. Page header */}

      <PageHeader
        title="Dashboard"
        description="Manage your verification requests and trusted interactions."
        actions={
          <Button
            variant="secondary"
            leadingIcon={<RefreshCw size={16} />}
            onClick={refreshDashboard}
            loading={state.status === 'loading'}
            loadingText="Refreshing..."
            disabled={state.status === 'idle'}
          >
            Refresh
          </Button>
        }
      />

      {/* 2. Dashboard hero banner */}

      <section
        className="dp-dashboard-hero"
        aria-labelledby="dashboard-welcome"
      >
        <div
          className="dp-dashboard-hero-icon"
          aria-hidden="true"
        >
          <ShieldCheck
            size={64}
            strokeWidth={1.8}
          />
        </div>

        <div className="dp-dashboard-hero-content">
          <h2 id="dashboard-welcome">
            Trust beyond appearances.
          </h2>

          <p>
            Received a suspicious message, voice
            call, video or financial request?
            Verify it with your trusted circle
            before taking action.
          </p>
        </div>

        <Button
          variant="primary"
          size="lg"
          leadingIcon={<Plus size={20} />}
          onClick={openRequestCreation}
        >
          Check a Request
        </Button>
      </section>

      {/* 3. Request overview */}

      <section
        className="dp-feature-section"
        aria-labelledby="dashboard-overview"
      >
        <div className="dp-feature-section-header">
          <h2 id="dashboard-overview">
            Request Overview
          </h2>
        </div>

        <div className="dp-dashboard-stats">

          {/* 3.1 Total requests */}

          <div className="dp-dashboard-stat">
            <span className="dp-dashboard-stat-icon">
              <FileText
                size={22}
                aria-hidden="true"
              />
            </span>

            <span className="dp-dashboard-stat-label">
              Total Requests
            </span>

            <strong className="dp-dashboard-stat-value">
              {statistics?.total ?? '—'}
            </strong>

            <Link
              className="dp-request-table-link"
              to="/requests"
            >
              View requests

              <ArrowRight
                size={16}
                aria-hidden="true"
              />
            </Link>
          </div>

          {/* 3.2 Pending requests */}

          <div className="dp-dashboard-stat">
            <span className="dp-dashboard-stat-icon">
              <Clock
                size={22}
                aria-hidden="true"
              />
            </span>

            <span className="dp-dashboard-stat-label">
              Pending Requests
            </span>

            <strong className="dp-dashboard-stat-value">
              {statistics?.pending ?? '—'}
            </strong>

            <Link
              className="dp-request-table-link"
              to="/requests?status=pending"
            >
              View pending

              <ArrowRight
                size={16}
                aria-hidden="true"
              />
            </Link>
          </div>

          {/* 3.3 Completed request lifecycles */}

          <div className="dp-dashboard-stat">
            <span className="dp-dashboard-stat-icon">
              <ShieldCheck
                size={22}
                aria-hidden="true"
              />
            </span>

            <span className="dp-dashboard-stat-label">
              Completed Lifecycles
            </span>

            <strong className="dp-dashboard-stat-value">
              {statistics !== null
                ? statistics.total -
                  statistics.pending
                : '—'}
            </strong>

            <Link
              className="dp-request-table-link"
              to="/requests?status=completed"
            >
              View completed

              <ArrowRight
                size={16}
                aria-hidden="true"
              />
            </Link>
          </div>

          {/* 3.4 Incoming requests */}

          <div className="dp-dashboard-stat">
            <span className="dp-dashboard-stat-icon">
              <Inbox
                size={22}
                aria-hidden="true"
              />
            </span>

            <span className="dp-dashboard-stat-label">
              Incoming Requests
            </span>

            <strong className="dp-dashboard-stat-value">
              Inbox
            </strong>

            <Link
              className="dp-request-table-link"
              to="/inbox"
            >
              Open inbox

              <ArrowRight
                size={16}
                aria-hidden="true"
              />
            </Link>
          </div>

        </div>
      </section>

      {/* 4. Recent requests */}

      <section
        className="dp-feature-section"
        aria-labelledby="recent-requests"
      >
        <div className="dp-feature-section-header">
          <h2 id="recent-requests">
            Recent Requests
          </h2>

          <Button
            variant="ghost"
            trailingIcon={<ArrowRight size={16} />}
            onClick={() => navigate('/requests')}
          >
            View All Requests
          </Button>
        </div>

        <Card>

          {/* 4.1 Loading state */}

          {(state.status === 'loading' ||
            state.status === 'idle') && (
            <LoadingState
              message="Loading your requests..."
            />
          )}

          {/* 4.2 Error state */}

          {state.status === 'error' && (
            <ErrorState
              title="Unable to load requests"
              description={state.error.message}
              onRetry={refreshDashboard}
            />
          )}

          {/* 4.3 Empty state */}

          {state.status === 'success' &&
            recentRequests.length === 0 && (
              <EmptyState
                title="No recent requests"
                description="Your latest requests will appear here."
              />
            )}

          {/* 4.4 Successful request list */}

          {state.status === 'success' &&
            recentRequests.length > 0 && (
              <>
                <div className="dp-dashboard-desktop-activity">
                  <RequestTable
                    requests={recentRequests}
                    caption="Recent verification requests"
                    {...(directory ? { directory } : {})}
                  />
                </div>

                <DashboardRecentActivity
                  requests={recentRequests}
                />
              </>
            )}

        </Card>
      </section>

      {/* 5. Verification lifecycle disclaimer */}

      <aside className="dp-request-notice">
        Request statuses are not verification results. Open a request to view its verification status.
      </aside>

    </div>
  )
}
