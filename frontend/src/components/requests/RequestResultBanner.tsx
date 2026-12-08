import {
  ShieldCheck,
  ShieldX,
  ShieldAlert,
  AlertTriangle,
  CircleX,
} from 'lucide-react'

import type { WaitingStatusResponse } from '../../types/request'
import { getResultPresentation } from '../../utils/resultPresentation'

interface Props {
  status: WaitingStatusResponse
}

const icons = {
  authorised: ShieldCheck,
  rejected: ShieldX,
  corroborated: ShieldAlert,
  unverified: AlertTriangle,
  cancelled: CircleX,
}

export function RequestResultBanner({ status }: Props) {
  const result = getResultPresentation(status)

  if (!result) {
    return (
      <section className="dp-request-detail-panel">
        <h2>Verification status unavailable</h2>
        <p>Refresh to retrieve the authoritative result.</p>
      </section>
    )
  }

  const Icon = icons[result.kind]

  return (
    <section
      className={`dp-result-banner dp-result-${result.kind}`}
      aria-label="Request result"
    >
      <div className="dp-result-icon">
        <Icon size={26} aria-hidden="true" />
      </div>

      <div className="dp-result-copy">
        <h2>{result.title}</h2>
        <p>{result.description}</p>
      </div>
    </section>
  )
}
