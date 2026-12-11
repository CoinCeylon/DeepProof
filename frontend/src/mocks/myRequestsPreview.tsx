import { PreviewAuthProvider } from './PreviewAuthProvider'
import {
  mockRequestCircles,
  mockSendersByCircle,
  mockRequestValidationConfig,
} from './requestCreationMockData'

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import {
  MemoryRouter,
  Routes,
  Route,
} from 'react-router'

import { AppLayout } from '../components/layout/AppLayout'
import { MyRequestsContent } from '../pages/MyRequestsPage'
import { mockDashboardResponse } from './dashboardMockData'

import '../index.css'
import '../styles/dashboard.css'

if (import.meta.env.DEV) {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <PreviewAuthProvider>
      <MemoryRouter initialEntries={['/requests']}>
        <Routes>
          <Route element={<AppLayout />}>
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
