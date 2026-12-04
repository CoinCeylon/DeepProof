
/**
 * DeepProof - Application Routing
 *
 * Defines the shared frontend routing hierarchy.
 *
 * Public and protected routes are separated using
 * the existing authentication route guards.
 *
 * Implemented feature pages replace placeholders
 * as their respective features are integrated.
 */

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

import {
  FoundationLoginPage,
  FoundationMembersPage,
  FoundationDevicesPage,
  FoundationRulesPage,
} from '../pages/FoundationPages'

import { ROUTES } from './paths'

import { AppLayout } from '../components/layout/AppLayout'

import {
  DashboardPage,
} from '../pages/DashboardPage'

import {
  MyRequestsPage,
} from '../pages/MyRequestsPage'

import {
  RequestDetailsPage,
  InboxPage,
  DirectReviewPage,
  CorroborationReviewPage,
  MyReceiptsPage,
  VerifyReceiptPage,
  ProfilePage,
  NotFoundPage,
} from '../pages/PlaceholderPages'

// 1. Application routing hierarchy

export function AppRouter() {
  return (
    <Routes>

      {/* 2. Initial application entry */}

      <Route
        path={ROUTES.ROOT}
        element={<RootRedirect />}
      />

      {/* 3. Public-only authentication routes */}

      <Route element={<PublicOnlyRoute />}>
        <Route
          path={ROUTES.LOGIN}
          element={<FoundationLoginPage />}
        />
      </Route>

      {/* 4. Protected application routes */}

      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>

          {/* 4.1 Dashboard */}

          <Route
            path={ROUTES.DASHBOARD}
            element={<DashboardPage />}
          />

          {/* 4.2 Request management */}

          <Route
            path={ROUTES.REQUESTS}
            element={<MyRequestsPage />}
          />

          <Route
            path={ROUTES.REQUEST_DETAILS}
            element={<RequestDetailsPage />}
          />

          {/* 4.3 Inbox and responses */}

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

          {/* 4.4 Trusted circle management */}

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
            element={<FoundationMembersPage />}
          />

          <Route
            path={ROUTES.CIRCLE_DEVICES}
            element={<FoundationDevicesPage />}
          />

          <Route
            path={ROUTES.CIRCLE_RULES}
            element={<FoundationRulesPage />}
          />

          {/* 4.5 Verification receipts */}

          <Route
            path={ROUTES.RECEIPTS}
            element={<MyReceiptsPage />}
          />

          <Route
            path={ROUTES.VERIFY_RECEIPT}
            element={<VerifyReceiptPage />}
          />

          {/* 4.6 Profile and settings */}

          <Route
            path={ROUTES.PROFILE}
            element={<ProfilePage />}
          />

        </Route>
      </Route>

      {/* 5. Unknown route fallback */}

      <Route
        path={ROUTES.NOT_FOUND}
        element={<NotFoundPage />}
      />

    </Routes>
  )
}
