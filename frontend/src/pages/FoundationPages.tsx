import { useNavigate, useOutletContext } from 'react-router'

import type {
  FoundationOutletContext,
} from '../components/layout/AppLayout'

import { FoundationPanel } from '../components/foundation/FoundationPanel'

import {
  DemoIdentitySwitcher,
} from '../components/foundation/DemoIdentitySwitcher'

import {
  VerificationRules,
} from '../components/foundation/VerificationRules'

import {
  BrandLogo,
} from '../components/common/BrandLogo'

import {
  DashboardBackgroundWaves,
} from '../components/layout/DashboardBackgroundWaves'

import { ROUTES } from '../routes/paths'

import '../styles/layout.css'
import '../styles/dashboard.css'

type FoundationTab =
  'members' | 'devices' | 'rules'

export function FoundationLoginPage() {
  return (
    <div data-layout="public" className="app-shell dp-dashboard-theme">
      <DashboardBackgroundWaves />

      <main className="app-main">
        <section
          className="dp-foundation"
          aria-label="DeepProof demo login"
        >
          <div className="dp-card">
            <BrandLogo
              variant="horizontal"
              theme="dark"
            />

            <h1>Welcome to DeepProof</h1>

            <p>Trust beyond appearances.</p>

            <p>
              Select a registered demonstration
              identity to continue.
            </p>
          </div>
        </section>

        <DemoIdentitySwitcher />
      </main>
    </div>
  )
}

function CirclePage({
  tab,
}: {
  readonly tab: 'members' | 'devices'
}) {
  const navigate = useNavigate()

  const {
    clockRevision,
    notifyIdentitiesChanged,
  } = useOutletContext<FoundationOutletContext>()

  function changeTab(next: FoundationTab) {
    switch (next) {
      case 'members':
        navigate(ROUTES.CIRCLE_MEMBERS)
        break

      case 'devices':
        navigate(ROUTES.CIRCLE_DEVICES)
        break

      case 'rules':
        navigate(ROUTES.CIRCLE_RULES)
        break
    }
  }

  return (
    <FoundationPanel
      showSessionControls={false}
      allowClockAdvance={false}
      clockRevision={clockRevision}
      onIdentitiesChanged={notifyIdentitiesChanged}
      routeTab={tab}
      onRouteTabChange={changeTab}
      onOpenRules={() =>
        navigate(ROUTES.CIRCLE_RULES)
      }
    />
  )
}

export function FoundationMembersPage() {
  return <CirclePage tab="members" />
}

export function FoundationDevicesPage() {
  return <CirclePage tab="devices" />
}

export function FoundationRulesPage() {
  const navigate = useNavigate()

  return (
    <VerificationRules
      onBack={() =>
        navigate(ROUTES.CIRCLE_MEMBERS)
      }
    />
  )
}
