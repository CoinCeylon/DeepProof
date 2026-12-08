import { useParams } from 'react-router'
import { mockDashboardRequests } from './dashboardMockData'

import { previewEvidence } from './previewVerificationEvidence'
import { useState, useMemo } from 'react'




import { RequestDetailsContent } from '../pages/RequestDetailsPage'
import { createServerClockSnapshot } from '../utils/time'

import {
  previewScenarios,
  getPreviewScenario,
  type PreviewScenario,
} from './requestDetailsMockData'

import '../index.css'
import '../styles/dashboard.css'
import './requestDetailsPreview.css'

if (!import.meta.env.DEV) {
  throw new Error('Development preview only.')
}

export function RequestDetailsPreview() {
  const { requestId } = useParams()

  const selectedRequest = mockDashboardRequests.find(
    request => request.requestId === requestId,
  )

  const scenarioMap: Record<string, PreviewScenario> = {
    req_mock_001: 'waiting',
    req_mock_002: 'authorised',
    req_mock_003: 'rejected',
    req_mock_004: 'insufficient',
    req_mock_005: 'waiting',
    req_mock_006: 'cancelled',
  }

  const [scenario, setScenario] =
    useState<PreviewScenario>(
      scenarioMap[requestId ?? ''] ?? 'waiting',
    )

  const data = useMemo(
    () => {
      const result = getPreviewScenario(scenario)

      if (!selectedRequest) return result

      return {
        details: {
          ...result.details,
          request: {
            ...result.details.request,
            ...selectedRequest,
            status: result.waitingStatus.requestStatus,
            description: 'Please verify this request.',
            recipientName:
              selectedRequest.amountMinor != null
                ? 'Example Recipient'
                : null,
            destinationAccount:
              selectedRequest.amountMinor != null
                ? 'DEMO-001'
                : null,
          },
        },
        waitingStatus: {
          ...result.waitingStatus,
          requestId: selectedRequest.requestId,
        },
      }
    },
    [scenario, selectedRequest],
  )

  const clock = useMemo(
    () => createServerClockSnapshot(
      data.waitingStatus.serverTime,
    ),
    [data],
  )

  return (
    <>
      <aside className="dp-preview-toolbar">
        <span>Development Preview - Mock Data</span>

        <select
          aria-label="Preview screen"
          value={scenario}
          onChange={event =>
            setScenario(
              event.target.value as PreviewScenario,
            )
          }
        >
          {Object.entries(previewScenarios).map(
            ([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ),
          )}
        </select>
      </aside>

      <RequestDetailsContent
        key={scenario}
        previewActions
        {...(scenario !== 'waiting'
          ? { previewEvidence: previewEvidence[scenario] }
          : {})}
        details={data.details}
        waitingStatus={data.waitingStatus}
        clock={clock}
        refresh={() => window.location.reload()}
        senderName={selectedRequest?.expectedSenderId ?? "Alex (Demo)"}
        circleName="Family Circle"
      />
    </>
  )
}
