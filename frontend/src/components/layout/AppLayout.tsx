import { useRef, useState } from 'react'

import { Outlet, useLocation } from 'react-router'

import { AppHeader } from './AppHeader'
import { AppFooter } from './AppFooter'
import { DashboardBackgroundWaves } from './DashboardBackgroundWaves'

import '../../styles/layout.css'
import '../../styles/dashboard.css'

export function AppLayout() {
  const location = useLocation()

  const pathname = location.pathname.replace(/\/+$/, '')

  const useDarkTheme =
    pathname === '/dashboard' ||
    pathname === '/inbox' ||
    pathname.startsWith('/inbox/corroboration/') ||
    pathname === '/requests' ||
    /^\/requests\/[^/]+$/.test(pathname)

  const [previousLocationKey, setPreviousLocationKey] =
    useState(location.key)

  const [navigationOpen, setNavigationOpen] =
    useState(false)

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

      <main
        id="app-main-content"
        className="app-main"
        tabIndex={-1}
        ref={mainContentRef}
      >
        <Outlet />
      </main>

      <AppFooter />
    </div>
  )
}
