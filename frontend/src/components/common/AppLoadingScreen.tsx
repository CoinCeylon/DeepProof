import { BackgroundWaves } from './BackgroundWaves'

interface AppLoadingScreenProps {
  message: string
  label?: string
}

export function AppLoadingScreen({
  message,
  label = 'Application loading',
}: AppLoadingScreenProps) {
  return (
    <main
      className="dp-app-loading-screen"
      aria-label={label}
      aria-busy="true"
    >
      <BackgroundWaves />

      <section
        className="dp-app-loading-content"
        role="status"
        aria-live="polite"
      >
        <h1 className="dp-app-loading-brand">
          Deep<span>Proof</span>
        </h1>

        <span
          className="dp-app-loading-spinner"
          aria-hidden="true"
        />

        <p>{message}</p>
      </section>
    </main>
  )
}
