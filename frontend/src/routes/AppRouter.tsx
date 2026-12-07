/**
 * DeepProof - Application Routing
 *
 * Preserves shared authentication guards and
 * central route conventions.
 *
 * Public pages do not use the protected
 * application shell.
 */

import type { ReactNode } from 'react'

import {
  Navigate,
  Route,
  Routes,
} from 'react-router'

import {
  ProtectedRoute,
  PublicOnlyRoute,
  RootRedirect,
} from './AuthGuards'

import { ROUTES } from './paths'

import { AppLayout } from '../components/layout/AppLayout'
import { AppFooter } from '../components/layout/AppFooter'
import { TechnicalOverviewPage } from '../pages/TechnicalOverviewPage'

import { DashboardPage } from '../pages/DashboardPage'
import { MyRequestsPage } from '../pages/MyRequestsPage'
import { CircleRulesPage } from '../pages/CircleRulesPage'
import { OnboardingStatusPage } from '../pages/OnboardingStatusPage'
import { InboxPage } from '../pages/InboxPage'

import {
  LoginPage,
  RequestDetailsPage,
  DirectReviewPage,
  CorroborationReviewPage,
  CircleMembersPage,
  CircleDevicesPage,
  MyReceiptsPage,
  VerifyReceiptPage,
  ProfilePage,
  NotFoundPage,
} from '../pages/PlaceholderPages'

// 1. Public page layout

interface PublicPageLayoutProps {
  readonly children: ReactNode
}

function PublicPageLayout({
  children,
}: PublicPageLayoutProps) {
  return (
    <div className="dp-public-shell">
      <main className="dp-public-main">
        {children}
      </main>

      <AppFooter />
    </div>
  )
}

// 2. Application routing hierarchy

export function AppRouter() {
  return (
    <Routes>

      {/* 3. Initial application entry */}

      <Route
        path={ROUTES.ROOT}
        element={<RootRedirect />}
      />

      {/* Public technical explanation */}

      <Route
        path={ROUTES.HOW_IT_WORKS}
        element={<TechnicalOverviewPage />}
      />

      {/* 4. Public-only authentication routes */}

      <Route element={<PublicOnlyRoute />}>
        <Route
          path={ROUTES.LOGIN}
          element={
            <PublicPageLayout>
              <LoginPage />
            </PublicPageLayout>
          }
        />
      </Route>

      {/* 5. Authenticated application routes */}

      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>

          {/* 5.1 Onboarding */}

          <Route
            path={ROUTES.ONBOARDING_STATUS}
            element={<OnboardingStatusPage />}
          />

          {/* 5.2 Dashboard */}

          <Route
            path={ROUTES.DASHBOARD}
            element={<DashboardPage />}
          />

          {/* 5.3 Request management */}

          <Route
            path={ROUTES.REQUESTS}
            element={<MyRequestsPage />}
          />

          <Route
            path={ROUTES.REQUEST_DETAILS}
            element={<RequestDetailsPage />}
          />

          {/* 5.4 Inbox and responses */}

          <Route
            path={ROUTES.INBOX}
            element={<InboxPage />}
          />

          <Route
            path={ROUTES.DIRECT_REVIEW}
            element={<DirectReviewPage />}
          />

          <Route
            path={ROUTES.CORROBORATION_REVIEW}
            element={<CorroborationReviewPage />}
          />

          {/* 5.5 Trusted circle management */}

          <Route
            path={ROUTES.CIRCLE}
            element={
              <Navigate
                to={ROUTES.CIRCLE_MEMBERS}
                replace
              />
            }
          />

          <Route
            path={ROUTES.CIRCLE_MEMBERS}
            element={<CircleMembersPage />}
          />

          <Route
            path={ROUTES.CIRCLE_DEVICES}
            element={<CircleDevicesPage />}
          />

          <Route
            path={ROUTES.CIRCLE_RULES}
            element={<CircleRulesPage />}
          />

          {/* 5.6 Verification receipts */}

          <Route
            path={ROUTES.RECEIPTS}
            element={<MyReceiptsPage />}
          />

          <Route
            path={ROUTES.VERIFY_RECEIPT}
            element={<VerifyReceiptPage />}
          />

          {/* 5.7 Profile and settings */}

          <Route
            path={ROUTES.PROFILE}
            element={<ProfilePage />}
          />

        </Route>
      </Route>

      {/* 6. Unknown route fallback */}

      <Route
        path={ROUTES.NOT_FOUND}
        element={
          <PublicPageLayout>
            <NotFoundPage />
          </PublicPageLayout>
        }
      />

    </Routes>
  )
}