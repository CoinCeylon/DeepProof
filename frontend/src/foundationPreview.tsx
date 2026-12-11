import { StrictMode } from 'react'

import { createRoot } from 'react-dom/client'

import { AuthProvider } from './context/AuthProvider'

import {
  FoundationPreview,
} from './components/foundation/FoundationPreview'

const root = document.getElementById('root')

if (!root) {
  throw new Error('Preview root element missing.')
}

createRoot(root).render(
  <StrictMode>
    <AuthProvider>
      <FoundationPreview />
    </AuthProvider>
  </StrictMode>,
)
