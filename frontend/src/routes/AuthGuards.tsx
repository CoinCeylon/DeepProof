/**
 * DeepProof - Authentication Route Guards
 *
 * Controls frontend navigation using the existing
 * authoritative authentication context.
 *
 * Protected component state is isolated between
 * authenticated session scopes.
 *
 * Frontend route guards do not replace backend
 * authentication or resource-level authorisation.
 */

import { Navigate, Outlet } from 'react-router'

import { useAuth } from '../hooks/useAuth'

import { ROUTES } from './paths'

import { HomePage } from '../pages/HomePage'

// 1. Authentication transition component

interface AuthTransitionProps {
  readonly status: 'switching' | 'signing-out'
}

export function AuthTransition({
  status,
}: AuthTransitionProps) {
  const message =
    status === 'switching'
      ? 'Establishing your session...'
      : 'Signing out...'

  return (
    <main
      aria-label="Authentication transition"
      aria-busy="true"
    >
      <section role="status" aria-live="polite">
        <h1>DeepProof</h1>

        <p>{message}</p>
      </section>
    </main>
  )
}

// 2. Protected route guard

export function ProtectedRoute() {
  const {
    status,
    isAuthenticated,
    identity,
    sessionVersion,
    sessionSignal,
  } = useAuth()

  // Hide protected content during session transitions.

  if (
    status === 'switching' ||
    status === 'signing-out'
  ) {
    return <AuthTransition status={status} />
  }

  // Fail closed when authentication is unavailable.

  if (
    status !== 'authenticated' ||
    !isAuthenticated ||
    identity === null ||
    sessionSignal.aborted
  ) {
    return (
      <Navigate
        to={ROUTES.LOGIN}
        replace
      />
    )
  }

  // Reset the protected component hierarchy whenever
  // the authenticated session scope changes.
  //
  // The session version is used instead of the user ID
  // because the same user may establish a new session
  // or select a different registered device.

  return <Outlet key={sessionVersion} />
}

// 3. Public-only route guard

export function PublicOnlyRoute() {
  const {
    status,
    isAuthenticated,
    identity,
    sessionSignal,
  } = useAuth()

  // Do not expose protected content during transitions.

  if (
    status === 'switching' ||
    status === 'signing-out'
  ) {
    return <AuthTransition status={status} />
  }

  // Authenticated users do not need the login page.

  if (
    status === 'authenticated' &&
    isAuthenticated &&
    identity !== null &&
    !sessionSignal.aborted
  ) {
    return (
      <Navigate
        to={ROUTES.DASHBOARD}
        replace
      />
    )
  }

  // Display the public authentication page.

  return <Outlet />
}

// 4. Initial application redirect

export function RootRedirect() {
  const {
    status,
    isAuthenticated,
    identity,
    sessionSignal,
  } = useAuth()

  // Wait until the current session operation completes.

  if (
    status === 'switching' ||
    status === 'signing-out'
  ) {
    return <AuthTransition status={status} />
  }

  // Allow unauthenticated visitors to access the homepage.

  if (
    status === 'signed-out' &&
    !isAuthenticated &&
    identity === null &&
    !sessionSignal.aborted
  ) {
    return <HomePage />
  }

  // Preserve existing authentication validation.

  const destination =
    status === 'authenticated' &&
    isAuthenticated &&
    identity !== null &&
    !sessionSignal.aborted
      ? ROUTES.DASHBOARD
      : ROUTES.LOGIN

  return (
    <Navigate
      to={destination}
      replace
    />
  )
}