import { AccountCircleManagementRoute } from './AccountCircleManagementRoute'
import { FoundationLoginPage } from '../pages/FoundationPages'

import { AccountAuthGuard } from './AccountAuthGuard'
import { AccountOnboardingGuard } from './AccountOnboardingGuard'
import { AccountVerificationGuard } from './AccountVerificationGuard'

import {
  AccountLoginRoute,
  AccountSignUpRoute,
} from './AccountAuthRoutes'

import {
  AccountDeviceRegistrationRoute,
} from './AccountDeviceRegistrationRoute'

import {
  AccountCircleOnboardingRoute,
} from './AccountCircleOnboardingRoute'

import {
  AccountOnboardingStatusRoute,
} from './AccountOnboardingStatusRoute'

import { RequestDetailsPage } from '../pages/RequestDetailsPage'
import { DirectReviewPage } from '../pages/DirectReviewPage'
import { ConsolidatedReceiptsPage } from '../pages/ConsolidatedReceiptsPage'
import { ConsolidatedInboxPage } from '../pages/ConsolidatedInboxPage'
import { ConsolidatedProfilePage } from '../pages/ConsolidatedProfilePage'
import { TechnicalOverviewPage } from '../pages/TechnicalOverviewPage'
import { CircleRulesPage } from '../pages/CircleRulesPage'
import { ConsolidatedCorroborationReviewPage } from '../pages/ConsolidatedCorroborationReviewPage'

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

import { ROUTES } from './paths'

import { AppLayout } from '../components/layout/AppLayout'

import {
  DashboardPage,
} from '../pages/DashboardPage'

import {
  MyRequestsPage,
} from '../pages/MyRequestsPage'

import {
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

      <Route
        path={ROUTES.HOW_IT_WORKS}
        element={<TechnicalOverviewPage />}
      />

      {/* 3. Public-only authentication routes */}

      <Route element={<AccountAuthGuard />}>
        <Route
          path={ROUTES.LOGIN}
          element={<AccountLoginRoute />}
        />

        <Route
          path={ROUTES.SIGNUP}
          element={<AccountSignUpRoute />}
        />
      </Route>

      {import.meta.env.DEV && (
        <Route element={<PublicOnlyRoute />}>
          <Route
            path="/demo/login"
            element={<FoundationLoginPage />}
          />
        </Route>
      )}

      <Route element={<AccountOnboardingGuard />}>
        <Route
          path={ROUTES.ONBOARDING_REGISTER_DEVICE}
          element={<AccountDeviceRegistrationRoute />}
        />

        <Route
          path={ROUTES.ONBOARDING_CIRCLE}
          element={<AccountCircleOnboardingRoute />}
        />

        <Route
          path={ROUTES.ONBOARDING_STATUS}
          element={<AccountOnboardingStatusRoute />}
        />
      </Route>

      {/* 4. Protected application routes */}

      <Route element={<ProtectedRoute />}>
        <Route element={<AccountVerificationGuard />}>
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
            element={<ConsolidatedInboxPage />}
          />

          <Route
            path={ROUTES.DIRECT_REVIEW}
            element={<DirectReviewPage />}
          />

          <Route
            path={ROUTES.CORROBORATION_REVIEW}
            element={<ConsolidatedCorroborationReviewPage />}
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
            element={<AccountCircleManagementRoute tab="members" />}
          />

          <Route
            path={ROUTES.CIRCLE_DEVICES}
            element={<AccountCircleManagementRoute tab="devices" />}
          />

          <Route
            path={ROUTES.CIRCLE_RULES}
            element={<CircleRulesPage />}
          />

          {/* 4.5 Verification receipts */}

          <Route
            path={ROUTES.RECEIPTS}
            element={<ConsolidatedReceiptsPage />}
          />

          <Route
            path={ROUTES.VERIFY_RECEIPT}
            element={<ConsolidatedReceiptsPage />}
          />

          {/* 4.6 Profile and settings */}

          <Route
            path={ROUTES.PROFILE}
            element={<ConsolidatedProfilePage />}
          />

          </Route>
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
