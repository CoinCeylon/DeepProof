/**
 * DeepProof - Profile and Settings
 * Presentation Regression Tests
 *
 * Frames 18, 18A, 18B and 18C.
 *
 * Backend-independent frontend tests.
 */

import {
  describe,
  expect,
  it,
} from 'vitest'

import {
  render,
  screen,
} from '@testing-library/react'

import {
  MemoryRouter,
} from 'react-router'

import {
  ProfilePage,
  validateProfileName,
  validatePasswordForm,
} from '../../src/pages/ProfilePage'

import type {
  ProfilePresentation,
  ProfileCredentialStatus,
} from '../../src/pages/ProfilePage'

// 1. Example profile fixture

const PROFILE:
  ProfilePresentation = {
    fullName: 'Alex Morgan',

    email:
      'alex.morgan@example.com',

    credentialStatus: 'READY',

    canEditProfile: true,

    canChangePassword: true,
  }

// 2. Rendering helper

function renderProfile(
  presentation:
    ProfilePresentation =
      PROFILE,

  preview = true,
) {
  return render(
    <MemoryRouter>
      <ProfilePage
        presentation={presentation}
        preview={preview}
      />
    </MemoryRouter>,
  )
}

// 3. Profile presentation

describe(
  'Profile and Settings presentation',
  () => {
    it(
      'renders the profile heading',
      () => {
        renderProfile()

        expect(
          screen.getByRole('heading', {
            level: 1,
            name: 'Profile and Settings',
          }),
        ).toBeInTheDocument()
      },
    )

    it(
      'displays the supplied full name',
      () => {
        renderProfile()

        expect(
          screen.getByText('Alex Morgan'),
        ).toBeInTheDocument()
      },
    )

    it(
      'displays the supplied email',
      () => {
        renderProfile()

        expect(
          screen.getByText(
            'alex.morgan@example.com',
          ),
        ).toBeInTheDocument()
      },
    )

    it(
      'provides Edit Profile',
      () => {
        renderProfile()

        expect(
          screen.getByRole('button', {
            name: 'Edit Profile',
          }),
        ).toBeEnabled()
      },
    )

    it(
      'provides Change Password',
      () => {
        renderProfile()

        expect(
          screen.getByRole('button', {
            name: 'Change Password',
          }),
        ).toBeEnabled()
      },
    )

    it(
      'provides Log Out',
      () => {
        renderProfile()

        expect(
          screen.getByRole('button', {
            name: 'Log Out',
          }),
        ).toBeEnabled()
      },
    )

    it(
      'links to Registered Devices',
      () => {
        renderProfile()

        expect(
          screen.getByRole('link', {
            name: /registered devices/i,
          }),
        ).toHaveAttribute(
          'href',
          '/circle/devices',
        )
      },
    )

    it(
      'links to Trusted Circle',
      () => {
        renderProfile()

        expect(
          screen.getByRole('link', {
            name: /trusted circle/i,
          }),
        ).toHaveAttribute(
          'href',
          '/circle/members',
        )
      },
    )

    it(
      'links to Verification Rules',
      () => {
        renderProfile()

        expect(
          screen.getByRole('link', {
            name: /verification rules/i,
          }),
        ).toHaveAttribute(
          'href',
          '/circle/rules',
        )
      },
    )
  },
)

// 4. Presentation restrictions

describe(
  'Profile operation restrictions',
  () => {
    it(
      'disables editing when permission is absent',
      () => {
        renderProfile({
          ...PROFILE,

          canEditProfile: false,
        })

        expect(
          screen.getByRole('button', {
            name: 'Edit Profile',
          }),
        ).toBeDisabled()
      },
    )

    it(
      'disables password changes when permission is absent',
      () => {
        renderProfile({
          ...PROFILE,

          canChangePassword: false,
        })

        expect(
          screen.getByRole('button', {
            name: 'Change Password',
          }),
        ).toBeDisabled()
      },
    )

    it(
      'does not enable account mutations outside preview',
      () => {
        renderProfile(PROFILE, false)

        expect(
          screen.getByRole('button', {
            name: 'Edit Profile',
          }),
        ).toBeDisabled()

        expect(
          screen.getByRole('button', {
            name: 'Change Password',
          }),
        ).toBeDisabled()
      },
    )

    it(
      'does not fabricate missing profile information',
      () => {
        render(
          <MemoryRouter>
            <ProfilePage />
          </MemoryRouter>,
        )

        expect(
          screen.getAllByText(
            'Unavailable',
          ).length,
        ).toBeGreaterThanOrEqual(2)

        expect(
          screen.getByRole('button', {
            name: 'Edit Profile',
          }),
        ).toBeDisabled()
      },
    )
  },
)

