import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { ReceiptPreview } from './receiptPreview'

const container = document.getElementById('root')

if (!container) {
  throw new Error('Receipt preview root is missing.')
}

const receiptId = new URLSearchParams(
  window.location.search,
).get('receiptId')

createRoot(container).render(
  <StrictMode>
    <ReceiptPreview
      {...(receiptId ? { initialReceiptId: receiptId } : {})}
    />
  </StrictMode>,
)