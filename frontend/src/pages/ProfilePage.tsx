/**
 * DeepProof - Profile and Settings
 *
 * Frame 18 - Profile and Settings.
 * Frame 18A - Edit Profile.
 * Frame 18B - Change Password.
 * Frame 18C - Log Out Confirmation.
 *
 * Independent frontend presentation.
 *
 * Real account changes use authenticated callbacks.
 * Development preview remains local-only.
 */

import {
  useState,
  useRef,
} from 'react'

import type {
  FormEvent,
  ReactNode,
} from 'react'

import {
  Link,
} from 'react-router'

import {
  ArrowRight,
  Eye,
  EyeOff,
  Settings,
  ShieldCheck,
  Smartphone,
  UsersRound,
} from 'lucide-react'

import {
  BackgroundWaves,
} from '../components/common/BackgroundWaves'

import {
  Button,
  Card,
  Dialog,
  Input,
} from '../components/ui'

import { ROUTES } from '../routes/paths'

import './profile-page.css'

// 1. Presentation contracts

export type ProfileCredentialStatus =
  | 'NOT_PROVISIONED'
  | 'INELIGIBLE'
  | 'REVOKED'
  | 'EXPIRED'
  | 'FAILED'
  | 'READY'
  | 'LOADING'
  | 'UNAVAILABLE'

export type ProfileDialogType =
  | 'edit'
  | 'password'
  | 'logout'

export interface ProfilePresentation {
  readonly fullName: string
  readonly email: string

  readonly credentialStatus:
    ProfileCredentialStatus

  readonly canEditProfile: boolean
  readonly canChangePassword: boolean
}

interface ProfilePageProps {
  readonly presentation?: ProfilePresentation
  readonly initialDialog?: ProfileDialogType
  readonly preview?: boolean

  readonly onPreviewLogout?: () => void
  readonly onLogout?: () => Promise<void>
  readonly onUpdateProfile?: (name: string) => Promise<void>
  readonly onChangePassword?: (values: PasswordValues) => Promise<void>
}

interface PasswordValues {
  readonly currentPassword: string
  readonly newPassword: string
  readonly confirmPassword: string
}

// 2. Default password form

const EMPTY_PASSWORDS: PasswordValues = {
  currentPassword: '',
  newPassword: '',
  confirmPassword: '',
}

// 3. Credential presentation settings

const CREDENTIAL_STATES = {
  LOADING: {
    label: 'Checking status',
    description:
      'Checking your current corroboration credential status.',
    tone: 'neutral',
  },

  READY: {
    label: 'Ready',

    description:
      'Your credential is ready for eligible corroboration requests.',

    tone: 'positive',
  },

  NOT_PROVISIONED: {
    label: 'Not provisioned',

    description:
      'Your verification credential has not yet been provisioned.',

    tone: 'neutral',
  },

  INELIGIBLE: {
    label: 'Not eligible',

    description:
      'Your account does not currently meet the credential eligibility requirements.',

    tone: 'warning',
  },

  REVOKED: {
    label: 'Revoked',

    description:
      'Your credential has been revoked. Corroboration is unavailable.',

    tone: 'negative',
  },

  EXPIRED: {
    label: 'Expired',

    description:
      'Your credential has expired. Corroboration is unavailable.',

    tone: 'warning',
  },

  FAILED: {
    label: 'Failed',

    description:
      'Credential provisioning failed. Check your onboarding status.',

    tone: 'negative',
  },

  UNAVAILABLE: {
    label: 'Unavailable',

    description:
      'Credential status is temporarily unavailable.',

    tone: 'neutral',
  },
} as const

// 4. Profile field validation

export function validateProfileName(
  name: string,
): string | null {
  if (name.trim().length === 0) {
    return 'Please enter your full name.'
  }

  return null
}

// 5. Password field validation

export function validatePasswordForm(
  values: PasswordValues,
): string | null {
  if (!values.currentPassword) {
    return 'Please enter your current password.'
  }

  if (values.newPassword.length < 15) {
    return 'Your new password must contain at least 15 characters.'
  }

  if (
    values.newPassword !== values.confirmPassword
  ) {
    return 'Your passwords do not match.'
  }

  return null
}

// 6. Password input with visibility control

function PasswordField({
  label,
  value,
  autoComplete,
  onChange,
}: {
  readonly label: string
  readonly value: string

  readonly autoComplete:
    'current-password' | 'new-password'

  readonly onChange:
    (value: string) => void
}) {
  const [visible, setVisible] =
    useState(false)

  return (
    <div className="profile-password-field">
      <Input
        label={label}
        type={visible ? 'text' : 'password'}
        value={value}
        autoComplete={autoComplete}
        onChange={event =>
          onChange(event.target.value)
        }
      />

      <button
        type="button"
        className="profile-password-toggle"
        aria-label={
          `${visible ? 'Hide' : 'Show'} ${label.toLowerCase()}`
        }
        aria-pressed={visible}
        onClick={() =>
          setVisible(current => !current)
        }
      >
        {visible ? (
          <EyeOff
            size={20}
            aria-hidden="true"
          />
        ) : (
          <Eye
            size={20}
            aria-hidden="true"
          />
        )}
      </button>
    </div>
  )
}