// 5. Credential status

describe(
  'Credential readiness presentation',
  () => {
    const statuses: readonly {
      status: ProfileCredentialStatus
      label: string
    }[] = [
      {
        status: 'READY',
        label: 'Ready',
      },
      {
        status: 'NOT_PROVISIONED',
        label: 'Not provisioned',
      },
      {
        status: 'INELIGIBLE',
        label: 'Not eligible',
      },
      {
        status: 'REVOKED',
        label: 'Revoked',
      },
      {
        status: 'EXPIRED',
        label: 'Expired',
      },
      {
        status: 'FAILED',
        label: 'Failed',
      },
      {
        status: 'UNAVAILABLE',
        label: 'Unavailable',
      },
    ]

    for (const item of statuses) {
      it(
        `renders credential status ${item.status}`,
        () => {
          renderProfile({
            ...PROFILE,

            credentialStatus:
              item.status,
          })

          expect(
            screen.getByRole('heading', {
              name: 'Corroboration Credential',
            }),
          ).toBeInTheDocument()

          expect(
            screen.getByText(
              item.label,
              { exact: true },
            ),
          ).toBeInTheDocument()
        },
      )
    }

    it(
      'does not expose provisioning retry',
      () => {
        renderProfile({
          ...PROFILE,

          credentialStatus: 'FAILED',
        })

        expect(
          screen.queryByRole('button', {
            name: /retry provisioning/i,
          }),
        ).not.toBeInTheDocument()
      },
    )

    it(
      'does not expose automatic revoked-credential recovery',
      () => {
        renderProfile({
          ...PROFILE,

          credentialStatus: 'REVOKED',
        })

        expect(
          screen.queryByRole('button', {
            name: /recover credential/i,
          }),
        ).not.toBeInTheDocument()
      },
    )
  },
)

// 6. Profile name validation

describe(
  'Profile name validation',
  () => {
    it(
      'rejects an empty name',
      () => {
        expect(
          validateProfileName(''),
        ).toBe(
          'Please enter your full name.',
        )
      },
    )

    it(
      'rejects whitespace-only names',
      () => {
        expect(
          validateProfileName('   '),
        ).toBe(
          'Please enter your full name.',
        )
      },
    )

    it(
      'accepts a non-empty name',
      () => {
        expect(
          validateProfileName(
            'Taylor Morgan',
          ),
        ).toBeNull()
      },
    )
  },
)

// 7. Password form validation

describe(
  'Password form validation',
  () => {
    const VALID_EXAMPLE = {
      currentPassword:
        'example-current-password',

      newPassword:
        'example-new-password',

      confirmPassword:
        'example-new-password',
    }

    it(
      'requires the current password',
      () => {
        expect(
          validatePasswordForm({
            ...VALID_EXAMPLE,

            currentPassword: '',
          }),
        ).toBe(
          'Please enter your current password.',
        )
      },
    )

    it(
      'requires at least fifteen characters in this presentation',
      () => {
        expect(
          validatePasswordForm({
            ...VALID_EXAMPLE,

            newPassword: 'short',

            confirmPassword: 'short',
          }),
        ).toBe(
          'Your new password must contain at least 15 characters.',
        )
      },
    )

    it(
      'rejects different confirmation values',
      () => {
        expect(
          validatePasswordForm({
            ...VALID_EXAMPLE,

            confirmPassword:
              'different-example-password',
          }),
        ).toBe(
          'Your passwords do not match.',
        )
      },
    )

    it(
      'accepts matching valid example values',
      () => {
        expect(
          validatePasswordForm(
            VALID_EXAMPLE,
          ),
        ).toBeNull()
      },
    )
  },
)