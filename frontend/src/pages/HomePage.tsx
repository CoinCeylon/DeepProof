/**
 * DeepProof - Public Homepage
 *
 * Displays the public landing page, illustrative
 * verification flow and optional technical details.
 */

import { useId, useState } from 'react'

import { Link } from 'react-router'

import {
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ClipboardCheck,
  Fingerprint,
  LockKeyhole,
  MessageCircleCheck,
  ShieldCheck,
  Smartphone,
  UsersRound,
} from 'lucide-react'

import { BrandLogo } from '../components/common/BrandLogo'
import { BackgroundWaves } from '../components/common/BackgroundWaves'
import { AppFooter } from '../components/layout/AppFooter'
import { Button } from '../components/ui/Button'

import { ROUTES } from '../routes/paths'

import './home-page.css'

// 1. Verification steps

const steps = [
  {
    number: '01',
    icon: ClipboardCheck,
    title: 'Create a Request',
    description:
      'Enter the details of a sensitive request and select the expected sender.',
    technicalDescription:
      'DeepProof creates a request hash to help establish whether the original request details have changed. Verification is bound to the original request and its associated challenge. Direct authorisation applies only to that specific request.',
    technicalDetails: [
      {
        title: 'Request integrity',
        description:
          'The request hash represents the original request details and helps identify changes to those details.',
      },
      {
        title: 'Challenge binding',
        description:
          'A verification challenge is associated with the request so that a response cannot be treated as approval of a different request.',
      },
      {
        title: 'Request validity',
        description:
          'The system checks the applicable request state and time restrictions before accepting a verification response.',
      },
    ],
  },
  {
    number: '02',
    icon: MessageCircleCheck,
    title: 'Get a Response',
    description:
      'Receive a signed response from the expected sender or separate corroboration from eligible trusted circle members.',
    technicalDescription:
      'Direct sender responses use protected device signing. Eligible supporting responses use privacy-preserving Midnight proofs where required. DeepProof checks identity, membership, device trust and request validity before accepting evidence.',
    technicalDetails: [
      {
        title: 'Direct sender verification',
        description:
          'The system validates the expected sender, trusted device, request binding and applicable challenge before accepting a confirmation or rejection.',
      },
      {
        title: 'Midnight proofs',
        description:
          'Supporting responses use privacy-preserving credential proofs where required. Private credential information and proof witnesses are not displayed to other users.',
      },
      {
        title: 'Separate eligibility checks',
        description:
          'A valid Midnight credential is required for applicable corroboration workflows, but not for an otherwise eligible direct sender decision.',
      },
    ],
  },
  {
    number: '03',
    icon: ShieldCheck,
    title: 'Check the Result',
    description:
      'Review the verification outcome before deciding whether to act on the request.',
    technicalDescription:
      'DeepProof evaluates accepted evidence against the applicable verification rules. Where available, Cardano commitments support independent verification of receipt integrity. Corroboration alone is not direct authorisation. Missing responses, expiry and cancellation do not establish successful verification.',
    technicalDetails: [
      {
        title: 'Verification outcomes',
        description:
          'Accepted direct sender decisions take priority. Supporting responses are evaluated against the applicable corroboration requirements, including timing and blocking concerns.',
      },
      {
        title: 'Cardano receipt commitments',
        description:
          'Where available, Cardano commitments support independent checks of verification receipt integrity. Receipt registration remains separate from successful decision acceptance.',
      },
      {
        title: 'Verification limitations',
        description:
          'A verification outcome applies to the original request. It does not independently establish whether media is genuine or whether an external transaction is safe.',
      },
    ],
  },
]

// 2. DeepProof features

const features = [
  {
    icon: Fingerprint,
    title: 'Impersonation Protection',
    description:
      'Reduce the risk of impersonation by checking the request with the expected sender.',
  },
  {
    icon: Smartphone,
    title: 'Trusted Device Responses',
    description:
      'Receive signed responses from registered devices that meet the applicable trust requirements.',
  },
  {
    icon: CheckCircle2,
    title: 'Verifiable Receipts',
    description:
      'Access independently checkable verification records when receipts are available.',
  },
  {
    icon: LockKeyhole,
    title: 'Privacy-Aware Verification',
    description:
      'Support verification without exposing unnecessary private information.',
  },
]

