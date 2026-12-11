import {
  useEffect,
  useRef,
  useState,
} from 'react'

import type {
  FormEvent,
  ReactNode,
} from 'react'

import {
  Users,
  UserPlus,
} from 'lucide-react'

import {
  BrandLogo,
} from '../components/common/BrandLogo'

import {
  DashboardBackgroundWaves,
} from '../components/layout/DashboardBackgroundWaves'

import { Button } from '../components/ui/Button'

import type {
  AccountFoundationService,
} from '../services/accountFoundationApi'

import type {
  CreateCircleResponse,
  AcceptInvitationResponse,
} from '../types/accountFoundation'

import { ApiError } from '../services/apiClient'

import '../styles/dashboard.css'
import './accountOnboarding.css'

interface CircleFormLayoutProps {
  title: string
  description: string
  headingId: string
  icon: ReactNode
  children: ReactNode
}

function CircleFormLayout({
  title,
  description,
  headingId,
  icon,
  children,
}: CircleFormLayoutProps) {
  return (
    <main className="dp-dashboard-theme account-onboarding-page">
      <DashboardBackgroundWaves />

      <section
        className="account-onboarding-card"
        aria-labelledby={headingId}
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

        <div className="account-circle-form-icon">
          {icon}
        </div>

        <p className="account-onboarding-step">Step 2 of 3 - One active circle</p>
        <h1 id={headingId}>
          {title}
        </h1>

        <p>{description}</p>

        {children}
      </section>
    </main>
  )
}

function circleError(
  failure: unknown,
): string {
  if (failure instanceof ApiError) {
    const status = failure.info.status

    if (status === 401) {
      return 'Your session is no longer available. Please log in again.'
    }

    if (status === 403) {
      return 'This action is not permitted for your current account.'
    }

    if (status === 409) {
      return 'Your circle or onboarding information has changed. Check your current status.'
    }

    if (status === 429) {
      return 'Too many attempts. Please try again later.'
    }
  }

  return 'Unable to confirm this operation. Check your onboarding status before trying again.'
}

