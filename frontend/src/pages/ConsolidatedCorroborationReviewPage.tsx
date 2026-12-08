import { useNavigate } from 'react-router'

import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { PageHeader } from '../components/ui/PageHeader'

import { ROUTES } from '../routes/paths'

export function ConsolidatedCorroborationReviewPage() {
  const navigate = useNavigate()

  return (
    <section className="dp-feature-page dp-corroboration-page">
      <PageHeader
        title="Corroborator Review"
        description="Review supporting verification evidence."
      />

      <Card>
        <h2>Request information unavailable</h2>

        <p role="alert">
          Authorised corroborator review data cannot
          currently be retrieved. Eligibility and request
          details must be established before a response
          can be submitted.
        </p>

        <Button
          variant="secondary"
          onClick={() => navigate(ROUTES.INBOX)}
        >
          Back to Inbox
        </Button>
      </Card>
    </section>
  )
}