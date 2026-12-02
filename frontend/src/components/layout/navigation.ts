import {
  LayoutDashboard,
  FileText,
  Inbox,
  Users,
  Receipt,
  UserRound,
} from 'lucide-react'

import type { LucideIcon } from 'lucide-react'

import { ROUTES } from '../../routes/paths'

export interface NavigationItem {
  readonly label: string
  readonly path: string
  readonly icon: LucideIcon
  readonly end: boolean
}

export const PRIMARY_NAVIGATION = [
  {
    label: 'Dashboard',
    path: ROUTES.DASHBOARD,
    icon: LayoutDashboard,
    end: true,
  },
  {
    label: 'My Requests',
    path: ROUTES.REQUESTS,
    icon: FileText,
    end: false,
  },
  {
    label: 'Inbox',
    path: ROUTES.INBOX,
    icon: Inbox,
    end: false,
  },
  {
    label: 'Circle',
    path: ROUTES.CIRCLE,
    icon: Users,
    end: false,
  },
  {
    label: 'Receipts',
    path: ROUTES.RECEIPTS,
    icon: Receipt,
    end: false,
  },
  {
    label: 'Profile',
    path: ROUTES.PROFILE,
    icon: UserRound,
    end: true,
  },
] as const satisfies readonly NavigationItem[]

export function getNavigationSection(
  pathname: string,
): NavigationItem | undefined {
  const normalisedPath =
    pathname.toLowerCase().replace(/\/+$/, '') || '/'

  return PRIMARY_NAVIGATION.find((item) => {
    const itemPath = item.path.toLowerCase()

    return (
      normalisedPath === itemPath ||
      (
        !item.end &&
        normalisedPath.startsWith(`${itemPath}/`)
      )
    )
  })
}
