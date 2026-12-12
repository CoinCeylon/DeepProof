/**
 * DeepProof - Circle Verification Rules
 *
 * Frame 16C
 *
 * Read-only verification policy presentation.
 * Current policy is retrieved through the authenticated API.
 * General guidance is not a substitute for current policy.
 */

import { useCallback } from 'react'
import { Button } from '../components/ui/Button'
import { RefreshCw } from 'lucide-react'
import type { ReactNode } from 'react'

import { useAuth } from '../hooks/useAuth'
import { useAccountOnboarding } from '../hooks/useAccountOnboarding'
import { useAuthenticatedQuery } from '../hooks/useAuthenticatedQuery'
import { getCurrentCirclePolicy } from '../services/circlePolicyApi'

import { NavLink } from 'react-router'

import {
  Info,
  ShieldCheck,
  LockKeyhole,
} from 'lucide-react'



import { ROUTES } from '../routes/paths'

import './circle-rules.css'

// 1. Read-only policy field

interface PolicyFieldProps {
  readonly label: string
  readonly value: ReactNode
  readonly description?: string
}

function PolicyField({
  label,
  value,
  description,
}: PolicyFieldProps) {
  return (
    <div className="circle-rule-field">
      <dt>{label}</dt>

      <dd className="circle-rule-value">
        {value}
      </dd>

      {description && (
        <dd className="circle-rule-helper">
          {description}
        </dd>
      )}
    </div>
  )
}

// 2. Verification Rules page

