> **Release reference:** See the final integration status and deployment guide in the root docs directory. Earlier status statements may have been superseded.

# DeepProof — Frontend

![React](https://img.shields.io/badge/React-Frontend-61DAFB?logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-Language-3178C6?logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-Build_Tool-646CFF?logo=vite&logoColor=white)
![Vitest](https://img.shields.io/badge/Vitest-Testing-6E9F18?logo=vitest&logoColor=white)
![Cardano](https://img.shields.io/badge/Cardano-Blockchain-0033AD?logo=cardano&logoColor=white)
![Status](https://img.shields.io/badge/Status-Integration_Review-orange)

## Project Overview

DeepProof is a request verification platform developed for
UniHack 2026 under the theme Blockchain for Real-World Adoption.

It addresses impersonation, compromised communication accounts,
manipulated messages and AI-generated content by enabling users
to verify suspicious requests through trusted identities,
registered devices and policy-controlled verification workflows.

DeepProof combines:

- Direct sender confirmation and rejection.
- Trusted circle corroboration.
- Device trust and membership management.
- Midnight privacy-preserving proof operations.
- Cardano-based receipt commitment registration.
- Independent verification of receipt evidence.

Corroboration is not equivalent to direct sender authorisation.
The frontend presents authoritative verification outcomes rather
than independently determining whether a request is genuine.

## Frontend Integration Status

This branch consolidates frontend contributions from all five
DeepProof team members into a unified application.

| Item | Details |
|---|---|
| Frontend branch | integration/final-frontend |
| Frontend PR | #15 |
| Backend branch | integration/final-backend |
| Backend PR | #13 |
| Integration target | develop |
| Frontend consolidation | Person 2 |
| Final system integration | Person 3 |
| Status | Ready for integration review |

Frontend consolidation does not establish complete live backend
integration or production readiness.

## Technology Stack

### Frontend

- React
- TypeScript
- Vite
- React Router
- CSS
- Reusable component architecture
- Context-based authentication and session management

### Testing

- Vitest
- React Testing Library
- Node.js Test Runner
- TypeScript compiler
- Manual browser workflow validation

### System Integration

- Python FastAPI
- SQLite
- RFC 8785 JSON Canonicalization Scheme
- SHA-256
- Midnight
- Cardano Preprod testnet

Backend and blockchain technologies are system integration
dependencies, not standalone frontend implementations.

## Prerequisites

- Node.js compatible with the installed Vite version.
- npm.
- Git.
- A modern web browser.
- Running DeepProof backend for live application operations.

The development preview can be used independently of the backend.

## Installation

From the repository root:

```bash
cd frontend
npm install
```

For reproducible dependency installation using the committed
lockfile, use npm ci where appropriate.

## Running the Frontend

Start the Vite development server:

```bash
npm run dev
```

### Actual Application

http://localhost:5173/

Uses the main application routing, authentication infrastructure
and production-facing API services.

Some operations remain unavailable until final integration.

### Unified Frontend Preview

http://localhost:5173/account-preview.html

Provides an interactive development preview of the consolidated
frontend using explicitly simulated data and workflows.

The preview does not establish genuine backend, Midnight or
Cardano verification.

### Backend Connection

The existing development proxy forwards API requests to:

```text
http://127.0.0.1:8000
```

Start the backend separately using the instructions provided
by the backend integration team.

Preserve the existing API contracts and development proxy
configuration unless an agreed integration change is required.

## Consolidated Frontend Features

### Public Interface

- Homepage.
- Technical overview.
- Registration and login navigation.
- Explanation of the DeepProof verification workflow.

### Authentication and Onboarding

- Account registration interface.
- Account login.
- Device registration.
- Circle creation.
- Invitation redemption.
- Membership approval status.
- Device trust status.
- Credential readiness presentation.
- Protected routing and session management.

### Dashboard

- Request overview.
- Summary cards.
- Recent requests.
- Navigation shortcuts.
- Request creation drawer.
- Request submission confirmation.

Production request creation requires final adapter integration.

### My Requests

- Pending and completed request views.
- Request details.
- Verification countdown.
- Corroboration progress.
- Early corroboration request.
- Cancellation confirmation.
- Verification outcome presentation.

### Inbox

- Direct verification requests.
- Corroboration opportunities.
- Pending and historical record views.
- Sender review navigation.
- Read-only historical records.

Completed and cancelled history require additional integration.

### Direct Sender Verification

- Request review.
- Confirmation and rejection dialogs.
- Decision submission handling.
- Decision status reconciliation.
- Expiry and permission feedback.
- Duplicate-submission protection.

### Trusted Circle Corroboration

- Corroboration Inbox.
- Corroboration review.
- Support Request.
- Raise Concern.
- Credential and eligibility presentation.
- Accepted, refused and uncertain response states.

Genuine proof and submission integration remains outstanding.

### Verification Outcomes

- Directly Authorised.
- Rejected.
- Corroborated, Not Authorised.
- Unverified.
- Cancelled.

Cancellation is represented separately from verification outcomes.

The frontend preserves the distinction between direct
authorisation, corroboration and insufficient evidence.

### Circle Management

- Member management.
- Pending membership applications.
- Administrator approval and rejection.
- Invitation generation.
- Device management.
- Device trust operations.
- Compromised-device reporting.
- Verification rules presentation.

### Receipts

- Receipt history interface.
- Manual receipt verification.
- Receipt JSON validation.
- Supplemental Cardano verification information.
- Independent verification checks.
- Expandable technical evidence.

Receipt retrieval and live verification require final integration.

### Profile

- Account information.
- Credential status.
- Profile editing interface.
- Password change interface.
- Logout confirmation.

Unsupported account modification operations remain restricted.

## Application Navigation

| Screen | Route |
|---|---|
| Homepage | / |
| Technical Overview | /how-it-works |
| Sign Up | /signup |
| Login | /login |
| Dashboard | /dashboard |
| My Requests | /requests |
| Request Details | /requests/:requestId |
| Inbox | /inbox |
| Direct Sender Review | /inbox/direct/:challengeId |
| Circle | /circle |
| Circle Members | /circle/members |
| Circle Devices | /circle/devices |
| Receipts | /receipts |
| Verify Receipt | /receipts/verify |
| Profile | /profile |

Onboarding routes and protected application routes are managed
through the existing routing and authentication infrastructure.

## Verification Outcome Mapping

| Backend outcome | Frontend presentation |
|---|---|
| DIRECTLY_AUTHORISED | Directly Authorised |
| REJECTED | Rejected |
| CORROBORATED_NOT_AUTHORISED | Corroborated, Not Authorised |
| UNVERIFIED | Unverified |

The frontend must check authoritative finality before presenting
a result as completed.

A cancelled request is represented using its cancellation state,
not a fabricated verification outcome.

## Project Structure

```text
frontend/
|-- docs/
|-- scripts/
|-- src/
|   |-- assets/
|   |-- components/
|   |   |-- common/
|   |   |-- corroboration/
|   |   |-- decisions/
|   |   |-- foundation/
|   |   |-- receipts/
|   |   |-- requests/
|   |   |-- verification/
|   |-- hooks/
|   |-- mocks/
|   |-- pages/
|   |-- routes/
|   |-- services/
|   |-- styles/
|   |-- types/
|   |-- utils/
|-- tests/
|   |-- react/
|-- account-preview.html
|-- account-circle-preview.html
|-- foundation-preview.html
|-- sender-review-preview.html
|-- corroboration-receipts-preview.html
|-- policy-verification-preview.html
|-- package.json
|-- README.md
```

This is a simplified representation of the frontend structure.

## Architecture

The frontend follows a component-based architecture.

```text
User Interface
      |
      v
Pages and Reusable Components
      |
      v
Hooks and Authentication Context
      |
      v
API Services and Validators
      |
      v
Authoritative Backend
      |
      v
Verification and Policy Processing
      |
      v
Midnight / Cardano Integration
```

The frontend is responsible for presentation, interaction,
navigation, input validation and API coordination.

The backend remains responsible for authoritative security
decisions, permissions, persisted state and verification results.

## Development Previews and Demo Functionality

DeepProof separates three operating contexts.

### 1. Development Preview

Used for independent frontend development and testing.

Includes:

- Mock datasets.
- Simulated verification outcomes.
- Local scenario controls.
- Preview reset controls.
- Simulated technical evidence.

These are not genuine backend operations.

### 2. Backend-Connected Hackathon Demonstration

Intended for demonstrating the complete DeepProof workflow
within the available presentation time.

Includes:

- Authorised demonstration identities.
- Demo identity switching.
- Supported demonstration clock.
- Actual backend verification workflows.
- Genuine Midnight proof operations.
- Genuine Cardano testnet operations.

This context requires final live integration and validation.

### 3. Normal Authenticated Application

Uses:

- Real account authentication.
- Registered devices.
- Authoritative membership and permissions.
- Normal server time.
- Actual backend verification workflows.

Unrestricted demonstration controls must not be exposed to
normal authenticated accounts.

### Demo Identity Switcher

Allows the presenter to switch between authorised demonstration
participants, such as requester, expected sender, administrator
and corroborator.

Identity switching must use the supported backend authentication
mechanism and preserve session isolation.

### Global Demo Clock

Allows supported demonstration time to advance without waiting
for the full verification period during the presentation.

Clock changes must use the authorised backend time mechanism.

The frontend must refresh authoritative request status,
challenge expiry and corroboration eligibility after a change.

The demo clock must not independently override security policy
or determine final verification outcomes.

### Independent Preview Entry Points

| Preview | Purpose |
|---|---|
| account-preview.html | Unified frontend |
| account-circle-preview.html | Account and circle management |
| foundation-preview.html | Foundation components |
| sender-review-preview.html | Direct sender verification |
| corroboration-receipts-preview.html | Corroboration and receipts |
| policy-verification-preview.html | Person 5 frontend contributions |

These entry points are retained for development, troubleshooting
and independent component validation.

## Backend Integration

The frontend uses the existing service layer to communicate
with the authoritative backend.

### Request Operations

| Method | Endpoint |
|---|---|
| POST | /api/requests |
| GET | /api/requests |
| GET | /api/requests/{requestId} |
| GET | /api/requests/{requestId}/status |
| GET | /api/requests/{requestId}/result |
| GET | /api/requests/{requestId}/review |
| POST | /api/requests/{requestId}/cancel |
| POST | /api/requests/{requestId}/early-corroboration |

### Direct Verification

| Method | Endpoint |
|---|---|
| GET | /api/challenges/inbox |
| GET | /api/challenges/{challengeId} |
| GET | /api/challenges/{challengeId}/decision-status |
| POST | /api/challenges/{challengeId}/decision |

### Circle and Credential Operations

| Method | Endpoint |
|---|---|
| GET | /api/circles/{circleId} |
| GET | /api/midnight/credentials/{circle_id}/status |

### Corroboration

| Method | Endpoint |
|---|---|
| POST | /api/midnight/requests/{request_id}/proof |
| POST | /api/requests/{request_id}/corroborations |

### Receipt Verification

| Method | Endpoint |
|---|---|
| POST | /api/receipts/verify |

The above endpoints represent previously agreed backend
contracts, not a complete inventory of the final backend API.

Account, device, membership, invitation and demonstration
operations must follow the final backend implementation.

Endpoint availability does not mean every frontend adapter
has already been connected.

## Receipt Verification Checks

The receipt interface distinguishes independent verification
results using the agreed backend report.

| Field | Meaning |
|---|---|
| signatureValid | Signature validity |
| requestBindingValid | Request binding |
| validWhenSigned | Device trust at signing |
| historicalAcceptanceValid | Historical acceptance |
| outcomeConsistencyValid | Outcome consistency |
| trustedNow | Current device trust |
| cardanoCommitmentValid | Cardano commitment validity |

Additional Cardano verification information is preserved
where returned by the backend.

A successful HTTP response does not establish that all
cryptographic verification checks passed.

Original verification outcome, historical validity and current
device trust must remain separate.

## Security and Integration Principles

- Preserve authenticated session isolation.
- Enforce permissions through the authoritative backend.
- Preserve request and challenge binding.
- Preserve the agreed canonical hashing and signing contracts.
- Prevent duplicate and contradictory submissions.
- Reconcile uncertain submissions before allowing retries.
- Respect authoritative expiry and policy decisions.
- Preserve historical verification outcomes.
- Separate current device trust from historical signing validity.
- Restrict development-only simulated data.
- Do not fabricate Midnight proofs or Cardano transactions.
- Do not expose unrestricted demo controls to real accounts.

## Testing

### Run Node.js Tests

```bash
npm run test:node
```

### Run React Tests

```bash
npm run test:react
```

### Run All Automated Tests

```bash
npm test
```

### TypeScript Test Validation

```bash
npm run typecheck:test
```

### Run an Individual React Test File

```bash
npx vitest run tests/react/appRouter.test.tsx
```

### Production Build

```bash
npm run build
```

### ESLint

```bash
npm run lint
```

## Recorded Validation Results

| Validation | Result |
|---|---|
| Identified automated test files | 43 |
| Recorded automated test passes | 1,692 |
| Final targeted regression tests | 140/140 passed |
| Manual browser checks | 30/30 passed |
| TypeScript test validation | Passed |
| Production build | Passed |
| Staged whitespace validation | Passed |
| Backend modifications during consolidation | None |

### Validation Limitations

The automated results were recorded across separate test runs.

The 140 final targeted regression tests are included in the
previously recorded coverage and are not additional unique tests.

The complete automated suite was not rerun against the final
revision.

Browser validation was performed against frontend previews.

Live backend end-to-end validation remains outstanding.

Full frame-by-frame visual certification remains outstanding.

ESLint was not included in the recorded final validation.

The production build reported a non-blocking chunk-size warning.

## Outstanding Integration Requirements

| Gap | Requirement |
|---|---|
| GAP-01 | Eligible sender retrieval |
| GAP-02 | Request validation configuration |
| GAP-03 | Historical cancellation metadata |
| GAP-04 | Eligible corroboration opportunities |
| GAP-05 | Authorised corroborator review and submission |
| GAP-06 | Authorised receipt listing |
| GAP-07 | Stored receipt retrieval and verification adapter |
| GAP-08 | Completed sender Inbox history |
| GAP-09 | Cancelled and expired Inbox history |
| GAP-10 | Current authoritative circle policy |
| GAP-11 | Profile and password modification |
| GAP-12 | Credential status integration |
| GAP-13 | Additional device registration |
| GAP-14 | Invitation lifecycle |
| GAP-15 | Production request creation |

These requirements involve existing adapter integration,
contract confirmation or agreed scope limitations.

They are not automatic requests to redesign the backend.

## Recommended Integration Order

1. Authentication, sessions and onboarding.
2. Circle membership and device trust.
3. Production request creation.
4. Dashboard and request management.
5. Direct sender verification.
6. Credential readiness and Midnight corroboration.
7. Receipt generation and Cardano registration.
8. Receipt retrieval and independent verification.
9. Historical records and account settings.
10. Complete end-to-end validation.

## Documentation

- [Frontend Consolidation Handover](docs/FRONTEND_CONSOLIDATION_HANDOVER.md)
- [Person 1 Authentication Handover](docs/AUTHENTICATION_HANDOVER.md)
- [Person 1 Frontend Integration](docs/ACCOUNT_FRONTEND_INTEGRATION.md)

The separate screen-by-screen frontend-backend integration
specification provides additional information about individual
controls, navigation and backend coordination.

Refer to the final wireframes and detailed functional guidelines
alongside these documents.

## Pull Requests

- [Final Frontend Integration - PR #15](https://github.com/CoinCeylon/DeepProof/pull/15)
- [Final Backend Integration - PR #13](https://github.com/CoinCeylon/DeepProof/pull/13)

Both integration branches target develop.

## GitHub Collaboration Rules

- Work within the assigned implementation scope.
- Use the appropriate feature or integration branch.
- Review staged changes before committing.
- Do not commit credentials, secrets or local databases.
- Do not push directly to develop or main.
- Submit changes through pull requests.
- Complete team review before merging.
- Preserve other members' implementations.
- Document deferred tests and outstanding functionality.
- Complete final integration and validation before merging
  develop into main.

## Team Contributions

The consolidated frontend includes contributions from all
five DeepProof team members.

| Member | Contribution Area |
|---|---|
| Person 1 | Authentication, onboarding, circle and device management |
| Person 2 | Request and result workflows, shared frontend, consolidation |
| Person 3 | Direct sender decision workflow and final system integration |
| Person 4 | Corroboration and receipt verification interfaces |
| Person 5 | Application screens, visual implementation and supporting UI |

## Project Status

Frontend consolidation is complete within the documented scope.

The frontend is available for integration review through
PR #15.

The complete DeepProof application must not be declared
production-ready until outstanding live integrations,
security requirements and end-to-end validation are completed.

---

DeepProof | UniHack 2026

Blockchain for Real-World Adoption
