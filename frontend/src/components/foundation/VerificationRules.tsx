import './foundationTheme.css'
import {
  ArrowLeft,
  ShieldCheck,
  ShieldAlert,
  Fingerprint,
  Users,
  Clock,
  LockKeyhole,
  FileCheck,
  CircleCheck,
  CircleX,
  CircleHelp,
  Info,
} from 'lucide-react';

import './foundation.css';
import './verificationRules.css';

export interface VerificationRulesProps {
  onBack?: () => void;
}

export function VerificationRules({
  onBack,
}: VerificationRulesProps) {
  return (
    <section
      className="dp-foundation dp-rules"
      aria-labelledby="dp-rules-title"
    >
      <header className="dp-heading">
        <div>
          <p className="dp-eyebrow">
            TRUST AND VERIFICATION
          </p>

          <h1 id="dp-rules-title">
            Verification Rules
          </h1>

          <p>
            Understand how DeepProof evaluates
            suspicious requests and supporting evidence.
          </p>
        </div>

        {onBack && (
          <button
            type="button"
            className="dp-secondary"
            onClick={onBack}
          >
            <ArrowLeft
              className="dp-inline-icon"
              aria-hidden="true"
            />
            Back to Circle
          </button>
        )}
      </header>

      <section className="dp-card dp-rules-intro">
        <h2>
          <ShieldCheck
            className="dp-inline-icon"
            aria-hidden="true"
          />
          What DeepProof verifies
        </h2>

        <p>
          DeepProof helps establish whether a specific
          request was authorised by its expected sender.
          It does not detect deepfakes or determine
          whether media was AI-generated.
        </p>
      </section>

      <section className="dp-card">
        <h2>Core verification checks</h2>

        <div className="dp-rules-grid">

          <article className="dp-rule-item">
            <Fingerprint aria-hidden="true" />

            <h3>Registered identity</h3>

            <p>
              Responses must originate from an eligible
              member and an appropriately registered
              device.
            </p>
          </article>

          <article className="dp-rule-item">
            <LockKeyhole aria-hidden="true" />

            <h3>Request integrity</h3>

            <p>
              The signed response must match the
              original request and its associated
              challenge.
            </p>
          </article>

          <article className="dp-rule-item">
            <ShieldCheck aria-hidden="true" />

            <h3>Digital signatures</h3>

            <p>
              Ed25519 signatures protect signed
              evidence against undetected changes.
            </p>
          </article>

          <article className="dp-rule-item">
            <Clock aria-hidden="true" />

            <h3>Response timing</h3>

            <p>
              Responses must satisfy the applicable
              challenge expiry and policy-controlled
              response window.
            </p>
          </article>

          <article className="dp-rule-item">
            <Users aria-hidden="true" />

            <h3>Trusted circle policy</h3>

            <p>
              Membership, permissions and applicable
              credential requirements determine
              whether a member is eligible.
            </p>
          </article>

          <article className="dp-rule-item">
            <ShieldAlert aria-hidden="true" />

            <h3>Replay protection</h3>

            <p>
              Only one final sender decision may be
              accepted for a challenge. Duplicate
              evidence must not be counted twice.
            </p>
          </article>

        </div>
      </section>

      <section className="dp-card">
        <h2>Possible verification outcomes</h2>

        <div className="dp-outcomes">

          <article className="dp-outcome dp-outcome-positive">
            <CircleCheck aria-hidden="true" />

            <div>
              <h3>Directly authorised</h3>
              <p>
                The expected sender has provided
                an accepted signed confirmation.
              </p>
            </div>
          </article>

          <article className="dp-outcome dp-outcome-negative">
            <CircleX aria-hidden="true" />

            <div>
              <h3>Rejected</h3>
              <p>
                The expected sender has provided
                an accepted signed rejection.
              </p>
            </div>
          </article>

          <article className="dp-outcome dp-outcome-caution">
            <Users aria-hidden="true" />

            <div>
              <h3>
                Corroborated without direct authorisation
              </h3>

              <p>
                Sufficient eligible corroborators have
                supported the request under the policy.
              </p>

              <strong>Not directly authorised.</strong>
            </div>
          </article>

          <article className="dp-outcome dp-outcome-neutral">
            <CircleHelp aria-hidden="true" />

            <div>
              <h3>Unverified</h3>
              <p>
                The available evidence does not
                establish another valid final outcome.
              </p>
            </div>
          </article>

        </div>

        <p className="dp-rules-note">
          Cancellation is a separate request lifecycle
          state, not a fifth verification outcome.
        </p>
      </section>

      <section className="dp-card">
        <h2>
          <Clock
            className="dp-inline-icon"
            aria-hidden="true"
          />
          Response timing
        </h2>

        <div className="dp-rules-timeline">
          <article>
            <strong>0 minutes</strong>
            <span>Challenge issued</span>
          </article>

          <article>
            <strong>5 minutes</strong>
            <span>Normal corroboration unlock</span>
          </article>

          <article>
            <strong>10 minutes</strong>
            <span>Challenge expires</span>
          </article>
        </div>

        <p>
          Earlier corroboration is available only when
          explicitly authorised under the applicable
          request policy.
        </p>

        <p>
          New responses at or after expiry are refused.
          Previously accepted evidence remains subject
          to historical verification.
        </p>
      </section>

      <section className="dp-card">
        <h2>
          <ShieldAlert
            className="dp-inline-icon"
            aria-hidden="true"
          />
          Compromised devices
        </h2>

        <p>
          A compromised device cannot submit new
          trusted verification responses.
        </p>

        <div className="dp-rules-grid">
          <article className="dp-rule-item">
            <h3>Valid when signed</h3>
            <p>
              Evaluates trust at the historical
              signing time.
            </p>
          </article>

          <article className="dp-rule-item">
            <h3>Trusted now</h3>
            <p>
              Evaluates the device's current
              trust status.
            </p>
          </article>
        </div>

        <p>
          Later compromise does not automatically
          invalidate previously accepted evidence.
        </p>
      </section>

      <section className="dp-card">
        <h2>
          <FileCheck
            className="dp-inline-icon"
            aria-hidden="true"
          />
          Receipt verification
        </h2>

        <ul className="dp-rules-list">
          <li>Digital signature validity</li>
          <li>Original request binding</li>
          <li>Historical device trust</li>
          <li>Current device trust</li>
          <li>Cardano commitment verification</li>
        </ul>

        <p>
          Cardano registration demonstrates that a
          receipt commitment was recorded. Registration
          alone does not prove that a request was
          authorised.
        </p>
      </section>

      <section className="dp-card dp-rules-limitations">
        <h2>
          <Info
            className="dp-inline-icon"
            aria-hidden="true"
          />
          Prototype limitations
        </h2>

        <ul className="dp-rules-list">
          <li>
            Phase 1 uses pre-seeded demonstration
            identities and simulated device possession.
          </li>

          <li>
            The demo clock represents simulated
            application time.
          </li>

          <li>
            Genuine and simulated Midnight verification
            must be clearly distinguished.
          </li>

          <li>
            This prototype does not independently
            establish real-world identity or family
            relationships.
          </li>

          <li>
            Private request contents and credential
            secrets must not be published on-chain.
          </li>
        </ul>
      </section>

    </section>
  );
}
