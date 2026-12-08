import { useEffect, useState } from 'react'
import { Card } from '../ui/Card'

export function DecisionCountdown({ expiresAt }: { expiresAt: string }) {
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])

  const seconds = Math.max(
    0,
    Math.ceil((Date.parse(expiresAt) - now) / 1000),
  )

  const minutes = String(Math.floor(seconds / 60)).padStart(2, '0')
  const remainder = String(seconds % 60).padStart(2, '0')

  return (
    <Card variant="subtle">
      <p>Estimated time remaining</p>
      <div className="p3-countdown">
        {minutes}:{remainder}
      </div>
      <p>Expires: {new Date(expiresAt).toLocaleString()}</p>
      <small>Server determines the actual deadline.</small>
    </Card>
  )
}
