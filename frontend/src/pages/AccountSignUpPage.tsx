import { CircleCheck, Eye, EyeOff } from 'lucide-react'

import {
  useEffect,
  useRef,
  useState,
} from 'react'

import type { FormEvent } from 'react'

import { ApiError } from '../services/apiClient'

import type {
  AccountRegistrationInput,
  AccountRegistrationService,
} from '../services/accountRegistrationApi'

import {
  BrandLogo,
} from '../components/common/BrandLogo'

import {
  DashboardBackgroundWaves,
} from '../components/layout/DashboardBackgroundWaves'

import '../styles/dashboard.css'
import './accountOnboarding.css'

interface AccountSignUpPageProps {
  registrationService: AccountRegistrationService
  onLogin: () => void
}

const INITIAL_FORM: AccountRegistrationInput = {
  fullName: '',
  email: '',
  password: '',
  confirmPassword: '',
}

function registrationError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.info.status === 429) {
      return 'Too many attempts. Please try again later.'
    }

    if (
      error.info.status === 0 ||
      error.info.status >= 500
    ) {
      return 'Unable to confirm account creation. Check your connection or try logging in.'
    }
  }

  return 'Unable to create your account. Please check your details or try logging in.'
}

export function AccountSignUpPage({
  registrationService,
  onLogin,
}: AccountSignUpPageProps) {
  const [form, setForm] =
    useState<AccountRegistrationInput>(
      INITIAL_FORM,
    )

  const [passwordVisible, setPasswordVisible] =
    useState(false)

  const [
    confirmationVisible,
    setConfirmationVisible,
  ] = useState(false)

  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [created, setCreated] = useState(false)

  const operation =
    useRef<AbortController | null>(null)

  const dialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    return () => operation.current?.abort()
  }, [])

  useEffect(() => {
    const element = dialog.current

    if (created && element && !element.open) {
      element.showModal()
    }
  }, [created])

  function updateField(
    field: keyof AccountRegistrationInput,
    value: string,
  ) {
    setForm(previous => ({
      ...previous,
      [field]: value,
    }))

    setError('')
  }

  async function submit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault()

    if (operation.current || created) {
      return
    }

    setError('')

    if (!form.fullName.trim()) {
      setError('Please enter your full name.')
      return
    }

    if (
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(
        form.email.trim(),
      )
    ) {
      setError(
        'Please enter a valid email address.',
      )
      return
    }

    if (Array.from(form.password).length < 15) {
      setError(
        'Your password must contain at least 15 characters.',
      )
      return
    }

    if (
      form.password !== form.confirmPassword
    ) {
      setError('Your passwords do not match.')
      return
    }

    const controller = new AbortController()

    operation.current = controller
    setPending(true)

    try {
      await registrationService.register(
        form,
        controller.signal,
      )

      if (!controller.signal.aborted) {
        setForm(INITIAL_FORM)
        setPasswordVisible(false)
        setConfirmationVisible(false)
        setCreated(true)
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(registrationError(failure))
      }
    } finally {
      if (operation.current === controller) {
        operation.current = null
      }

      if (!controller.signal.aborted) {
        setPending(false)
      }
    }
  }

  return (
    <main className="dp-dashboard-theme account-onboarding-page">
      <DashboardBackgroundWaves />
      <section
        className="account-onboarding-card"
        aria-labelledby="signup-heading"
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

        <h1 id="signup-heading">
          Create your account
        </h1>

        <p>
          Get started with your trusted circle.
        </p>

        <form
          className="account-onboarding-form"
          onSubmit={submit}
          noValidate
        >
          <label htmlFor="signup-name">
            Full name
          </label>

          <input
            id="signup-name"
            name="fullName"
            autoComplete="name"
            value={form.fullName}
            maxLength={120}
            required
            disabled={pending || created}
            onChange={event =>
              updateField(
                'fullName',
                event.target.value,
              )
            }
          />

          <label htmlFor="signup-email">
            Email address
          </label>

          <input
            id="signup-email"
            name="email"
            type="email"
            autoComplete="email"
            value={form.email}
            maxLength={254}
            required
            disabled={pending || created}
            onChange={event =>
              updateField(
                'email',
                event.target.value,
              )
            }
          />

          <label htmlFor="signup-password">
            Password
          </label>

          <div className="account-password-field">
            <input
              id="signup-password"
              name="password"
              type={
                passwordVisible
                  ? 'text'
                  : 'password'
              }
              autoComplete="new-password"
              aria-describedby="signup-password-help"
              value={form.password}
              maxLength={256}
              required
              disabled={pending || created}
              onChange={event =>
                updateField(
                  'password',
                  event.target.value,
                )
              }
            />

            <button
              type="button"
              className="account-password-toggle"
              aria-label={
                passwordVisible
                  ? 'Hide password'
                  : 'Show password'
              }
              disabled={pending || created}
              onClick={() =>
                setPasswordVisible(
                  visible => !visible,
                )
              }
            >
              {passwordVisible ? <EyeOff size={20} aria-hidden="true" /> : <Eye size={20} aria-hidden="true" />}
            </button>
          </div>

          <small id="signup-password-help">
            Minimum 15 characters.
          </small>

          <label htmlFor="signup-confirm-password">
            Confirm password
          </label>

          <div className="account-password-field">
            <input
              id="signup-confirm-password"
              name="confirmPassword"
              type={
                confirmationVisible
                  ? 'text'
                  : 'password'
              }
              autoComplete="new-password"
              value={form.confirmPassword}
              maxLength={256}
              required
              disabled={pending || created}
              onChange={event =>
                updateField(
                  'confirmPassword',
                  event.target.value,
                )
              }
            />

            <button
              type="button"
              className="account-password-toggle"
              aria-label={
                confirmationVisible
                  ? 'Hide confirmation password'
                  : 'Show confirmation password'
              }
              disabled={pending || created}
              onClick={() =>
                setConfirmationVisible(
                  visible => !visible,
                )
              }
            >
              {confirmationVisible ? <EyeOff size={20} aria-hidden="true" /> : <Eye size={20} aria-hidden="true" />}
            </button>
          </div>

          {error && (
            <p
              className="account-onboarding-error"
              role="alert"
            >
              {error}
            </p>
          )}

          <button
            className="account-onboarding-primary"
            type="submit"
            disabled={pending || created}
          >
            {
              pending
                ? 'Creating account...'
                : 'Create Account'
            }
          </button>
        </form>

        <p className="account-onboarding-footer">
          Already have an account?{' '}
          <button
            type="button"
            className="account-onboarding-link"
            disabled={pending}
            onClick={onLogin}
          >
            Log In
          </button>
        </p>
      </section>

      {created && (
        <dialog
          ref={dialog}
          className="account-onboarding-dialog"
          aria-labelledby="account-created-heading"
          onCancel={event =>
            event.preventDefault()
          }
        >
          <div
            className="account-success-icon"
            aria-hidden="true"
          >
            <CircleCheck
              size={44}
              style={{
                color: 'var(--dp-success-border)',
              }}
            />
          </div>

          <h2 id="account-created-heading">
            Account Created Successfully
          </h2>

          <p>
            Your account has been created
            successfully.
          </p>

          <p>
            Log in to continue with device
            registration and trusted circle
            onboarding.
          </p>

          <button
            type="button"
            className="account-onboarding-primary"
            onClick={() => {
              dialog.current?.close()
              onLogin()
            }}
          >
            Continue to Log In
          </button>
        </dialog>
      )}
    </main>
  )
}
