import { ProfilePage } from './ProfilePage'
import { useAuth } from '../hooks/useAuth'
import { useCredentialStatus } from '../hooks/useCredentialStatus'
import { ApiError } from '../services/apiClient'

import type {
  ProfileCredentialStatus,
} from './ProfilePage'

export function ConsolidatedProfilePage() {
  const {
    identity,
    signOut,
    sessionVersion,
    sessionSignal,
    apiClient,
    refreshIdentity,
    invalidateSession,
  } = useAuth()

  const account =
    identity && !identity.simulated
      ? identity
      : null

  const credential = useCredentialStatus(account)

  const credentialStatus: ProfileCredentialStatus =
    credential.phase === 'ready' && credential.data !== null
      ? credential.data.status
      : credential.phase === 'loading'
        ? 'LOADING'
        : 'UNAVAILABLE'

  async function updateProfile(name: string): Promise<void> {
    if (!account || sessionSignal.aborted) {
      throw new Error('Account session is unavailable.')
    }

    await apiClient.request(
      '/api/auth/profile',
      value => {
        if (
          typeof value !== 'object' ||
          value === null ||
          Array.isArray(value)
        ) {
          throw new Error('Invalid profile response.')
        }

        const result = value as Record<string, unknown>

        if (
          result.userId !== account.userId ||
          result.email !== account.email ||
          typeof result.fullName !== 'string' ||
          result.fullName.trim().length === 0
        ) {
          throw new Error('Invalid account details.')
        }

        return result
      },
      {
        method: 'PATCH',
        body: { fullName: name },
        expectedStatus: 200,
        signal: sessionSignal,
      },
    )

    sessionSignal.throwIfAborted()

    const updated = await refreshIdentity()

    if (
      updated.simulated ||
      updated.userId !== account.userId
    ) {
      throw new Error('Account identity mismatch.')
    }
  }

  async function changePassword(values: {
    currentPassword: string
    newPassword: string
    confirmPassword: string
  }): Promise<void> {
    if (!account || sessionSignal.aborted) {
      throw new Error('Account session is unavailable.')
    }

    try {
      await apiClient.request(
        '/api/auth/change-password',
        value => {
          if (
            typeof value !== 'object' ||
            value === null ||
            Array.isArray(value)
          ) {
            throw new Error('Invalid password response.')
          }

          const result = value as Record<string, unknown>

          if (
            result.passwordChanged !== true ||
            result.signInRequired !== true
          ) {
            throw new Error('Password change not confirmed.')
          }

          return true
        },
        {
          method: 'POST',
          body: {
            currentPassword: values.currentPassword,
            newPassword: values.newPassword,
            confirmPassword: values.confirmPassword,
          },
          expectedStatus: 200,
          signal: sessionSignal,
        },
      )

      sessionSignal.throwIfAborted()
      invalidateSession()
    } catch (error) {
      if (sessionSignal.aborted) return

      if (error instanceof ApiError) {
        if (error.info.code === 'INVALID_CURRENT_PASSWORD') {
          throw new Error('Current password is incorrect.')
        }

        if (error.info.code === 'PASSWORD_UNCHANGED') {
          throw new Error('Choose a different password.')
        }

        if (error.info.status === 429) {
          throw new Error('Too many attempts. Please try again later.')
        }

        if (error.info.status === 422) {
          throw new Error('The new password does not meet the password requirements.')
        }

        if (error.info.status === 401) {
          invalidateSession()
          return
        }
      }

      throw new Error(
        'Unable to confirm the password change. Sign in again to check your account before retrying.',
      )
    }
  }

  return (
    <ProfilePage
      key={sessionVersion}
      preview={false}
      presentation={{
        fullName: account?.fullName ?? 'Unavailable',
        email: account?.email ?? 'Unavailable',
        credentialStatus,
        canEditProfile: account !== null && !sessionSignal.aborted,
        canChangePassword: account !== null && !sessionSignal.aborted,
      }}
      onUpdateProfile={updateProfile}
      onChangePassword={changePassword}
      onLogout={signOut}
    />
  )
}