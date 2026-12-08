/**
 * DeepProof - Public Technical Overview
 *
 * Explains request-specific verification,
 * trusted devices, signed decisions,
 * Midnight proofs and Cardano receipts.
 *
 * Public educational content only.
 * Does not perform verification operations.
 */

import { useEffect, useState } from 'react'
import { Link } from 'react-router'

import {
  ArrowLeft,
  ArrowRight,
  ClipboardCheck,
  LockKeyhole,
  Smartphone,
  ShieldCheck,
  UsersRound,
  Fingerprint,
  ListChecks,
  ReceiptText,
  ShieldAlert,
} from 'lucide-react'

import { BrandLogo } from '../components/common/BrandLogo'
import { BackgroundWaves } from '../components/common/BackgroundWaves'
import { AppFooter } from '../components/layout/AppFooter'

import { ROUTES } from '../routes/paths'

import './home-page.css'
import './technical-overview.css'

// 1. Technical explanation sections

const topics = [
  {
    id: 'request-integrity',
    number: '01',
    icon: LockKeyhole,
    title: 'Request Integrity',
    summary:
      'Protect the original request against unnoticed changes.',
    paragraphs: [
      'When a verification request is created, DeepProof binds the verification process to its original details. These may include the expected sender, request type, amount, destination and description.',
      'A cryptographic request hash acts as a digital fingerprint of the original request. Changing the request details changes the corresponding hash.',
      'A verification challenge associates a response with a particular request. The applicable request state, challenge validity and time restrictions must be checked before a response is accepted.',
    ],
    takeaway:
      'A confirmation for one payment request must not be reused to authorise a different payment or destination.',
  },
  {
    id: 'trusted-devices',
    number: '02',
    icon: Smartphone,
    title: 'Trusted Devices',
    summary:
      'Establish whether a responding device meets the required trust conditions.',
    paragraphs: [
      'DeepProof associates verification responses with registered devices. Device registration alone does not necessarily mean that a device is eligible to provide a trusted response.',
      'The applicable trusted circle membership, device approval and device trust conditions must be satisfied before protected verification operations are accepted.',
      'Historical device trust at the time a response was accepted is distinct from the current trust status of that device. A later trust change must not be presented as though it occurred before acceptance.',
    ],
    takeaway:
      'A response must come from an eligible registered device, not simply from someone who can access an account.',
  },
  {
    id: 'direct-authorisation',
    number: '03',
    icon: ShieldCheck,
    title: 'Direct Authorisation',
    summary:
      'Receive a signed confirmation or rejection from the expected sender.',
    paragraphs: [
      'The expected sender reviews the locked request information before selecting a confirmation or rejection.',
      'The direct response uses protected device signing. The verification process checks the signature, responding identity, device eligibility, original request binding and applicable challenge.',
      'A response is not considered accepted merely because the user selected a button or the device generated a signature. Acceptance must be established by the authoritative backend.',
      'An otherwise eligible direct sender decision does not require a Midnight credential solely because the system also supports privacy-preserving corroboration.',
    ],
    takeaway:
      'Direct authorisation applies only to the specific request confirmed by the expected sender.',
  },
  {
    id: 'trusted-circle',
    number: '04',
    icon: UsersRound,
    title: 'Trusted Circle and Policy',
    summary:
      'Apply membership, eligibility and corroboration requirements.',
    paragraphs: [
      'A trusted circle provides an organised group of approved members and registered devices that may participate in applicable verification workflows.',
      'Verification rules determine which members may provide supporting evidence, when corroboration becomes available and which requirements must be satisfied.',
      'Supporting responses are evaluated separately from direct sender decisions. Timing restrictions, insufficient evidence and blocking concerns can prevent a corroboration-based result.',
      'Corroboration cannot override a valid direct sender rejection and does not independently constitute direct authorisation.',
    ],
    takeaway:
      'Supporting evidence helps evaluate a request but is not a substitute for the expected sender explicitly authorising it.',
  },
  {
    id: 'midnight-verification',
    number: '05',
    icon: Fingerprint,
    title: 'Midnight Verification',
    summary:
      'Support credential verification while protecting private information.',
    paragraphs: [
      'Midnight provides privacy-preserving verification capabilities for applicable supporting-response workflows.',
      'A credential commitment represents credential information without requiring the application interface to reveal private credential secrets or proof witnesses.',
      'Where required, an eligible participant provides proof evidence associated with the applicable verification context. The verifier must establish whether that evidence satisfies the required conditions.',
      'Genuine Midnight verification, simulated verification and local prototype verification are distinct modes. A simulated or prototype result must never be described as genuine Midnight verification.',
      'Pending, rejected or unavailable proof verification must not be presented as a successfully verified proof.',
    ],
    takeaway:
      'Privacy-preserving proofs can establish applicable eligibility conditions without displaying unnecessary private credential information.',
  },
  {
    id: 'verification-outcomes',
    number: '06',
    icon: ListChecks,
    title: 'Verification Outcomes',
    summary:
      'Evaluate accepted evidence against the applicable verification rules.',
    paragraphs: [
      'DeepProof determines verification outcomes from accepted evidence rather than from unconfirmed frontend actions.',
      'Accepted direct sender confirmation establishes direct authorisation for the original request. Accepted direct sender rejection establishes that the request was rejected.',
      'Supporting evidence is evaluated against the applicable corroboration policy. It does not establish direct sender authorisation.',
      'Missing responses, incomplete proof verification, insufficient supporting evidence and blocking concerns must not be presented as successful direct authorisation.',
      'Pending, expired and cancelled are request lifecycle conditions. They must not automatically be interpreted as positive or negative verification outcomes.',
    ],
    takeaway:
      'Always read the actual outcome and its explanation before deciding whether to act.',
  },
  {
    id: 'cardano-receipts',
    number: '07',
    icon: ReceiptText,
    title: 'Cardano Receipts',
    summary:
      'Support independent checks of verification receipt integrity.',
    paragraphs: [
      'Verification receipts provide records associated with the verification process and its accepted evidence.',
      'Where available, Cardano commitments support independent checks of the integrity of the corresponding verification receipt.',
      'Receipt registration and verification decision acceptance are separate operations. A decision may have been accepted while its receipt registration is still pending.',
      'A pending or unavailable receipt must not be described as successfully registered. A receipt commitment does not independently prove that an external transaction is legitimate or safe.',
    ],
    takeaway:
      'Receipt integrity provides additional evidence about a verification record, not a guarantee about the real-world transaction.',
  },
  {
    id: 'privacy-limitations',
    number: '08',
    icon: ShieldAlert,
    title: 'Privacy and Limitations',
    summary:
      'Understand what DeepProof verifies and what it cannot guarantee.',
    paragraphs: [
      'DeepProof is designed to verify specific requests and their associated responses. It is not a tool for detecting whether an image, video or audio recording has been manipulated.',
      'Private signing keys, credential secrets and private proof witnesses must remain protected and must not be exposed through public verification presentations.',
      'A verified result does not guarantee that an external payment, instruction or transaction is safe. Users should independently review the request and contact trusted parties when necessary.',
      'Demonstration accounts and example results are intended for illustration. Simulated evidence must not be relied upon as genuine verification.',
    ],
    takeaway:
      'Verify the request, not just the appearance. Use the verification result as one part of an informed decision.',
  },
] as const