function useCircleOperation() {
  const operation =
    useRef<AbortController | null>(null)

  const [pending, setPending] =
    useState(false)

  const [uncertain, setUncertain] =
    useState(false)

  const [completed, setCompleted] =
    useState(false)

  const [error, setError] =
    useState('')

  useEffect(() => {
    return () => operation.current?.abort()
  }, [])

  async function run<T>(
    execute: (signal: AbortSignal) => Promise<T>,
    onSuccess: (result: T) => void,
  ) {
    if (
      operation.current ||
      uncertain ||
      completed
    ) {
      return
    }

    const controller = new AbortController()

    operation.current = controller

    setPending(true)
    setError('')

    try {
      const result = await execute(
        controller.signal,
      )

      if (!controller.signal.aborted) {
        setCompleted(true)
        onSuccess(result)
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(circleError(failure))

        // Reconcile authoritative status
        // before another mutation.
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

  return {
    pending,
    uncertain,
    completed,
    error,
    setError,
    run,
    locked: pending || uncertain || completed,
  }
}

export interface AccountCreateCirclePageProps {
  service: Pick<
    AccountFoundationService,
    'createCircle'
  >

  canCreateCircle: boolean

  onCreated: (
    result: CreateCircleResponse,
  ) => void

  onBack: () => void
  onCheckStatus: () => void
}

export function AccountCreateCirclePage({
  service,
  canCreateCircle,
  onCreated,
  onBack,
  onCheckStatus,
}: AccountCreateCirclePageProps) {
  const [circleName, setCircleName] =
    useState('')

  const [description, setDescription] =
    useState('')

  const action = useCircleOperation()

  const locked =
    action.locked || !canCreateCircle

  async function submit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault()

    if (locked) {
      return
    }

    action.setError('')

    const name = circleName.trim()

    if (
      !name ||
      Array.from(name).length > 100
    ) {
      action.setError(
        'Enter a circle name of 1 to 100 characters.',
      )
      return
    }

    if (
      Array.from(description.trim()).length > 500
    ) {
      action.setError(
        'Description cannot exceed 500 characters.',
      )
      return
    }

    await action.run(
      signal => service.createCircle(
        {
          circleName: name,
          description:
            description.trim() || null,
        },
        signal,
      ),
      onCreated,
    )
  }

  return (
    <CircleFormLayout
      title="Create a Trusted Circle"
      description="Create a circle for the people you trust."
      headingId="create-circle-heading"
      icon={<Users size={32} aria-hidden="true" />}
    >
      <form
        className="account-onboarding-form"
        onSubmit={submit}
        noValidate
      >
        <label htmlFor="new-circle-name">
          Circle name
        </label>

        <input
          id="new-circle-name"
          name="circleName"
          placeholder="e.g. My Family"
          maxLength={100}
          value={circleName}
          disabled={locked}
          required
          onChange={event => {
            setCircleName(event.target.value)
            action.setError('')
          }}
        />

        <label htmlFor="new-circle-description">
          Description (optional)
        </label>

        <textarea
          id="new-circle-description"
          name="description"
          placeholder="Describe your trusted circle"
          maxLength={500}
          value={description}
          disabled={locked}
          onChange={event => {
            setDescription(event.target.value)
            action.setError('')
          }}
        />

        <small>
          {description.length}/500 characters
        </small>

        <p className="account-onboarding-notice">
          As the circle creator, you will manage membership and device approvals. Device trust and verification credentials are evaluated separately from circle membership.
        </p>

        {!canCreateCircle && (
          <p role="status">
            Circle creation is not currently
            available for this account.
          </p>
        )}

        {action.error && (
          <p
            className="account-onboarding-error"
            role="alert"
          >
            {action.error}
          </p>
        )}

        <Button
          type="submit"
          variant="primary"
          disabled={locked}
        >
          {action.pending
            ? 'Creating circle...'
            : 'Create Circle'}
        </Button>

        {(action.uncertain || !canCreateCircle) && (
          <Button
            type="button"
            variant="secondary"
            onClick={onCheckStatus}
          >
            Check onboarding status
          </Button>
        )}

        <Button
          type="button"
          variant="ghost"
          disabled={action.locked}
          onClick={onBack}
        >
          Back
        </Button>
      </form>
    </CircleFormLayout>
  )
}

export interface AccountJoinCirclePageProps {
  service: Pick<
    AccountFoundationService,
    'acceptInvitation'
  >

  canJoinCircle: boolean

  onJoined: (
    result: AcceptInvitationResponse,
  ) => void

  onBack: () => void
  onCheckStatus: () => void
}

export function AccountJoinCirclePage({
  service,
  canJoinCircle,
  onJoined,
  onBack,
  onCheckStatus,
}: AccountJoinCirclePageProps) {
  const [invitationCode, setInvitationCode] =
    useState('')

  const action = useCircleOperation()

  const locked =
    action.locked || !canJoinCircle

  async function submit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault()

    if (locked) {
      return
    }

    action.setError('')

    const code = invitationCode.trim()

    if (!/^[A-Za-z0-9_-]{43}$/.test(code)) {
      action.setError(
        'Enter a valid circle invitation code.',
      )
      return
    }

    await action.run(
      signal => service.acceptInvitation(
        code,
        signal,
      ),
      result => {
        setInvitationCode('')
        onJoined(result)
      },
    )
  }

  return (
    <CircleFormLayout
      title="Join a Trusted Circle"
      description="Use an invitation from your circle administrator."
      headingId="join-circle-heading"
      icon={<UserPlus size={32} aria-hidden="true" />}
    >
      <form
        className="account-onboarding-form"
        onSubmit={submit}
        noValidate
      >
        <label htmlFor="join-circle-code">
          Invitation code
        </label>

        <input
          id="join-circle-code"
          name="invitationCode"
          placeholder="Enter invitation code"
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          value={invitationCode}
          disabled={locked}
          required
          onChange={event => {
            setInvitationCode(event.target.value)
            action.setError('')
          }}
        />

        <p className="account-onboarding-notice">
          Invitations are single-use and expire
          after 24 hours. Your membership
          requires administrator approval.
        </p>

        <p className="account-onboarding-notice">
          Joining a circle does not automatically
          grant verification access.
        </p>

        {!canJoinCircle && (
          <p role="status">
            Joining a circle is not currently
            available for this account.
          </p>
        )}

        {action.error && (
          <p
            className="account-onboarding-error"
            role="alert"
          >
            {action.error}
          </p>
        )}

        <Button
          type="submit"
          variant="primary"
          disabled={locked}
        >
          {action.pending
            ? 'Submitting request...'
            : 'Validate & Request to Join'}
        </Button>

        {(action.uncertain || !canJoinCircle) && (
          <Button
            type="button"
            variant="secondary"
            onClick={onCheckStatus}
          >
            Check onboarding status
          </Button>
        )}

        <Button
          type="button"
          variant="ghost"
          disabled={action.locked}
          onClick={onBack}
        >
          Back
        </Button>
      </form>
    </CircleFormLayout>
  )
}