// 7. Quick-access card

function ProfileShortcut({
  title,
  description,
  to,
  icon,
}: {
  readonly title: string
  readonly description: string
  readonly to: string
  readonly icon: ReactNode
}) {
  return (
    <Link
      to={to}
      className="profile-shortcut"
    >
      <div className="profile-shortcut-heading">
        <span
          className="profile-shortcut-icon"
          aria-hidden="true"
        >
          {icon}
        </span>

        <h2>{title}</h2>

        <ArrowRight
          className="profile-shortcut-arrow"
          size={16}
          aria-hidden="true"
        />
      </div>

      <p>{description}</p>
    </Link>
  )
}

// 8. Read-only credential card

function ProfileCredentialCard({
  status,
}: {
  readonly status:
    ProfileCredentialStatus
}) {
  const credential =
    CREDENTIAL_STATES[status]

  return (
    <Card
      padding="md"
      className="profile-credential-card"
    >
      <div className="profile-credential-heading">
        <ShieldCheck
          size={24}
          aria-hidden="true"
        />

        <h2>Corroboration Credential</h2>

        <span
          className={
            `profile-credential-status profile-credential--${credential.tone}`
          }
        >
          {credential.label}
        </span>
      </div>

      <p>
        {credential.description}
        {' '}
        Credential status is read-only.
      </p>
    </Card>
  )
}

// 9. Edit Profile popup

function EditProfileDialog({
  fullName,
  email,
  preview,
  onSave,
  onClose,
}: {
  readonly fullName: string
  readonly email: string
  readonly preview: boolean

  readonly onSave:
    (name: string) => void | Promise<void>

  readonly onClose: () => void
}) {
  const [name, setName] =
    useState(fullName)

  const [error, setError] =
    useState<string | null>(null)

  const savingRef = useRef(false)
  const [saving, setSaving] = useState(false)

  async function submit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault()

    if (savingRef.current) return

    const validation =
      validateProfileName(name)

    setError(validation)

    if (validation) {
      return
    }

    savingRef.current = true
    setSaving(true)

    try {
      await onSave(name.trim())
    } catch {
      setError(
        'Unable to confirm the profile update. Check your account details before retrying.',
      )
    } finally {
      savingRef.current = false
      setSaving(false)
    }
  }

  return (
    <div className="profile-dialog-host profile-edit-dialog">
      <Dialog
        open
        title="Edit Profile"
        onClose={() => {
          if (!savingRef.current) onClose()
        }}
        actions={
          <>
            <Button
              variant="secondary"
              onClick={onClose}
              disabled={saving}
            >
              Cancel
            </Button>

            <Button
              type="submit"
              form="profile-edit-form"
              disabled={saving}
            >
              {saving ? 'Saving...' : 'Save Changes'}
            </Button>
          </>
        }
      >
        <form
          id="profile-edit-form"
          className="profile-dialog-form"
          onSubmit={submit}
          noValidate
        >
          <Input
            label="Full name"
            value={name}
            autoComplete="name"
            disabled={saving}
            onChange={event => {
              setName(event.target.value)
              setError(null)
            }}
            {...(
              error
                ? { error }
                : {}
            )}
          />

          <Input
            label="Email address"
            type="email"
            value={email}
            readOnly
            description="Email cannot be changed here."
          />

          {preview && (
            <p className="profile-preview-help">
              Changes apply only to this
              development preview.
            </p>
          )}
        </form>
      </Dialog>
    </div>
  )
}

// 10. Change Password popup

