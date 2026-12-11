import { Eye, EyeOff } from 'lucide-react'
import {
  useEffect,
  useRef,
  useState,
} from 'react'

import type { FormEvent } from 'react'

import { ApiError } from '../services/apiClient'

import {
  BrandLogo,
} from '../components/common/BrandLogo'

import {
  DashboardBackgroundWaves,
} from '../components/layout/DashboardBackgroundWaves'

import '../styles/dashboard.css'
import './accountOnboarding.css'

export interface AccountLoginInput {
  email: string
  password: string
}

export interface AccountLoginPageProps {
  onAuthenticate: (
    input: AccountLoginInput,
    signal: AbortSignal,
  ) => Promise<void>

  onSignUp: () => void
  onDemoLogin?: (() => void) | undefined
}

function loginError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.info.status === 401) {
      return 'Incorrect email address or password.'
    }

    if (error.info.status === 403) {
      return 'This account or device cannot currently be used for verification.'
    }

    if (error.info.status === 429) {
      return 'Too many attempts. Please try again later.'
    }
  }

  return 'Unable to log in. Please check your connection and try again.'
}

export function AccountLoginPage({
  onAuthenticate,
  onSignUp,
  onDemoLogin,
}: AccountLoginPageProps) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [visible, setVisible] = useState(false)
  const [pending, setPending] = useState(false)
  const [completed, setCompleted] = useState(false)
  const [error, setError] = useState('')

  const operation =
    useRef<AbortController | null>(null)

  useEffect(() => {
    return () => operation.current?.abort()
  }, [])

  const locked = pending || completed

  async function submit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault()

    if (operation.current || completed) {
      return
    }

    setError('')

    const normalizedEmail =
      email.trim().toLowerCase()

    if (
      normalizedEmail.length > 254 ||
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(
        normalizedEmail,
      )
    ) {
      setError('Please enter a valid email address.')
      return
    }

    if (!password) {
      setError('Please enter your password.')
      return
    }

    const controller = new AbortController()

    operation.current = controller
    setPending(true)

    try {
      await onAuthenticate(
        {
          email: normalizedEmail,
          password,
        },
        controller.signal,
      )

      if (!controller.signal.aborted) {
        setPassword('')
        setVisible(false)
        setCompleted(true)
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(loginError(failure))
        setPassword('')
        setVisible(false)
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
        aria-labelledby="login-heading"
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

        <h1 id="login-heading">
          Welcome back
        </h1>

        <p>Log in to your DeepProof account.</p>

        <form
          className="account-onboarding-form"
          onSubmit={submit}
          noValidate
        >
          <label htmlFor="login-email">
            Email address
          </label>

          <input
            id="login-email"
            name="email"
            type="email"
            autoComplete="username"
            maxLength={254}
            required
            disabled={locked}
            value={email}
            onChange={event => {
              setEmail(event.target.value)
              setError('')
            }}
          />

          <label htmlFor="login-password">
            Password
          </label>

          <div className="account-password-field">
            <input
              id="login-password"
              name="password"
              type={visible ? 'text' : 'password'}
              autoComplete="current-password"
              maxLength={256}
              required
              disabled={locked}
              value={password}
              onChange={event => {
                setPassword(event.target.value)
                setError('')
              }}
            />

            <button
              type="button"
              className="account-password-toggle"
              aria-label={
                visible
                  ? 'Hide password'
                  : 'Show password'
              }
              disabled={locked}
              onClick={() =>
                setVisible(previous => !previous)
              }
            >
              {visible ? <EyeOff size={20} aria-hidden="true" /> : <Eye size={20} aria-hidden="true" />}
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

          {completed && (
            <p role="status">
              Logged in successfully.
            </p>
          )}

          <button
            type="submit"
            className="account-onboarding-primary"
            disabled={locked}
          >
            {pending
              ? 'Logging in...'
              : completed
                ? 'Logged in'
                : 'Log In'}
          </button>
        </form>

        <p className="account-onboarding-footer">
          Don't have an account?{' '}
          <button
            type="button"
            className="account-onboarding-link"
            disabled={locked}
            onClick={onSignUp}
          >
            Sign Up
          </button>
        </p>

        {onDemoLogin && (
          <button
            type="button"
            className="account-onboarding-link"
            disabled={locked}
            onClick={onDemoLogin}
          >
            Open Demo Login
          </button>
        )}
      </section>
    </main>
  )
}
