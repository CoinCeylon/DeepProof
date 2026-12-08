import { Info } from 'lucide-react'
import { getResultPresentation } from '../../utils/resultPresentation'
import type { WaitingStatusResponse } from '../../types/request'

export function RequestResultGuidance({
  status,
}: {
  status: WaitingStatusResponse
}) {
  const result = getResultPresentation(status)

  if (!result) return null

  return (
    <section className={`dp-result-guidance dp-result-${result.kind}`}>
      <Info size={18} aria-hidden="true" />
      <p>{result.guidance}</p>
    </section>
  )
}
