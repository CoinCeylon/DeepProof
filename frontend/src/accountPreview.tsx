import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import {
  AccountPreview,
} from './components/foundation/AccountPreview'

import './index.css'
import './styles/dashboard.css'

const root = document.getElementById('root')

if (!root) {
  throw new Error('Account preview root missing.')
}

createRoot(root).render(
  <StrictMode>
    <AccountPreview />
  </StrictMode>,
)
