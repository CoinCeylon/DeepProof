/**
 * DeepProof — Centralised Frontend Route Paths
 *
 * Defines the shared navigation contract for all
 * frontend modules.
 *
 * These are frontend routes, not backend API endpoints.
 */

// 1. Centralised route definitions

export const ROUTES = {
  ROOT: '/',
  HOW_IT_WORKS: '/how-it-works',
  LOGIN: '/login',
  SIGNUP: '/signup',

  ONBOARDING_REGISTER_DEVICE: '/onboarding/register-device',
  ONBOARDING_CIRCLE: '/onboarding/circle',
  ONBOARDING_STATUS: '/onboarding/status',

  DASHBOARD: '/dashboard',

  REQUESTS: '/requests',
  REQUEST_DETAILS: '/requests/:requestId',

  INBOX: '/inbox',
  DIRECT_REVIEW: '/inbox/direct/:challengeId',
  CORROBORATION_REVIEW: '/inbox/corroboration/:requestId',

  CIRCLE: '/circle',
  CIRCLE_MEMBERS: '/circle/members',
  CIRCLE_DEVICES: '/circle/devices',
  CIRCLE_RULES: '/circle/rules',

  RECEIPTS: '/receipts',
  VERIFY_RECEIPT: '/receipts/verify',

  PROFILE: '/profile',

  NOT_FOUND: '*',
} as const

// 2. Route path type

export type RoutePath =
  (typeof ROUTES)[keyof typeof ROUTES]
