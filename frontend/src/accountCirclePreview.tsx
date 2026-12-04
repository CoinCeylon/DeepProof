import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import {
  AccountCirclePreview,
} from './components/foundation/AccountCirclePreview'

import './index.css'
import './styles/dashboard.css'

const root = document.getElementById('root')

if (!root) {
  throw new Error('Circle preview root missing.')
}

createRoot(root).render(
  <StrictMode>
    <AccountCirclePreview />
  </StrictMode>,
)
