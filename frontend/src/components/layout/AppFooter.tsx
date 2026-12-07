/**
 * DeepProof - Shared Application Footer
 *
 * Provides consistent branding and information
 * dialogs across public and authenticated pages.
 */

import { useState } from 'react'

import { Link } from 'react-router'

import { BrandLogo } from '../common/BrandLogo'
import { Dialog } from '../ui/Dialog'

import { ROUTES } from '../../routes/paths'

import './app-footer.css'

// 1. Information dialog types

type InformationDialog = 'privacy' | 'terms'

// 2. Privacy information

function PrivacyInformation() {
  return (
    <ol className="home-legal-sections">
      <li>
        <h3>Account and request information</h3>

        <ul>
          <li>
            Account and registered device information
            may be processed to support verification.
          </li>

          <li>
            Request details and verification records
            may be processed as part of the
            verification workflow.
          </li>
        </ul>
      </li>

      <li>
        <h3>Private verification information</h3>

        <ul>
          <li>
            Private signing keys and credential
            secrets must remain protected.
          </li>

          <li>
            Private proof witnesses must not be
            exposed through the application interface.
          </li>
        </ul>
      </li>

      <li>
        <h3>Demo environment</h3>

        <ul>
          <li>
            Avoid entering real financial details.
          </li>

          <li>
            Do not submit confidential information
            through demonstration accounts.
          </li>
        </ul>
      </li>
    </ol>
  )
}

// 3. Terms information

function TermsInformation() {
  return (
    <ol className="home-legal-sections">
      <li>
        <h3>Purpose of DeepProof</h3>

        <ul>
          <li>
            DeepProof supports the verification
            of sensitive requests.
          </li>

          <li>
            Verification does not guarantee that
            an external instruction or transaction
            is safe.
          </li>
        </ul>
      </li>

      <li>
        <h3>Responsible use</h3>

        <ul>
          <li>
            Review request details and verification
            outcomes before taking action.
          </li>

          <li>
            Corroboration alone does not constitute
            direct authorisation.
          </li>

          <li>
            Use the application only for legitimate
            and authorised verification activities.
          </li>
        </ul>
      </li>

      <li>
        <h3>Demo and real verification</h3>

        <ul>
          <li>
            Demonstration accounts are intended
            for testing and illustration.
          </li>

          <li>
            Simulated verification results must not
            be relied upon as genuine verification.
          </li>
        </ul>
      </li>
    </ol>
  )
}

// 4. Shared application footer

export function AppFooter() {
  const [activeDialog, setActiveDialog] =
    useState<InformationDialog | null>(null)

  function closeDialog() {
    setActiveDialog(null)
  }

  return (
    <footer className="dp-universal-footer">
      <div className="dp-universal-footer__inner">
        <div className="dp-universal-footer__brand">
          <Link
            to={ROUTES.ROOT}
            aria-label="DeepProof home"
          >
            <BrandLogo
              variant="horizontal"
              theme="dark"
              decorative
            />
          </Link>

          <p>Trust beyond appearances.</p>
        </div>

        <div className="dp-universal-footer__right">
          <nav aria-label="Footer navigation">
            <button
              type="button"
              onClick={() => setActiveDialog('privacy')}
            >
              Privacy
            </button>

            <button
              type="button"
              onClick={() => setActiveDialog('terms')}
            >
              Terms
            </button>
          </nav>

          <span>
            {'\u00A9'} {new Date().getFullYear()} DeepProof.
            {' '}All rights reserved.
          </span>
        </div>
      </div>

      <Dialog
        open={activeDialog !== null}
        title={
          activeDialog === 'privacy'
            ? 'Privacy'
            : 'Terms of Use'
        }
        onClose={closeDialog}
      >
        <div className="dp-footer-legal-content">
          {activeDialog === 'privacy' && (
            <PrivacyInformation />
          )}

          {activeDialog === 'terms' && (
            <TermsInformation />
          )}
        </div>
      </Dialog>
    </footer>
  )
}