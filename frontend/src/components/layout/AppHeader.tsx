import type { RefObject } from 'react'

import { Link, useLocation } from 'react-router'

import {
  Menu,
  X,
  CircleUserRound,
} from 'lucide-react'

import { ROUTES } from '../../routes/paths'

import { BrandLogo } from '../common/BrandLogo'

import { AppNavigation } from './AppNavigation'

import { getNavigationSection } from './navigation'

interface AppHeaderProps {
  readonly navigationOpen: boolean
  readonly onToggleNavigation: () => void
  readonly onNavigate: () => void
  readonly onCloseNavigation: () => void
  readonly menuToggleRef:
    RefObject<HTMLButtonElement | null>
}

export function AppHeader({
  navigationOpen,
  onToggleNavigation,
  onNavigate,
  onCloseNavigation,
  menuToggleRef,
}: AppHeaderProps) {
  const { pathname } = useLocation()

  const profileActive =
    getNavigationSection(pathname)?.path ===
    ROUTES.PROFILE

  return (
    <header
      className="app-header"
      onKeyDown={(event) => {
        if (
          !event.defaultPrevented &&
          event.key === 'Escape' &&
          navigationOpen
        ) {
          event.preventDefault()
          onCloseNavigation()
          menuToggleRef.current?.focus()
        }
      }}
    >
      <div className="app-header-inner">
        <Link
          to={ROUTES.DASHBOARD}
          className="app-brand"
          aria-label="DeepProof"
          onClick={onCloseNavigation}
        >
          <BrandLogo
            variant="horizontal"
            theme="dark"
            decorative
          />
        </Link>

        <button
          ref={menuToggleRef}
          type="button"
          className="app-menu-toggle"
          aria-label={
            navigationOpen
              ? 'Close navigation'
              : 'Open navigation'
          }
          aria-expanded={navigationOpen}
          aria-controls="app-navigation-container"
          onClick={onToggleNavigation}
        >
          {navigationOpen ? (
            <X size={24} aria-hidden="true" />
          ) : (
            <Menu size={24} aria-hidden="true" />
          )}
        </button>

        <AppNavigation
          navigationOpen={navigationOpen}
          onNavigate={onNavigate}
        />

        <Link
          to={ROUTES.PROFILE}
          className={
            profileActive
              ? 'app-profile-link app-profile-active'
              : 'app-profile-link'
          }
          aria-label="Open profile and settings"
          aria-current={
            profileActive ? 'page' : undefined
          }
          onClick={onCloseNavigation}
        >
          <CircleUserRound
            size={24}
            aria-hidden="true"
          />
        </Link>
      </div>
    </header>
  )
}
