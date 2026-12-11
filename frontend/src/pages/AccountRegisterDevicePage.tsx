import { CircleCheck } from 'lucide-react'

import {
  useEffect,
  useRef,
  useState,
} from 'react'

import type { FormEvent } from 'react'

import type {
  AccountDeviceType,
} from '../types/accountFoundation'

import { ApiError } from '../services/apiClient'

import {
  BrandLogo,
} from '../components/common/BrandLogo'

import {
  DashboardBackgroundWaves,
} from '../components/layout/DashboardBackgroundWaves'

import '../styles/dashboard.css'
import './accountOnboarding.css'

export interface DeviceRegistrationInput {
  deviceName: string
  deviceType: AccountDeviceType
}

export interface AccountRegisterDevicePageProps {
  onRegister: (
    input: DeviceRegistrationInput,
    signal: AbortSignal,
  ) => Promise<void>

  onContinue: () => void
}

const DEVICE_OPTIONS: ReadonlyArray<{
  value: AccountDeviceType
  label: string
}> = [
  { value: 'mobile', label: 'Mobile phone' },
  { value: 'tablet', label: 'Tablet' },
  { value: 'desktop', label: 'Desktop computer' },
  { value: 'laptop', label: 'Laptop' },
  { value: 'other', label: 'Other device' },
]

function registrationError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.info.status === 401) {
      return 'Your session is no longer available. Please log in again.'
    }

    if (error.info.status === 403) {
      return 'This session cannot register a device.'
    }

    if (error.info.status === 409) {
      return 'Device registration information has changed. Refresh your onboarding status before continuing.'
    }

    if (error.info.status >= 500) {
      return 'Unable to confirm device registration. Refresh your onboarding status before trying again.'
    }
  }

  return 'Unable to register this device. Check your onboarding status before trying again.'
}

export function AccountRegisterDevicePage({
  onRegister,
  onContinue,
}: AccountRegisterDevicePageProps) {
  const [deviceName, setDeviceName] = useState('')

  const [deviceType, setDeviceType] =
    useState<AccountDeviceType | ''>('')

  const [pending, setPending] = useState(false)
  const [registered, setRegistered] = useState(false)
  const [uncertain, setUncertain] = useState(false)
  const [error, setError] = useState('')

  const operation =
    useRef<AbortController | null>(null)

  const dialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    return () => operation.current?.abort()
  }, [])

  useEffect(() => {
    const element = dialog.current

    if (
      registered &&
      element &&
      !element.open
    ) {
      element.showModal()
    }
  }, [registered])

  const locked =
    pending || registered || uncertain

  async function submit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault()

    if (
      operation.current ||
      registered ||
      uncertain
    ) {
      return
    }

    setError('')

    const name = deviceName.trim()

    if (
      name.length === 0 ||
      Array.from(name).length > 100
    ) {
      setError(
        'Please enter a device name of 1 to 100 characters.',
      )
      return
    }

    if (
      deviceType === '' ||
      !DEVICE_OPTIONS.some(
        option => option.value === deviceType,
      )
    ) {
      setError('Please select a device type.')
      return
    }

    const controller = new AbortController()

    operation.current = controller
    setPending(true)

    try {
      await onRegister(
        {
          deviceName: name,
          deviceType,
        },
        controller.signal,
      )

      if (!controller.signal.aborted) {
        setRegistered(true)
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(registrationError(failure))

        // A failed response does not establish
        // whether registration was committed.
        // Reconcile authoritative status before retry.
        setUncertain(true)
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
        aria-labelledby="device-registration-heading"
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

        <p className="account-onboarding-step">Step 1 of 3 - Device registration</p>
        <h1 id="device-registration-heading">
          Register your device
        </h1>

        <p>
          Register a device before continuing
          to your trusted circle.
        </p>

        <form
          className="account-onboarding-form"
          onSubmit={submit}
          noValidate
        >
          <label htmlFor="registration-device-name">
            Device name
          </label>

          <input
            id="registration-device-name"
            name="deviceName"
            value={deviceName}
            placeholder="e.g. My laptop"
            maxLength={100}
            required
            disabled={locked}
            onChange={event => {
              setDeviceName(event.target.value)
              setError('')
            }}
          />

          <label htmlFor="registration-device-type">
            Device type
          </label>

          <select
            id="registration-device-type"
            name="deviceType"
            value={deviceType}
            required
            disabled={locked}
            onChange={event => {
              const selected = DEVICE_OPTIONS.find(
                option =>
                  option.value === event.target.value,
              )

              setDeviceType(selected?.value ?? '')
              setError('')
            }}
          >
            <option value="" disabled hidden>
              Select device type
            </option>

            {DEVICE_OPTIONS.map(option => (
              <option
                key={option.value}
                value={option.value}
              >
                {option.label}
              </option>
            ))}
          </select>

          <p className="account-onboarding-notice">
            Device registration does not
            automatically establish circle trust.
          </p>

          {error && (
            <p
              className="account-onboarding-error"
              role="alert"
            >
              {error}
            </p>
          )}

          <button
            type="submit"
            className="account-onboarding-primary"
            disabled={locked}
          >
            {pending
              ? 'Registering device...'
              : 'Register Device'}
          </button>

          {uncertain && (
            <button
              type="button"
              className="account-onboarding-primary"
              onClick={onContinue}
            >
              Check onboarding status
            </button>
          )}
        </form>
      </section>

      {registered && (
        <dialog
          ref={dialog}
          className="account-onboarding-dialog"
          aria-labelledby="device-success-heading"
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

          <h2 id="device-success-heading">
            Device Registration Success
          </h2>

          <p>
            Device registered successfully.
            Circle trust is not yet approved.
          </p>

          <button
            type="button"
            className="account-onboarding-primary"
            onClick={() => {
              dialog.current?.close()
              onContinue()
            }}
          >
            Continue to Trusted Circle
          </button>
        </dialog>
      )}
    </main>
  )
}
