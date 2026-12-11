import { DecisionFeedback } from '../components/decisions/DecisionFeedback'
import { getDecisionFailure } from '../utils/decisionFeedback'
import { useState } from 'react'

import { AuthContext } from '../context/AuthContext'
import type { AuthContextValue } from '../context/AuthContext'
import { createApiClient } from '../services/apiClient'

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Routes, Route } from 'react-router'

import { AppLayout } from '../components/layout/AppLayout'
import {
  SenderReviewPage,
  type SenderReviewPresentation,
} from '../pages/SenderReviewPage'

import '../index.css'

const previewAuth: AuthContextValue = {
  identity: null,
  status: 'signed-out',
  isAuthenticated: false,
  sessionVersion: 0,
  sessionSignal: new AbortController().signal,

  apiClient: createApiClient(() => null),

  loginAccount: async () => {},
  registerAccountDevice: async () => {
    throw new Error('Unavailable in visual preview')
  },
  bindAccountDevice: async () => {
    throw new Error('Unavailable in visual preview')
  },
  invalidateSession: () => {},
  selectIdentity: async () => {},
  refreshIdentity: async () => {
    throw new Error('Unavailable in visual preview')
  },
  signOut: async () => {},
}

const presentation: SenderReviewPresentation = {
  requestId: 'req_12345678-1234-4234-8234-123456789abc',
  challengeId: 'ch_87654321-4321-4321-8321-cba987654321',
  requesterName: 'Alex',
  expectedSenderName: 'Sam',
  requestType: 'Money Transfer',
  channel: 'Voice',
  amount: 'LKR 4,850.00',
  destination: 'Example recipient',
  description: 'Please verify this money transfer request.',
  deviceName: 'Registered device',
  deviceRequirement: 'Trusted responding device required.',
  timeRemaining: '08:45',
  expiresAt: 'Example expiry time',
  canRespond: true,
  state: 'ready',
}

function ReviewPreview() {
  const [state, setState] = useState('ready')

  const states = [
    'ready',
    'processing',
    'confirmed',
    'rejected',
    'expired',
    'cancelled',
    'untrusted',
    'unauthorised',
    'uncertain',
    'closed',
    'used',
    'already-recorded',
    'unavailable',
  ]

  const failures = {
    expired: getDecisionFailure('CHALLENGE_EXPIRED'),
    cancelled: getDecisionFailure(null, 'cancelled'),
    untrusted: getDecisionFailure('DEVICE_NOT_TRUSTED'),
    unauthorised: getDecisionFailure('ACCESS_DENIED'),
    uncertain: getDecisionFailure(null, undefined, undefined, true),
    closed: getDecisionFailure(null, 'closed'),
    used: getDecisionFailure('CHALLENGE_ALREADY_USED'),
    'already-recorded': getDecisionFailure('DECISION_ALREADY_ACCEPTED'),
    unavailable: getDecisionFailure(null),
  }

  return (
    <>
      <div style={{
        position: 'fixed',
        bottom: 12,
        right: 12,
        zIndex: 1000,
        padding: 12,
        background: '#17223b',
        color: '#fff',
        border: '1px solid #45536e',
        borderRadius: 8,
      }}>
        <label>
          Preview state: {' '}
          <select
            value={state}
            onChange={event => setState(event.target.value)}
          >
            {states.map(value => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
      </div>

      {state === 'ready' || state === 'processing' ? (
        <SenderReviewPage
          key={state}
          presentation={{
            ...presentation,
            state,
            canRespond: state === 'ready',
          }}
          preview={false}
          onSubmitDecision={async () => {}}
        />
      ) : (
        <section className="sender-review-page">
          {state === 'confirmed' || state === 'rejected' ? (
            <DecisionFeedback
              result={{
                requestId: presentation.requestId,
                decision: state === 'confirmed'
                  ? 'CONFIRMED'
                  : 'REJECTED',
                deviceId: 'device_preview_001',
                signedAt: '2026-12-07T07:30:00Z',
              }}
            />
          ) : (
            <DecisionFeedback
              failure={failures[state as keyof typeof failures]}
              onRefresh={
                state === 'uncertain' || state === 'unavailable'
                  ? () => {}
                  : undefined
              }
            />
          )}
        </section>
      )}
    </>
  )
}

if (import.meta.env.DEV) {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <AuthContext.Provider value={previewAuth}>
      <MemoryRouter initialEntries={['/inbox/direct/preview']}>
        <Routes>
          <Route element={<AppLayout />}>
            <Route
              path="/inbox/direct/:challengeId"
              element={<ReviewPreview />}
            />
          </Route>
        </Routes>
      </MemoryRouter>
      </AuthContext.Provider>
    </StrictMode>,
  )
}
