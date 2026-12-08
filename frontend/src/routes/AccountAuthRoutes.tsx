import { useMemo } from 'react'
import { useNavigate } from 'react-router'

import { useAuth } from '../hooks/useAuth'

import { AccountLoginPage } from '../pages/AccountLoginPage'
import { AccountSignUpPage } from '../pages/AccountSignUpPage'

import { createAccountRegistrationService } from '../services/accountRegistrationApi'

import { ROUTES } from './paths'

export function AccountLoginRoute() {
  const navigate = useNavigate()
  const { loginAccount } = useAuth()

  return (
    <AccountLoginPage
      onAuthenticate={loginAccount}
      onSignUp={() => navigate(ROUTES.SIGNUP)}
      onDemoLogin={
        import.meta.env.DEV
          ? () => navigate('/demo/login')
          : undefined
      }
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
