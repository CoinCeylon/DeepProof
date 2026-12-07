/**
 * DeepProof - Application Entry Point
 *
 * Initialises the normal application using
 * shared authentication and routing.
 */

import { StrictMode } from 'react'

import { createRoot } from 'react-dom/client'

import { BrowserRouter } from 'react-router'

import {
  AuthProvider,
} from './context/AuthProvider'

import App from './App.tsx'

import './index.css'

// 1. Application initialisation

createRoot(
  document.getElementById('root')!,
).render(
  <StrictMode>
    <AuthProvider>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </AuthProvider>
  </StrictMode>,
)