// 3. Individual verification step

interface VerificationStepProps {
  readonly step: (typeof steps)[number]
}

function VerificationStep({
  step,
}: VerificationStepProps) {
  const [expanded, setExpanded] = useState(false)

  const detailsId = useId()

  const Icon = step.icon

  return (
    <article className="home-step-card">
      <div className="home-step-card__base">
        <div className="home-step-card__top">
          <span className="home-step-card__icon">
            <Icon size={23} aria-hidden="true" />
          </span>

          <span className="home-step-card__number">
            {step.number}
          </span>
        </div>

        <h3>{step.title}</h3>

        <p>{step.description}</p>

        <div className="home-step-technical">
          <Button
            variant="ghost"
            size="sm"
            className="home-technical-button"
            aria-label={`Technical details: ${step.title}`}
            aria-expanded={expanded}
            aria-controls={detailsId}
            trailingIcon={
              expanded ? (
                <ChevronUp
                  size={14}
                  aria-hidden="true"
                />
              ) : (
                <ChevronDown
                  size={14}
                  aria-hidden="true"
                />
              )
            }
            onClick={() => {
              setExpanded(current => !current)
            }}
          >
            Technical details
          </Button>
        </div>
      </div>

      <div
        id={detailsId}
        className="home-step-technical__content"
        hidden={!expanded}
      >
        <p>{step.technicalDescription}</p>

        <dl className="home-technical-details">
          {step.technicalDetails.map(detail => (
            <div
              className="home-technical-detail"
              key={detail.title}
            >
              <dt>{detail.title}</dt>

              <dd>{detail.description}</dd>
            </div>
          ))}
        </dl>
      </div>
    </article>
  )
}

// 4. Illustrative verification flow

function VerificationPreview() {
  return (
    <div
      className="home-preview"
      aria-label="Illustration of the DeepProof verification process"
    >
      <div className="home-preview__topline">
        <span className="home-preview__eyebrow">
          VERIFICATION FLOW
        </span>

        <span className="home-preview__live">
          <span /> ILLUSTRATION
        </span>
      </div>

      <div className="home-preview__request">
        <div className="home-preview__request-icon">
          <LockKeyhole size={19} aria-hidden="true" />
        </div>

        <div className="home-preview__request-copy">
          <strong>Sensitive request</strong>
          <span>A request that needs confirmation.</span>
        </div>
      </div>

      <div className="home-preview__connector">
        <span />
      </div>

      <div className="home-preview__step">
        <div className="home-preview__step-icon home-preview__step-icon--indigo">
          <UsersRound size={19} aria-hidden="true" />
        </div>

        <div className="home-preview__step-copy">
          <strong>Trusted contact + device</strong>

          <span>
            Receive a signed response from a trusted device.
          </span>
        </div>
      </div>

      <div className="home-preview__connector">
        <span />
      </div>

      <div className="home-preview__result">
        <div className="home-preview__result-icon">
          <Check size={19} aria-hidden="true" />
        </div>

        <div className="home-preview__result-copy">
          <strong>Verifiable result</strong>

          <span>
            Check the verification outcome before acting.
          </span>
        </div>
      </div>
    </div>
  )
}

// 5. Public homepage

