import { previewEvidence } from './previewVerificationEvidence'
import { StrictMode, useState, useMemo } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Routes, Route } from 'react-router'

import { AppLayout } from '../components/layout/AppLayout'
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
  const [scenario, setScenario] =
    useState<PreviewScenario>('authorised')

  const data = useMemo(
    () => getPreviewScenario(scenario),
    [scenario],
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
        senderName="Alex (Demo)"
        circleName="Family Circle"
      />
    </>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MemoryRouter initialEntries={['/requests/req_mock_001']}>
      <Routes>
        <Route element={<AppLayout />}>
          <Route
            path="/requests/:requestId"
            element={<RequestDetailsPreview />}
          />
        </Route>
      </Routes>
    </MemoryRouter>
  </StrictMode>,
)
