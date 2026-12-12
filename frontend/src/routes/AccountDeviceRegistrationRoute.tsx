import { useNavigate } from 'react-router'

import { useAuth } from '../hooks/useAuth'

import {
  AccountRegisterDevicePage,
} from '../pages/AccountRegisterDevicePage'

import { ROUTES } from './paths'

export function AccountDeviceRegistrationRoute() {
  const navigate = useNavigate()

  const {
    registerAccountDevice,
  } = useAuth()

  return (
    <AccountRegisterDevicePage
      onRegister={async (input, signal) => {
        await registerAccountDevice(input, signal)
      }}
      onContinue={() => {
        navigate(
          ROUTES.ONBOARDING_STATUS,
          { replace: true },
        )
      }}
    />
  )
}
