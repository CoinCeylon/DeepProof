import { useNavigate } from 'react-router'
import { InboxPage, type InboxRecord } from '../pages/InboxPage'

if (!import.meta.env.DEV) {
  throw new Error('Development preview only.')
}

const records: InboxRecord[] = [
  {
    id: 'ch_87654321-4321-4321-8321-cba987654321',
    requester: 'Alex',
    title: 'Money Transfer',
    summary: 'LKR 4,850.00',
    category: 'direct',
    status: 'Pending',
    timeRemaining: '08:45',
  },
]

export function UnifiedInboxPreview() {
  const navigate = useNavigate()

  return (
    <InboxPage
      preview={false}
      records={records}
      onReviewDirect={record =>
        navigate(`/inbox/direct/${encodeURIComponent(record.id)}`)
      }
    />
  )
}