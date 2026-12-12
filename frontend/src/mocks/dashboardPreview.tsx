import { RequestDetailsPreview } from './RequestDetailsPreviewContent'
import { MyRequestsContent } from '../pages/MyRequestsPage'
import {
  mockRequestCircles,
  mockSendersByCircle,
  mockRequestValidationConfig,
} from './requestCreationMockData'
import { PreviewAuthProvider } from './PreviewAuthProvider'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import {
  MemoryRouter,
  Routes,
  Route,
} from 'react-router'

import { AppLayout } from '../components/layout/AppLayout'
import { DashboardContent } from '../pages/DashboardPage'
import { mockDashboardResponse } from './dashboardMockData'

import '../index.css'

if (import.meta.env.DEV) {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <PreviewAuthProvider>
      <MemoryRouter initialEntries={['/dashboard']}>
        <Routes>
          <Route element={<AppLayout />}>
            <Route
              path="/requests/:requestId"
              element={<RequestDetailsPreview />}
            />
            <Route
              path="/dashboard"
              element={
                <DashboardContent
                  state={{
                    status: 'success',
                    data: mockDashboardResponse,
                  }}
                  refresh={() => {}}
                  creationOptions={{
                    circles: mockRequestCircles,
                    sendersByCircle: mockSendersByCircle,
                    config: mockRequestValidationConfig,
                  }}
                />
              }
            />
                      <Route
              path="/requests"
              element={
                <MyRequestsContent
                  state={{
                    status: 'success',
                    data: mockDashboardResponse,
                  }}
                  refresh={() => {}}
                  creationOptions={{
                    circles: mockRequestCircles,
                    sendersByCircle: mockSendersByCircle,
                    config: mockRequestValidationConfig,
                  }}
                />
              }
            />
          </Route>
        </Routes>
      </MemoryRouter>
    </PreviewAuthProvider>
    </StrictMode>,
  )
}