function formatPolicyValue(value: string): string {
  return value
    .toLowerCase()
    .split('_')
    .map(word => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ')
}

function formatMinutes(value: number): string {
  return `${value} ${value === 1 ? 'minute' : 'minutes'}`
}

function yesNo(value: boolean): string {
  return value ? 'Yes' : 'No'
}

export function CircleRulesPage() {
  const {
    identity,
    apiClient,
    isAuthenticated,
    sessionSignal,
  } = useAuth()

  const onboarding = useAccountOnboarding()

  const circleId =
    onboarding.phase === 'ready' &&
    onboarding.verificationReady &&
    onboarding.data !== null &&
    onboarding.data.circle !== null &&
    onboarding.data.membership !== null &&
    onboarding.data.identity.userId === identity?.userId &&
    onboarding.data.identity.deviceId === identity?.deviceId &&
    onboarding.data.identity.circleId === onboarding.data.circle.circleId &&
    onboarding.data.membership.circleId === onboarding.data.circle.circleId &&
    onboarding.data.membership.memberId === onboarding.data.identity.memberId &&
    onboarding.data.membership.status === 'ACTIVE'
      ? onboarding.data.circle.circleId
      : null

  const enabled =
    isAuthenticated &&
    identity !== null &&
    identity.simulated !== true &&
    !sessionSignal.aborted &&
    circleId !== null

  const query = useCallback(
    (signal: AbortSignal) => {
      if (circleId === null) {
        throw new Error('Current circle is unavailable.')
      }

      return getCurrentCirclePolicy(
        apiClient,
        circleId,
        signal,
      )
    },
    [apiClient, circleId],
  )

  const { state, refresh } =
    useAuthenticatedQuery(query, enabled)

  const policy =
    enabled && state.status === 'success'
      ? state.data
      : null

  const loading =
    isAuthenticated &&
    identity?.simulated !== true &&
    !sessionSignal.aborted &&
    (
      onboarding.phase === 'loading' ||
      state.status === 'loading'
    )

  const failed =
    onboarding.phase === 'error' ||
    state.status === 'error'

  function refreshPolicy() {
    if (loading || sessionSignal.aborted || !isAuthenticated) {
      return
    }

    if (onboarding.phase === 'error' || circleId === null) {
      onboarding.refresh()
      return
    }

    refresh()
  }
  return (
    <section
      className="circle-rules-page"
      aria-labelledby="circle-management-title"
    >


      {/* 3. Circle management heading */}

      <div className="circle-rules-heading">
        <h1 id="circle-management-title">
          Circle Management
        </h1>

        <p>
          Manage your trusted circle, registered
          devices and verification rules.
        </p>
      </div>

      {/* 4. Circle management navigation */}

      <nav
        className="circle-rules-navigation"
        aria-label="Circle management"
      >
        <NavLink to={ROUTES.CIRCLE_MEMBERS}>
          Members
        </NavLink>

        <NavLink to={ROUTES.CIRCLE_DEVICES}>
          Devices
        </NavLink>

        <NavLink to={ROUTES.CIRCLE_RULES}>
          Verification Rules
        </NavLink>
      </nav>

      <div className="circle-rules-content">

        {/* 5. Verification Rules heading */}

        <div className="circle-rules-heading">
          <h2>Verification Rules</h2>

          <p>
            Understand how requests are verified
            within your trusted circle.
          </p>
        </div>

        {/* 6. Reference policy information */}

        <div
          className="circle-rules-notice"
          role="status"
        >
          <Info aria-hidden="true" />

          <div className="circle-rules-notice-content">
            <strong>
              {policy !== null
                ? 'Current circle policy'
                : loading
                  ? 'Loading current circle policy'
                  : 'About these verification rules'}
            </strong>

            <p>
              {policy !== null
                ? 'These settings were retrieved from the authenticated backend. This page is read-only.'
                : loading
                  ? 'Retrieving authoritative verification settings...'
                  : 'Current circle policy settings are unavailable. General verification guidance is not a substitute for confirmed settings.'}
            </p>
          </div>
        </div>

        {failed && !loading && (
          <p role="alert">
            Unable to retrieve the current circle policy.
          </p>
        )}

        {isAuthenticated &&
          identity?.simulated !== true &&
          !sessionSignal.aborted && (
            <Button
              type="button"
              variant="secondary"
              leadingIcon={<RefreshCw size={16} aria-hidden="true" />}
              loading={loading}
              loadingText="Refreshing policy..."
              onClick={refreshPolicy}
            >
              {failed ? 'Try again' : 'Refresh policy'}
            </Button>
          )}

        {/* 7. Circle policy settings */}

        <dl className="circle-rules-grid">
          <PolicyField
            label="Trusted circle"
            value={policy?.circleName ?? 'Unavailable'}
          />

          <PolicyField
            label="Required corroborators"
            value={policy?.corroboration.requiredCount ?? 'Unavailable'}
          />

          <PolicyField
            label="Current policy version"
            value={policy?.policyVersion ?? 'Unavailable'}
          />

          <PolicyField
            label="Membership requirement"
            value={policy
              ? formatPolicyValue(policy.membership.eligibleStatus)
              : 'Unavailable'}
          />
        </dl>

        <p className="circle-rule-helper">
          Supporting responses are evaluated against
          the applicable membership, device trust,
          credential and eligibility requirements.
          The current policy settings are shown below.
        </p>

        {/* 8. Direct authorisation rules */}

        <section className="circle-rules-card">
          <h3>Direct Authorisation Rules</h3>

          <dl className="circle-rules-grid">
            <PolicyField
              label="Required response"
              value="Valid sender confirmation"
            />

            <PolicyField
              label="Response source"
              value="Expected sender"
            />
          </dl>

          <p className="circle-rule-helper">
            The expected sender must respond using
            a trusted device. Their valid decision
            takes priority over supporting responses
            from other circle members.
          </p>
        </section>

        {/* 9. Corroboration rules */}

        <section className="circle-rules-section">
          <h3>Corroboration Rules</h3>

          <p>
            Other eligible circle members can provide
            supporting responses when direct sender
            confirmation has not been received.
            These responses are not the same as
            direct authorisation.
          </p>

          <dl className="circle-rules-grid">
            <PolicyField
              label="Corroboration delay"
              value={policy
                ? formatMinutes(policy.timing.corroborationUnlockMinutes)
                : 'Unavailable'}
            />

            <PolicyField
              label="Corroboration threshold"
              value={policy?.corroboration.requiredCount ?? 'Unavailable'}
            />

            <PolicyField
              label="Request expiry"
              value={policy
                ? formatMinutes(policy.timing.requestExpiryMinutes)
                : 'Unavailable'}
            />

            <PolicyField
              label="Credential requirement"
              value={policy
                ? policy.proof.midnightRequired
                  ? 'Valid Midnight credential required'
                  : 'Midnight proof not required by current policy'
                : 'Unavailable'}
            />

            <PolicyField
              label="Early corroboration allowed"
              value={policy
                ? yesNo(policy.timing.earlyCorroborationAllowed)
                : 'Unavailable'}
            />

            <PolicyField
              label="Distinct members required"
              value={policy
                ? yesNo(policy.corroboration.distinctMembersOnly)
                : 'Unavailable'}
            />

            <PolicyField
              label="Requester may corroborate"
              value={policy
                ? yesNo(policy.corroboration.requesterAllowed)
                : 'Unavailable'}
            />

            <PolicyField
              label="Expected sender may corroborate"
              value={policy
                ? yesNo(policy.corroboration.expectedSenderAllowed)
                : 'Unavailable'}
            />

            <PolicyField
              label="Required role"
              value={policy
                ? formatPolicyValue(policy.corroboration.requiredRole)
                : 'Unavailable'}
            />

            <PolicyField
              label="Required permission"
              value={policy
                ? formatPolicyValue(policy.corroboration.requiredPermission)
                : 'Unavailable'}
            />

            <PolicyField
              label="Conflict rule"
              value={policy
                ? formatPolicyValue(policy.corroboration.conflictRule)
                : 'Unavailable'}
            />

            <PolicyField
              label="Proof verification mode"
              value={policy
                ? formatPolicyValue(policy.proof.verificationMode)
                : 'Unavailable'}
            />

            <PolicyField
              label="Fail-closed proof verification"
              value={policy
                ? yesNo(policy.proof.failClosed)
                : 'Unavailable'}
            />

            <PolicyField
              label="Shared clock required"
              value={policy
                ? yesNo(policy.timing.sharedClockRequired)
                : 'Unavailable'}
            />
          </dl>
        </section>

        {/* 10. Verification safeguards */}

        <section className="circle-rules-information">
          <ShieldCheck aria-hidden="true" />

          <div className="circle-rules-information-content">
            <h3>Verification Safeguards</h3>

            <p>
              If an eligible circle member raises
              a concern that DeepProof accepts,
              supporting responses alone cannot
              establish successful verification.
              Responses must also meet membership,
              device trust and time requirements.
            </p>
          </div>
        </section>

        {/* 11. Privacy during verification */}

        <section className="circle-rules-information">
          <LockKeyhole aria-hidden="true" />

          <div className="circle-rules-information-content">
            <h3>Privacy During Verification</h3>

            <p>
              Midnight helps DeepProof verify supporting
              responses without revealing private
              credential information. These checks support
              verification but do not replace approval
              from the expected sender.
            </p>
          </div>
        </section>

      </div>
    </section>
  )
}
