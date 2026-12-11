/**
 * DeepProof - Temporary Route Page Components
 *
 * These components provide navigation destinations
 * during shared routing infrastructure development.
 *
 * Replace them with the respective feature
 * implementations during frontend integration.
 */

import { Link } from 'react-router'

import { ROUTES } from '../routes/paths'

// 1. Shared placeholder component

interface PlaceholderPageProps {
  readonly title: string
  readonly description: string
}

function PlaceholderPage({
  title,
  description,
}: PlaceholderPageProps) {
  return (
    <section aria-label={title}>
      <h1>{title}</h1>

      <p>{description}</p>

      <p>Feature implementation pending.</p>
    </section>
  )
}

// 2. Public authentication page

export function LoginPage() {
  return (
    <PlaceholderPage
      title="Demo Identity Selection"
      description="Select a demo user and registered device."
    />
  )
}

// 3. Dashboard

export function DashboardPage() {
  return (
    <PlaceholderPage
      title="Dashboard"
      description="Overview of verification activity."
    />
  )
}

// 4. Request management

export function MyRequestsPage() {
  return (
    <PlaceholderPage
      title="My Requests"
      description="Create and manage verification requests."
    />
  )
}

export function RequestDetailsPage() {
  return (
    <PlaceholderPage
      title="Request Details"
      description="View the authoritative request lifecycle and verification status."
    />
  )
}

// 5. Inbox and responses

export function InboxPage() {
  return (
    <PlaceholderPage
      title="Inbox"
      description="View direct requests, corroboration requests and completed activity."
    />
  )
}

export function DirectReviewPage() {
  return (
    <PlaceholderPage
      title="Sender Review"
      description="Review a direct verification request."
    />
  )
}

export function CorroborationReviewPage() {
  return (
    <PlaceholderPage
      title="Corroborator Review"
      description="Review a corroboration request."
    />
  )
}

// 6. Trusted circle management

export function CircleMembersPage() {
  return (
    <PlaceholderPage
      title="Circle Members"
      description="View and manage trusted circle membership."
    />
  )
}

export function CircleDevicesPage() {
  return (
    <PlaceholderPage
      title="Registered Devices"
      description="View registered devices and device trust information."
    />
  )
}

export function CircleRulesPage() {
  return (
    <PlaceholderPage
      title="Verification Rules"
      description="View trusted circle verification policies."
    />
  )
}

// 7. Verification receipts

export function MyReceiptsPage() {
  return (
    <PlaceholderPage
      title="My Receipts"
      description="View available verification receipts."
    />
  )
}

export function VerifyReceiptPage() {
  return (
    <PlaceholderPage
      title="Verify Receipt"
      description="Verify receipt integrity and supporting evidence."
    />
  )
}

// 8. Profile and settings

export function ProfilePage() {
  return (
    <PlaceholderPage
      title="Profile and Settings"
      description="View identity and application settings."
    />
  )
}

// 9. Unknown route

export function NotFoundPage() {
  return (
    <section aria-label="Page Not Found">
      <h1>Page Not Found</h1>

      <p>The requested page does not exist.</p>

      <Link to={ROUTES.ROOT}>
        Return to DeepProof
      </Link>
    </section>
  )
}