export function HomePage() {
  return (
    <div className="home-page">
      {/* Continuous homepage wave artwork */}

      <div
        className="home-wave-system"
        aria-hidden="true"
      >
        <div className="home-wave-layer home-wave-layer--hero">
          <BackgroundWaves />
        </div>

        <div className="home-wave-layer home-wave-layer--middle">
          <BackgroundWaves />
        </div>

        <div className="home-wave-layer home-wave-layer--features">
          <BackgroundWaves />
        </div>

        <div className="home-wave-layer home-wave-layer--bottom">
          <BackgroundWaves />
        </div>
      </div>




      {/* 7. Navigation */}

      <header className="home-nav">
        <div className="home-container home-nav__inner">
          <Link
            to={ROUTES.ROOT}
            className="home-nav__brand"
            aria-label="DeepProof home"
          >
            <BrandLogo
              variant="horizontal"
              theme="dark"
            />
          </Link>

          <nav
            className="home-nav__links"
            aria-label="Main navigation"
          >
            <a href="#how-it-works">
              How it works
            </a>

            <Link
              to={ROUTES.LOGIN}
              className="home-nav__login"
            >
              Log in
            </Link>

            <Link
              to={ROUTES.SIGNUP}
              className="home-button home-button--nav"
            >
              Get Started
              <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </nav>
        </div>
      </header>

      <main>

        {/* 8. Hero section */}

        <section className="home-hero">
          <div className="home-container home-hero__grid">
            <div className="home-hero__content">
              <div className="home-eyebrow">
                <span /> REQUEST VERIFICATION
              </div>

              <h1>
                Verify Requests <span>Before You Act</span>
              </h1>

              <p className="home-hero__description">
                DeepProof helps you check sensitive requests
                with trusted contacts. Send a verification
                request and receive a signed response from a
                circle-trusted device.
              </p>

              <div className="home-hero__actions">
                <Link
                  to={ROUTES.SIGNUP}
                  className="home-button"
                >
                  Get Started
                  <ArrowRight size={17} aria-hidden="true" />
                </Link>

                <a
                  href="#how-it-works"
                  className="home-button home-button--secondary"
                >
                  How It Works
                </a>
              </div>

              <div className="home-hero__trust-note">
                <ShieldCheck
                  size={17}
                  aria-hidden="true"
                />

                Verify the request, not just the appearance.
              </div>
            </div>

            <VerificationPreview />
          </div>

          <div
            className="home-hero__glow"
            aria-hidden="true"
          />
        </section>

        {/* 9. How It Works */}

        <section
          className="home-section home-how"
          id="how-it-works"
        >
          <div className="home-container">
            <div className="home-section__heading">
              <h2>How It Works</h2>

              <p>
                Verify sensitive requests through
                three simple steps.
              </p>
            </div>

            <div className="home-steps">
              {steps.map(step => (
                <VerificationStep
                  key={step.number}
                  step={step}
                />
              ))}
            </div>

            <div className="home-technical-overview-link">
              <Link
                to={ROUTES.HOW_IT_WORKS}
                className="home-button home-button--secondary"
              >
                Explore the Technical Details

                <ArrowRight
                  size={16}
                  aria-hidden="true"
                />
              </Link>
            </div>

            <p className="home-verification-limitation">
              DeepProof verifies a specific request and
              its associated responses. It does not detect
              fake or altered media, and verification does
              not guarantee that an external transaction
              is safe.
            </p>
          </div>
        </section>

        {/* 10. Why DeepProof */}

        <section className="home-section home-why">
          <div className="home-container">
            <div className="home-section__heading">
              <h2>Why DeepProof?</h2>

              <p>
                Make more informed decisions through
                request-specific verification, trusted
                devices and verifiable evidence.
              </p>
            </div>

            <div className="home-features">
              {features.map(({
                icon: Icon,
                title,
                description,
              }, index) => (
                <article
                  className="home-feature-card"
                  key={title}
                >
                  <span className="home-feature-card__icon">
                    <Icon size={22} aria-hidden="true" />
                  </span>

                  <span className="home-feature-card__index">
                    0{index + 1}
                  </span>

                  <h3>{title}</h3>

                  <p>{description}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* 11. Final call to action */}

        <section className="home-cta">
          <div className="home-container home-cta__inner">
            <h2>Verify Before You Act</h2>

            <p>
              Get started with DeepProof and make
              more informed decisions about sensitive
              requests.
            </p>

            <Link
              to={ROUTES.SIGNUP}
              className="home-button"
            >
              Get Started
              <ArrowRight size={17} aria-hidden="true" />
            </Link>
          </div>
        </section>
      </main>

      {/* 12. Shared footer */}

      <AppFooter />
    </div>
  )
}