import { ProfilePage } from './ProfilePage'
import { useAuth } from '../hooks/useAuth'

export function ConsolidatedProfilePage() {
  const { identity, signOut, sessionVersion } = useAuth()

  const account =
    identity && !identity.simulated
      ? identity
      : null

  return (
    <ProfilePage
      key={sessionVersion}
      preview={false}
      presentation={{
        fullName: account?.fullName ?? 'Unavailable',
        email: account?.email ?? 'Unavailable',
        credentialStatus: 'UNAVAILABLE',
        canEditProfile: false,
        canChangePassword: false,
      }}
      onLogout={signOut}
    />
  )
}