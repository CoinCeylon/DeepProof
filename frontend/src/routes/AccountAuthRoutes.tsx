import { useMemo } from 'react'
import { useNavigate } from 'react-router'

import { useAuth } from '../hooks/useAuth'

import { AccountLoginPage } from '../pages/AccountLoginPage'
import { AccountSignUpPage } from '../pages/AccountSignUpPage'

import { createAccountRegistrationService } from '../services/accountRegistrationApi'

import { ROUTES } from './paths'

import { useLocation } from 'react-router'
import { useState } from 'react'

export function AccountLoginRoute() {
  const navigate = useNavigate()
  const { loginAccount } = useAuth()
  const location = useLocation()

  const [dismissedReport, setDismissedReport] =
    useState<string | null>(null)

  const deviceReported =
    location.state?.deviceReported === true &&
    dismissedReport !== location.key

  if (deviceReported) {
    return (
      <main className="account-device-reported">
        <section
          role="status"
          aria-labelledby="device-reported-title"
        >
          <h1 id="device-reported-title">
            Device Reported
          </h1>

          <p>
            The device has been reported as compromised.
            Your previous session has ended.
          </p>

          <p>
            Previously accepted verification evidence
            remains preserved.
          </p>

          <p>
            Sign in again using a secure device.
          </p>

          <button
            type="button"
            onClick={() => {
              setDismissedReport(location.key)

              navigate(ROUTES.LOGIN, {
                replace: true,
                state: null,
              })
            }}
          >
            Continue to Login
          </button>
        </section>
      </main>
    )
  }

  return (
    <AccountLoginPage
      onAuthenticate={loginAccount}
      onSignUp={() => navigate(ROUTES.SIGNUP)}

    />
  )
}

export function AccountSignUpRoute() {
  const navigate = useNavigate()
  const { apiClient } = useAuth()

  const registrationService = useMemo(
    () => createAccountRegistrationService(apiClient),
    [apiClient],
  )

  return (
    <AccountSignUpPage
      registrationService={registrationService}
      onLogin={() => navigate(ROUTES.LOGIN)}
    />
  )
}
