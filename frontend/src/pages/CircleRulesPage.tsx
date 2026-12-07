/**
 * DeepProof - Circle Verification Rules
 *
 * Frame 16C
 *
 * Read-only verification policy presentation.
 * Reference rules are shown until the current
 * circle policy can be retrieved.
 */

import type { ReactNode } from 'react'

import { NavLink } from 'react-router'

import {
  Info,
  ShieldCheck,
  LockKeyhole,
} from 'lucide-react'

import { BackgroundWaves } from '../components/common/BackgroundWaves'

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

export function CircleRulesPage() {
  return (
    <section
      className="circle-rules-page"
      aria-labelledby="circle-management-title"
    >
      <BackgroundWaves />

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
              About these verification rules
            </strong>

            <p>
              Your circle's own settings are
              currently unavailable. The rules
              below show how verification normally
              works in DeepProof.
            </p>
          </div>
        </div>

        {/* 7. Circle policy settings */}

        <dl className="circle-rules-grid">
          <PolicyField
            label="Trusted circle"
            value="Not available"
          />

          <PolicyField
            label="Required corroborators"
            value="2 eligible members"
          />

          <PolicyField
            label="Current policy version"
            value="Not available"
          />

          <PolicyField
            label="Membership requirement"
            value="Active membership"
          />
        </dl>

        <p className="circle-rule-helper">
          Supporting responses must come from
          different active circle members using
          trusted devices and valid verification
          credentials. Neither the person making
          the request nor the expected sender can
          provide a supporting response.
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
              value="5 minutes"
              description="Supporting responses may be requested earlier when permitted."
            />

            <PolicyField
              label="Corroboration threshold"
              value="2 eligible corroborators"
              description="Responses must come from different eligible circle members."
            />

            <PolicyField
              label="Request expiry"
              value="10 minutes"
            />

            <PolicyField
              label="Credential requirement"
              value="Valid Midnight credential"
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