function ChangePasswordDialog({
  preview,
  onComplete,
  onClose,
}: {
  readonly preview: boolean

  readonly onComplete: (values: PasswordValues) => void | Promise<void>
  readonly onClose: () => void
}) {
  const [values, setValues] =
    useState<PasswordValues>(
      EMPTY_PASSWORDS,
    )

  const [error, setError] =
    useState<string | null>(null)

  function change(
    field: keyof PasswordValues,
    value: string,
  ) {
    if (savingRef.current) return
    setValues(current => ({
      ...current,
      [field]: value,
    }))

    setError(null)
  }

  const savingRef = useRef(false)
  const [saving, setSaving] = useState(false)

  function close() {
    if (savingRef.current) return
    setValues(EMPTY_PASSWORDS)
    setError(null)

    onClose()
  }

  async function submit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault()

    if (savingRef.current) return

    const validation =
      validatePasswordForm(values)

    setError(validation)

    if (validation) {
      return
    }

    savingRef.current = true
    setSaving(true)

    try {
      await onComplete(values)
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : 'Unable to confirm the password change.',
      )
    } finally {
      setValues(EMPTY_PASSWORDS)
      savingRef.current = false
      setSaving(false)
    }
  }

  return (
    <div className="profile-dialog-host profile-password-dialog">
      <Dialog
        open
        title="Change Password"
        onClose={close}
        actions={
          <>
            <Button
              variant="secondary"
              onClick={close}
              disabled={saving}
            >
              Cancel
            </Button>

            <Button
              type="submit"
              form="profile-password-form"
              disabled={saving}
            >
              {saving ? 'Saving...' : 'Save Changes'}
            </Button>
          </>
        }
      >
        <form
          id="profile-password-form"
          className="profile-dialog-form"
          onSubmit={submit}
          noValidate
        >
          <PasswordField
            label="Current password"
            value={values.currentPassword}
            autoComplete="current-password"
            onChange={value =>
              change(
                'currentPassword',
                value,
              )
            }
          />

          <PasswordField
            label="New password"
            value={values.newPassword}
            autoComplete="new-password"
            onChange={value =>
              change(
                'newPassword',
                value,
              )
            }
          />

          <PasswordField
            label="Confirm new password"
            value={values.confirmPassword}
            autoComplete="new-password"
            onChange={value =>
              change(
                'confirmPassword',
                value,
              )
            }
          />

          <p className="profile-password-help">
            Use at least 15 characters for
            your new password.
          </p>

          {error && (
            <p
              className="profile-form-error"
              role="alert"
            >
              {error}
            </p>
          )}

          {preview && (
            <p className="profile-preview-help">
              Use example passwords only.
              No password will be transmitted
              or saved.
            </p>
          )}
        </form>
      </Dialog>
    </div>
  )
}

// 11. Log Out confirmation

function LogoutDialog({
  onClose,
  onConfirm,
}: {
  readonly onClose: () => void
  readonly onConfirm: () => void
}) {
  return (
    <div className="profile-dialog-host profile-logout-dialog">
      <Dialog
        open
        title="Log out?"
        description="Are you sure you want to log out of DeepProof on this device?"
        onClose={onClose}
        actions={
          <>
            <Button
              variant="secondary"
              onClick={onClose}
            >
              Cancel
            </Button>

            <Button
              variant="primary"
              onClick={onConfirm}
            >
              Log Out
            </Button>
          </>
        }
      >
        <p className="profile-logout-explanation">
          Your registered device and
          verification records will
          remain unchanged.
        </p>
      </Dialog>
    </div>
  )
}

// 12. Profile and Settings page

