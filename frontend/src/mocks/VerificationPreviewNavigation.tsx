import '../styles/verificationPreviewNavigation.css'

export type Person4PreviewSection =
  | 'requests'
  | 'details'
  | 'inbox'
  | 'receipts'

const destinations = [
  {
    id: 'requests',
    label: 'My Requests',
    href: './my-requests-preview.html',
  },
  {
    id: 'details',
    label: 'Request Details',
    href: './request-details-preview.html',
  },
  {
    id: 'inbox',
    label: 'Corroboration Inbox',
    href: './corroboration-preview.html',
  },
  {
    id: 'receipts',
    label: 'Receipts',
    href: './receipt-preview.html',
  },
] as const

export function VerificationPreviewNavigation({
  active,
}: {
  readonly active: Person4PreviewSection
}) {
  if (!import.meta.env.DEV) {
    return null
  }

  return (
    <nav
      className="dp-person4-preview-navigation"
      aria-label="Independent preview navigation"
    >
      <span className="dp-person4-preview-label">
        Development preview
      </span>

      <div className="dp-person4-preview-links">
        {destinations.map((destination) => (
          <a
            key={destination.id}
            href={destination.href}
            aria-current={
              destination.id === active
                ? 'page'
                : undefined
            }
          >
            {destination.label}
          </a>
        ))}
      </div>

      <small>
        Demo screens only. Live application navigation
        is connected during consolidated integration.
      </small>
    </nav>
  )
}