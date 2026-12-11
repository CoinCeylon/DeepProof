import { useRef, useState } from 'react'

import { Outlet, useLocation } from 'react-router'

import { AppHeader } from './AppHeader'
import { AppFooter } from './AppFooter'

import { GlobalDemoControls } from '../foundation/GlobalDemoControls'
import { DashboardBackgroundWaves } from './DashboardBackgroundWaves'

import '../../styles/layout.css'
import '../../styles/dashboard.css'

export interface FoundationOutletContext {
  clockRevision: number
  notifyIdentitiesChanged: () => void
}

export function AppLayout() {
  const location = useLocation()

  const pathname =
    location.pathname.replace(/\/+$/, '')

  const useDarkTheme =
    pathname === '/dashboard' ||
    pathname === '/profile' ||
    /^\/inbox\/corroboration\/[^/]+$/.test(pathname) ||
    pathname === '/inbox' ||
    pathname === '/receipts' ||
    pathname === '/receipts/verify' ||
    pathname === '/requests' ||
    /^\/requests\/[^/]+$/.test(pathname) ||
    pathname === '/circle' ||
    pathname.startsWith('/circle/') ||
    /^\/inbox\/direct\/[^/]+$/.test(pathname)

  const [previousLocationKey, setPreviousLocationKey] =
    useState(location.key)

  const [navigationOpen, setNavigationOpen] =
    useState(false)

  const [identityRevision, setIdentityRevision] =
    useState(0)

  const [clockRevision, setClockRevision] =
    useState(0)

  function notifyIdentitiesChanged() {
    setIdentityRevision(previous => previous + 1)
  }

  function notifyClockChanged() {
    setClockRevision(previous => previous + 1)
  }

  const menuToggleRef =
    useRef<HTMLButtonElement>(null)

  const mainContentRef =
    useRef<HTMLElement>(null)

  if (previousLocationKey !== location.key) {
    setPreviousLocationKey(location.key)
    setNavigationOpen(false)
  }

  function closeNavigation() {
    setNavigationOpen(false)
  }

  function toggleNavigation() {
    setNavigationOpen((open) => !open)
  }

  function navigateFromMenu() {
    if (
      navigationOpen &&
      menuToggleRef.current?.getClientRects().length
    ) {
      mainContentRef.current?.focus()
    }

    closeNavigation()
  }

  return (
    <div
      data-layout="protected"
      className={
        useDarkTheme
          ? 'app-shell dp-dashboard-theme'
          : 'app-shell'
      }
    >
      {useDarkTheme && <DashboardBackgroundWaves />}

      <a
        href="#app-main-content"
        className="app-skip-link"
        onClick={(event) => {
          event.preventDefault()
          closeNavigation()
          mainContentRef.current?.focus()
        }}
      >
        Skip to main content
      </a>

      <AppHeader
        navigationOpen={navigationOpen}
        onToggleNavigation={toggleNavigation}
        onNavigate={navigateFromMenu}
        onCloseNavigation={closeNavigation}
        menuToggleRef={menuToggleRef}
      />

      <GlobalDemoControls
        identityRevision={identityRevision}
        onClockChanged={notifyClockChanged}
        onClockUncertain={notifyClockChanged}
      />

      <main
        id="app-main-content"
        className="app-main"
        tabIndex={-1}
        ref={mainContentRef}
      >
        <Outlet
          context={{
            clockRevision,
            notifyIdentitiesChanged,
          }}
        />
      </main>

      <AppFooter />
    </div>
  )
}