// 2. Illustrative verification process

const processSteps = [
  {
    icon: ClipboardCheck,
    title: 'Create and lock the request',
    description:
      'Bind verification to the original request information.',
  },
  {
    icon: Smartphone,
    title: 'Check responding eligibility',
    description:
      'Evaluate identity, membership and device trust.',
  },
  {
    icon: ShieldCheck,
    title: 'Validate the response',
    description:
      'Check signed decisions or applicable supporting evidence.',
  },
  {
    icon: Fingerprint,
    title: 'Apply policy and proof requirements',
    description:
      'Evaluate applicable verification conditions.',
  },
  {
    icon: ReceiptText,
    title: 'Present the verification result',
    description:
      'Explain the outcome and receipt availability separately.',
  },
]

// 3. Continuous original wave artwork

function TechnicalBackground() {
  return (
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
  )
}

// 4. Public navigation

function TechnicalNavigation() {
  return (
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
          <Link
            to={ROUTES.HOW_IT_WORKS}
            aria-current="page"
          >
            How it works
          </Link>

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

            <ArrowRight
              size={16}
              aria-hidden="true"
            />
          </Link>
        </nav>
      </div>
    </header>
  )
}

// 5. Technical overview page

export function TechnicalOverviewPage() {
  const [activeTopicId, setActiveTopicId] =
    useState<string | null>(null)

  useEffect(() => {
    if (!activeTopicId) return

    const section = document.getElementById(activeTopicId)

    if (section) {
      const reduceMotion = window.matchMedia(
        '(prefers-reduced-motion: reduce)'
      ).matches

      section.scrollIntoView({
        behavior: reduceMotion ? 'auto' : 'smooth',
        block: 'start',
      })
    }
  }, [activeTopicId])

  function closeTopic() {
    const previousTopicId = activeTopicId

    setActiveTopicId(null)

    if (previousTopicId) {
      document
        .getElementById(`topic-button-${previousTopicId}`)
        ?.focus()
    }
  }

  return (
    <div className="home-page technical-overview-page">
      <TechnicalBackground />


      <TechnicalNavigation />

      <main className="technical-main">
        <div className="home-container">

          <Link
            to={ROUTES.ROOT}
            className="technical-back-link"
          >
            <ArrowLeft
              size={16}
              aria-hidden="true"
            />

            Back to DeepProof
          </Link>

          {/* 6. Page introduction */}

          <section className="technical-introduction">
            <div className="home-eyebrow">
              <span />

              UNDERSTANDING DEEPPROOF
            </div>

            <h1>
              The Technology Behind
              {' '}
              <span>DeepProof</span>
            </h1>

            <p>
              Discover how request integrity,
              trusted devices, signed responses
              and privacy-preserving verification
              help you evaluate sensitive requests.
            </p>
          </section>

          {/* 7. Illustrative verification process */}

          <section
            className="technical-process"
            aria-labelledby="technical-process-heading"
          >
            <h2 id="technical-process-heading">
              The Verification Process
            </h2>

            <p className="technical-section-description">
              An overview of how information
              moves through the verification workflow.
            </p>

            <ol className="technical-process-list">
              {processSteps.map((step, index) => {
                const Icon = step.icon

                return (
                  <li
                    className="technical-process-step"
                    key={step.title}
                  >
                    <span className="technical-icon">
                      <Icon
                        size={22}
                        aria-hidden="true"
                      />
                    </span>

                    <div className="technical-process-copy">
                      <span className="technical-step-number">
                        STEP {index + 1}
                      </span>

                      <h3>{step.title}</h3>

                      <p>{step.description}</p>
                    </div>
                  </li>
                )
              })}
            </ol>
          </section>

          {/* 8. Topic navigation */}

          <section
            className="technical-topics"
            aria-labelledby="technical-topics-heading"
          >
            <h2 id="technical-topics-heading">
              Explore the Technology
            </h2>

            <p className="technical-section-description">
              Select a topic to understand its role
              in the DeepProof verification process.
            </p>

            <nav
              aria-label="Technical topics"
              className="technical-topic-grid"
            >
              {topics.map(topic => {
                const Icon = topic.icon

                return (
                  <button
                    type="button"
                    id={`topic-button-${topic.id}`}
                    className={`technical-topic-card${activeTopicId === topic.id ? ' is-active' : ''}`}
                    aria-expanded={activeTopicId === topic.id}
                    aria-controls={topic.id}
                    onClick={() =>
                      setActiveTopicId(current =>
                        current === topic.id ? null : topic.id
                      )
                    }
                    key={topic.id}
                  >
                    <div className="technical-topic-top">
                      <span className="technical-icon">
                        <Icon
                          size={22}
                          aria-hidden="true"
                        />
                      </span>

                      <span className="technical-step-number">
                        {topic.number}
                      </span>
                    </div>

                    <h3>{topic.title}</h3>

                    <p>{topic.summary}</p>

                    <span className="technical-topic-action">
                      {activeTopicId === topic.id
                        ? 'Show less'
                        : 'Learn more'}

                      <ArrowRight
                        size={15}
                        aria-hidden="true"
                      />
                    </span>
                  </button>
                )
              })}
            </nav>
          </section>

          {/* 9. Complete technical explanations */}

          <div className="technical-detail-sections">
            {topics.map(topic => {
              const Icon = topic.icon

              return (
                <section
                  className="technical-detail-card"
                  hidden={activeTopicId !== topic.id}
                  id={topic.id}
                  key={topic.id}
                  aria-labelledby={`${topic.id}-heading`}
                >
                  <div className="technical-detail-heading">
                    <span className="technical-icon">
                      <Icon
                        size={24}
                        aria-hidden="true"
                      />
                    </span>

                    <div>
                      <span className="technical-step-number">
                        SECTION {topic.number}
                      </span>

                      <h2 id={`${topic.id}-heading`}>
                        {topic.title}
                      </h2>
                    </div>
                  </div>

                  <div className="technical-detail-actions">
                    <button
                      type="button"
                      className="technical-detail-close"
                      onClick={closeTopic}
                    >
                      Close details
                    </button>
                  </div>

                  <div className="technical-detail-copy">
                    {topic.paragraphs.map(paragraph => (
                      <p key={paragraph}>
                        {paragraph}
                      </p>
                    ))}
                  </div>

                  <div className="technical-takeaway">
                    <h3>What this means for you</h3>

                    <p>{topic.takeaway}</p>
                  </div>
                </section>
              )
            })}
          </div>

          {/* 10. Final guidance */}

          <section className="technical-final">
            <ShieldCheck
              size={34}
              aria-hidden="true"
            />

            <h2>Verify Before You Act</h2>

            <p>
              DeepProof helps you make more informed
              decisions by checking specific requests
              and their associated verification evidence.
            </p>

            <div className="technical-final-actions">
              <Link
                to={ROUTES.ROOT}
                className="home-button home-button--secondary"
              >
                Return to DeepProof
              </Link>

              <Link
                to={ROUTES.SIGNUP}
                className="home-button"
              >
                Get Started

                <ArrowRight
                  size={16}
                  aria-hidden="true"
                />
              </Link>
            </div>
          </section>
        </div>
      </main>

      <AppFooter />
    </div>
  )
}