import { Users, UserPlus } from 'lucide-react'

import {
  BrandLogo,
} from '../components/common/BrandLogo'

import {
  DashboardBackgroundWaves,
} from '../components/layout/DashboardBackgroundWaves'

import { Button } from '../components/ui/Button'

import '../styles/dashboard.css'
import './accountOnboarding.css'

export interface AccountCircleChoicePageProps {
  canCreateCircle: boolean
  canJoinCircle: boolean
  onCreateCircle: () => void
  onJoinCircle: () => void
  onCheckStatus: () => void
}

export function AccountCircleChoicePage({
  canCreateCircle,
  canJoinCircle,
  onCreateCircle,
  onJoinCircle,
  onCheckStatus,
}: AccountCircleChoicePageProps) {
  return (
    <main className="dp-dashboard-theme account-onboarding-page">
      <DashboardBackgroundWaves />

      <section
        className="account-onboarding-card account-circle-choice"
        aria-labelledby="circle-choice-heading"
      >
        <div className="account-onboarding-brand">
          <BrandLogo
            variant="horizontal"
            theme="dark"
          />

          <p className="account-onboarding-tagline">
            Trust beyond appearances.
          </p>
        </div>

        <p className="account-onboarding-step">Step 2 of 3 - Registered device required</p>
        <h1 id="circle-choice-heading">
          Set up your trusted circle
        </h1>

        <p>
          Create a new circle or join an existing one. Each account can belong to one active trusted circle.
        </p>

        <div className="account-circle-options">
          <article className="account-circle-option">
            <div className="account-circle-option-icon">
              <Users
                size={28}
                aria-hidden="true"
              />
            </div>

            <h2>Create a Trusted Circle</h2>

            <p>
              Set up your own circle and
              invite people you trust.
            </p>

            <Button
              variant="primary"
              disabled={!canCreateCircle}
              onClick={onCreateCircle}
            >
              Create Circle
            </Button>

            {!canCreateCircle && (
              <small>
                Circle creation is not
                currently available.
              </small>
            )}
          </article>

          <article className="account-circle-option">
            <div className="account-circle-option-icon">
              <UserPlus
                size={28}
                aria-hidden="true"
              />
            </div>

            <h2>Join an Existing Circle</h2>

            <p>
              Use an invitation code from
              a circle administrator.
            </p>

            <Button
              variant="secondary"
              disabled={!canJoinCircle}
              onClick={onJoinCircle}
            >
              Join Circle
            </Button>

            {!canJoinCircle && (
              <small>
                Joining a circle is not
                currently available.
              </small>
            )}
          </article>
        </div>

        <Button
          variant="ghost"
          onClick={onCheckStatus}
        >
          Check onboarding status
        </Button>
      </section>
    </main>
  )
}
