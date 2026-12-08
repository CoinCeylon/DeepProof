import { useNavigate } from 'react-router'
import { AccountCirclePreview } from './components/foundation/AccountCirclePreview'
import { ReceiptPreview } from './mocks/consolidatedReceiptPreview'
import { ProfilePage } from './pages/ProfilePage'
import { CorroborationPreview } from './mocks/consolidatedCorroborationPreview'
import { ReviewPreview } from './mocks/SenderReviewPreviewContent'
import { TechnicalOverviewPage } from './pages/TechnicalOverviewPage'
import { HomePage } from './pages/HomePage'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Routes, Route } from 'react-router'

import { AccountPreview } from './components/foundation/AccountPreview'
import { PreviewAuthProvider } from './mocks/PreviewAuthProvider'
import { AppLayout } from './components/layout/AppLayout'
import { DashboardContent } from './pages/DashboardPage'
import { MyRequestsContent } from './pages/MyRequestsPage'
import { RequestDetailsPreview } from './mocks/RequestDetailsPreviewContent'
import { mockDashboardResponse } from './mocks/dashboardMockData'

import {
  mockRequestCircles,
  mockSendersByCircle,
  mockRequestValidationConfig,
} from './mocks/requestCreationMockData'

import './index.css'
import './styles/dashboard.css'

if (!import.meta.env.DEV) {
  throw new Error('Development preview only.')
}

const root = document.getElementById('root')

if (!root) {
  throw new Error('Account preview root missing.')
}

createRoot(root).render(
  <StrictMode>
    <PreviewAuthProvider>
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/how-it-works" element={<TechnicalOverviewPage />} />
          <Route path="/signup" element={<AccountPreview key="signup" />} />
          <Route path="/login" element={<AccountPreview key="login" initialFrame="login" />} />

          <Route element={<AppLayout />}>
            <Route
              path="/circle/*"
              element={<AccountCirclePreview />}
            />

            <Route
              path="/receipts/*"
              element={<ReceiptPreview />}
            />

            <Route
              path="/profile"
              element={
                <UnifiedProfilePreview />
              }
            />
            <Route
              path="/inbox/*"
              element={<CorroborationPreview unified />}
            />

            <Route
              path="/inbox/direct/:challengeId"
              element={<ReviewPreview />}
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

            <Route
              path="/requests/:requestId"
              element={<RequestDetailsPreview />}
            />
          </Route>
        </Routes>
      </MemoryRouter>
    </PreviewAuthProvider>
  </StrictMode>,
)
function UnifiedProfilePreview() {
  const navigate = useNavigate()

  return (
    <ProfilePage
      preview
      onPreviewLogout={() => navigate('/login', { replace: true })}
      presentation={{
        fullName: 'Preview User',
        email: 'preview@example.com',
        credentialStatus: 'READY',
        canEditProfile: true,
        canChangePassword: true,
      }}
    />
  )
}
