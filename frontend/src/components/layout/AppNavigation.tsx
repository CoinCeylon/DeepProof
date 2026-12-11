import { Link, useLocation } from 'react-router'

import {
  PRIMARY_NAVIGATION,
  getNavigationSection,
} from './navigation'

import { ROUTES } from '../../routes/paths'

interface AppNavigationProps {
  readonly navigationOpen: boolean
  readonly onNavigate: () => void
}

export function AppNavigation({
  navigationOpen,
  onNavigate,
}: AppNavigationProps) {
  const { pathname } = useLocation()

  const activeSection = getNavigationSection(pathname)

  const navigationItems = PRIMARY_NAVIGATION.filter(
    (item) => item.path !== ROUTES.PROFILE,
  )

  return (
    <nav
      id="app-navigation-container"
      aria-label="Primary navigation"
      className={
        navigationOpen
          ? 'app-primary-nav app-navigation-open'
          : 'app-primary-nav'
      }
    >
      <ul className="app-navigation">
        {navigationItems.map((item) => {
          const isActive =
            activeSection?.path === item.path

          return (
            <li key={item.path}>
              <Link
                to={item.path}
                aria-current={
                  isActive ? 'page' : undefined
                }
                className={
                  isActive
                    ? 'app-nav-link app-nav-link-active'
                    : 'app-nav-link'
                }
                onClick={(event) => {
                  if (
                    !event.defaultPrevented &&
                    event.button === 0 &&
                    !event.ctrlKey &&
                    !event.metaKey &&
                    !event.shiftKey &&
                    !event.altKey
                  ) {
                    onNavigate()
                  }
                }}
              >
                {item.label}
              </Link>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
