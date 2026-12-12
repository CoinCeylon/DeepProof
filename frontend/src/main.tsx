/**
 * DeepProof - Application Entry Point
 *
 * Initialises the React application with shared
 * authentication and browser routing infrastructure.
 */

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import { BrowserRouter } from 'react-router'

import { AuthProvider } from './context/AuthProvider'

import App from './App.tsx'

import './index.css'

// 1. Initialise the application root.

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AuthProvider>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </AuthProvider>
  </StrictMode>,
)

import './styles/text-selection.css'