export function ProfilePage({
  presentation,
  initialDialog,
  preview = false,
  onPreviewLogout,
  onLogout,
  onUpdateProfile,
  onChangePassword,
}: ProfilePageProps) {
  const [fullName, setFullName] =
    useState(
      presentation?.fullName ??
        'Unavailable',
    )

  const [activeDialog, setActiveDialog] =
    useState<ProfileDialogType | null>(
      preview
        ? initialDialog ?? null
        : null,
    )

  const [feedback, setFeedback] =
    useState<string | null>(null)

  const [previewLoggedOut, setPreviewLoggedOut] =
    useState(false)

  const email =
    presentation?.email ??
      'Unavailable'

  const credentialStatus =
    presentation?.credentialStatus ??
      'UNAVAILABLE'

  const canEdit =
    presentation?.canEditProfile === true &&
    (preview || onUpdateProfile !== undefined)

  const canChangePassword =
    presentation?.canChangePassword === true &&
    (preview || onChangePassword !== undefined)

  function openDialog(
    dialog: ProfileDialogType,
  ) {
    setFeedback(null)
    setActiveDialog(dialog)
  }

  function closeDialog() {
    setActiveDialog(null)
  }

  async function saveProfile(name: string) {
    if (!preview) {
      if (!onUpdateProfile) {
        throw new Error('Profile updates are unavailable.')
      }

      await onUpdateProfile(name)
      setActiveDialog(null)
      setFeedback('Profile updated successfully.')
      return
    }

    setFullName(name)
    setActiveDialog(null)

    setFeedback(
      'Example profile updated locally. No account information has been changed.',
    )
  }

  async function completePasswordPreview(values: PasswordValues) {
    if (!preview) {
      if (!onChangePassword) {
        throw new Error('Password changes are unavailable.')
      }

      await onChangePassword(values)
      setActiveDialog(null)
      return
    }

    setActiveDialog(null)

    setFeedback(
      'Password form validation completed. No password was changed.',
    )
  }

  async function confirmLogout() {
    setActiveDialog(null)

    if (!preview) {
      if (!onLogout) {
        setFeedback('Logout is currently unavailable.')
        return
      }

      try {
        await onLogout()
      } catch {
        setFeedback('Logout could not be completed. Please retry.')
      }

      return
    }

    setPreviewLoggedOut(true)

    onPreviewLogout?.()
  }

  if (previewLoggedOut) {
    return (
      <section className="profile-page">
        {preview && (<div
          className="profile-background"
          aria-hidden="true"
        >
          <BackgroundWaves />
        </div>)}

        <Card className="profile-details-card">
          <h1>Preview session ended</h1>

          <p>
            No real authenticated session
            has been changed.
          </p>

          <Button
            onClick={() => {
              setPreviewLoggedOut(false)

              setFullName(
                presentation?.fullName ??
                  'Unavailable',
              )

              setFeedback(null)
            }}
          >
            Return to profile preview
          </Button>
        </Card>
      </section>
    )
  }

  return (
    <section
      className="profile-page"
      aria-labelledby="profile-page-heading"
    >
      {preview && (<div
        className="profile-background"
        aria-hidden="true"
      >
        <BackgroundWaves />
      </div>)}

      {/* 13. Page heading */}

      <div className="profile-page-heading">
        <h1 id="profile-page-heading">
          Profile and Settings
        </h1>

        <p>
          Manage your personal information,
          password and verification settings.
        </p>
      </div>

      {/* 14. Local interaction feedback */}

      {feedback && (
        <p
          className="profile-feedback"
          role="status"
        >
          {feedback}
        </p>
      )}

      {/* 15. Profile details */}

      <Card
        padding="md"
        className="profile-details-card"
      >
        <div className="profile-details-heading">
          <h2>Profile Details</h2>

          <Button
            variant="secondary"
            className="profile-edit-button"
            disabled={!canEdit}
            onClick={() =>
              openDialog('edit')
            }
          >
            Edit Profile
          </Button>
        </div>

        <dl className="profile-information">
          <div>
            <dt>Full name</dt>

            <dd>{preview ? fullName : presentation?.fullName ?? 'Unavailable'}</dd>
          </div>

          <div>
            <dt>Email address</dt>

            <dd>{email}</dd>
          </div>
        </dl>

        {!canEdit && (
          <p className="profile-restriction">
            Profile editing is unavailable.
          </p>
        )}
      </Card>

      {/* 16. Password management */}

      <Card
        padding="md"
        className="profile-password-card"
      >
        <div>
          <h2>Password Management</h2>

          <p>
            Keep your account secure by
            managing your password.
          </p>
        </div>

        <Button
          variant="secondary"
          className="profile-manage-password"
          disabled={!canChangePassword}
          onClick={() =>
            openDialog('password')
          }
        >
          Change Password
        </Button>

        {!canChangePassword && (
          <p className="profile-restriction">
            Password changes are unavailable.
          </p>
        )}
      </Card>

      {/* 17. Quick access */}

      <div className="profile-shortcut-grid">
        <ProfileShortcut
          title="Registered Devices"
          description="View and manage your registered devices."
          to={ROUTES.CIRCLE_DEVICES}
          icon={<Smartphone size={20} />}
        />

        <ProfileShortcut
          title="Trusted Circle"
          description="View your trusted circle and membership."
          to={ROUTES.CIRCLE_MEMBERS}
          icon={<UsersRound size={20} />}
        />

        <ProfileShortcut
          title="Verification Rules"
          description="View the rules used during verification."
          to={ROUTES.CIRCLE_RULES}
          icon={<Settings size={20} />}
        />
      </div>

      {/* 18. Read-only credential status */}

      <ProfileCredentialCard
        status={credentialStatus}
      />

      {/* 19. Logout */}

      <div className="profile-logout-row">
        <p>
          Log out of DeepProof on this
          device. Your verification
          records will remain unchanged.
        </p>

        <Button
          variant="secondary"
          className="profile-logout-button"
          onClick={() =>
            openDialog('logout')
          }
        >
          Log Out
        </Button>
      </div>

      {/* 20. Profile popups */}

      {activeDialog === 'edit' &&
        canEdit && (
          <EditProfileDialog
            fullName={preview ? fullName : presentation?.fullName ?? 'Unavailable'}
            email={email}
            preview={preview}
            onSave={saveProfile}
            onClose={closeDialog}
          />
        )}

      {activeDialog === 'password' &&
        canChangePassword && (
          <ChangePasswordDialog
            preview={preview}
            onComplete={
              completePasswordPreview
            }
            onClose={closeDialog}
          />
        )}

      {activeDialog === 'logout' && (
        <LogoutDialog
          onClose={closeDialog}
          onConfirm={confirmLogout}
        />
      )}
    </section>
  )
}