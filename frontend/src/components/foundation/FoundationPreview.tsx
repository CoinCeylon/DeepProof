import { useRef, useState } from 'react'

import {
  MemoryRouter,
  useLocation,
  useNavigate,
} from 'react-router'

import { AppHeader } from '../layout/AppHeader'
import { AppFooter } from '../layout/AppFooter'
import {
  DashboardBackgroundWaves,
} from '../layout/DashboardBackgroundWaves'

import { ROUTES } from '../../routes/paths'
import { FoundationPanel } from './FoundationPanel'
import { VerificationRules } from './VerificationRules'

import '../../index.css'
import '../../styles/layout.css'
import '../../styles/dashboard.css'

function FoundationPreviewContent() {
  const { pathname } = useLocation()
  const navigate = useNavigate()

  const [navigationOpen, setNavigationOpen] =
    useState(false)

  const menuToggleRef =
    useRef<HTMLButtonElement>(null)

  const isCircle =
    pathname === ROUTES.CIRCLE ||
    pathname.startsWith(`${ROUTES.CIRCLE}/`)

  const isRules =
    pathname === ROUTES.CIRCLE_RULES

  function closeNavigation() {
    setNavigationOpen(false)
  }

  function openRules() {
    navigate(ROUTES.CIRCLE_RULES)
    window.scrollTo(0, 0)
  }

  function backToCircle() {
    navigate(ROUTES.CIRCLE_MEMBERS)
    window.scrollTo(0, 0)
  }

  return (
    <div className="app-shell dp-dashboard-theme">
      <DashboardBackgroundWaves />

      <AppHeader
        navigationOpen={navigationOpen}
        onToggleNavigation={() =>
          setNavigationOpen(open => !open)
        }
        onNavigate={closeNavigation}
        onCloseNavigation={closeNavigation}
        menuToggleRef={menuToggleRef}
      />

      <main className="app-main">
        {isCircle ? (
          <>
            <div hidden={isRules}>
              <FoundationPanel
                onOpenRules={openRules}
              />
            </div>

            {isRules && (
              <VerificationRules
                onBack={backToCircle}
              />
            )}
          </>
        ) : (
          <section className="dp-foundation">
            <div className="dp-card">
              <h1>Foundation preview</h1>

              <p>
                This section belongs to the shared
                application and is not connected
                in this independent preview.
              </p>

              <button
                type="button"
                className="dp-primary"
                onClick={backToCircle}
              >
                Back to Circle
              </button>
            </div>
          </section>
        )}
      </main>

      <AppFooter />
    </div>
  )
}

export function FoundationPreview() {
  return (
    <MemoryRouter
      initialEntries={[ROUTES.CIRCLE_MEMBERS]}
    >
      <FoundationPreviewContent />
    </MemoryRouter>
  )
}
