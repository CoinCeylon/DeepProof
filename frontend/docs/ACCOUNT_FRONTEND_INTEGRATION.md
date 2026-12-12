> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../../README.md#testing-and-validation) and [current limitations](../../README.md#security-audit-and-limitations).

# DeepProof - Person 1 Frontend Integration Contract

## 1. Implementation scope

Person 1 has implemented the following assigned frame structures:

- Frame 02: Sign Up
- Account Created Successfully popup
- Frame 03: Log In
- Frame 04: Register Device
- Device Registration Success popup
- Frame 05A: Create or Join Circle
- Frame 05: Create Trusted Circle
- Frame 05B: Join Circle via Invitation Code
- Frame 06: Invite Members
- Frame 16A: Circle Members
- Frame 16B: Registered Devices
- Frame 16D: Report Compromised confirmation
- Frame 16E: Device Reported result

The existing demonstration Circle Management,
Verification Rules and global demo controls
are also preserved.

## 2. Backend reference

Person 1 backend release:

Branch:
feature/person1-circle-onboarding

Commit:
94db7831468b97f38023579330c3b1e1231ab854

Independent backend regression:
2114 passing tests.

This frontend contract refers to that backend release.

Any subsequent consolidated backend changes
must be reconciled against the final shared contracts.

## 3. Production account components

The following components are intended for
integration into the shared application:

src/pages/AccountSignUpPage.tsx
src/pages/AccountLoginPage.tsx
src/pages/AccountRegisterDevicePage.tsx
src/pages/AccountCircleChoicePage.tsx
src/pages/AccountCircleForms.tsx
src/pages/AccountInviteMembersPage.tsx
src/components/foundation/AccountCircleManagement.tsx

Associated styles:

src/pages/accountOnboarding.css
src/components/foundation/accountCircleManagement.css

These components expose explicit service dependencies
and navigation callbacks.

Shared application routing and authentication
should remain owned by the consolidated frontend.

Do not introduce a competing authentication provider.

## 4. Development previews

The following entry points are for independent
development and visual review:

account-preview.html
src/accountPreview.tsx
src/components/foundation/AccountPreview.tsx

account-circle-preview.html
src/accountCirclePreview.tsx
src/components/foundation/AccountCirclePreview.tsx

foundation-preview.html
src/foundationPreview.tsx
src/components/foundation/FoundationPreview.tsx

Preview account and circle records are fictional.

Preview invitation codes, authorization flags,
session identities and mutation results must never
be used as production data.

Keep the previews separate from production routes.

Retain preview components where required by
automated workflow tests.

## 5. Shared design requirements

Reuse the existing shared design system:

- Shared design tokens
- BrandLogo
- DashboardBackgroundWaves
- Button
- Card
- Dialog
- ConfirmationDialog

Preserve the established DeepProof dark theme.

Typography:
- Inter for body text
- Space Grotesk for headings

Brand tagline:
Trust beyond appearances.

Account-specific styles should remain scoped.

Do not replace the shared design system with
independent hardcoded global styling.

## 6. Account API integration

Registration:
POST /api/auth/register

Login:
POST /api/auth/login

Session:
GET /api/auth/session
DELETE /api/auth/session

Identity:
GET /api/account/identity

Onboarding status:
GET /api/account/onboarding-status

Device registration:
POST /api/account/devices/register

Returning device binding:
POST /api/account/devices/bind

Account devices:
GET /api/account/devices

Device compromise:
POST /api/account/devices/{deviceId}/compromise

Use the existing shared API client together with
the Person 1 typed account service modules.

Validate responses before treating operations
as successful.

Never infer verification access from the presence
of a user ID or device ID alone.

## 7. Circle API integration

Create circle:
POST /api/circles

Retrieve circle:
GET /api/circles/{circleId}

Create invitation:
POST /api/circles/{circleId}/invitations

List invitation metadata:
GET /api/circles/{circleId}/invitations

Accept invitation:
POST /api/circles/invitations/accept

List pending membership applications:
GET /api/circles/{circleId}/membership-applications

Membership decision:
POST /api/circles/{circleId}/membership-applications/{applicationId}/decision

Request device approval:
POST /api/circles/{circleId}/devices/approval-request

List pending device approvals:
GET /api/circles/{circleId}/devices/pending-approvals

Device approval decision:
POST /api/circles/{circleId}/devices/{deviceId}/approval-decision

Approval decisions must preserve the authoritative
record identifiers and expectedUpdatedAt value.

Do not reformat expectedUpdatedAt before submission.

Do not substitute a client-generated timestamp.

## 8. Membership eligibility

Person 1 canonical contract:

Membership status:
ACTIVE

Required corroboration role:
MEMBER

Required corroboration permission:
CORROBORATE_REQUEST

Membership approval permission:
APPROVE_MEMBERSHIP

CORROBORATOR is not an additional mandatory role.

APPROVE_MEMBER must not replace APPROVE_MEMBERSHIP.

Membership eligibility is evaluated separately from:

- Device status
- Circle-specific device trust
- Credential validity
- Request-specific policy requirements

Frontend permissions must originate from
authoritative backend responses.

The backend remains responsible for enforcement.

## 9. Account navigation

Expected onboarding sequence:

Sign Up
  -> Account Created confirmation
  -> Log In
  -> Authoritative session and onboarding lookup

Depending on the backend response:

  -> Device registration
  -> Create or Join Circle
  -> Invite Members where applicable
  -> Membership or device approval
  -> Authoritative onboarding status
  -> Dashboard when permitted

Existing users must resume from their actual
authoritative onboarding state.

Do not force all returning users through every
registration screen again.

Suggested shared destinations include:

/signup
/login
/onboarding/register-device
/onboarding/circle
/onboarding/status
/dashboard
/circle/members
/circle/devices
/circle/rules

These are integration proposals.

The consolidated router determines final routes.

Preserve the existing demonstration login flow
as a separate explicitly identified mode.

## 10. Onboarding status integration

Person 1 backend onboarding states include:

DEVICE_REGISTRATION_REQUIRED
CIRCLE_REQUIRED
MEMBERSHIP_PENDING
MEMBERSHIP_REJECTED
DEVICE_APPROVAL_REQUIRED
DEVICE_APPROVAL_PENDING
DEVICE_APPROVAL_REJECTED
DEVICE_UNAVAILABLE
VERIFICATION_READY

Person 5's authoritative Onboarding Status
implementation should be reused.

Verification access requires the authoritative
verification-ready state and access flag.

Credential readiness remains a separate concern.

A membership approval must not be treated as
automatic device approval or credential readiness.

## 11. Circle Management integration

AccountCircleManagement requires:

- Authoritative AccountFoundationIdentity
- Session-specific AbortSignal
- Stable foundation service instance
- Stable device service instance
- Active members or devices tab
- Navigation callbacks
- Session invalidation callback
- Session reconciliation callback

Mount this component inside the shared authenticated
application layout.

Do not mount the development preview as a
production Circle Management page.

Remount the account component whenever the
authenticated session is replaced, even when
the user and device identifiers remain unchanged.

Use the existing demo Circle Management component
for explicitly simulated sessions.

Do not mix demo and real-account records.

## 12. Device compromise handling

Reporting compromise is based on device ownership.

It is not restricted to administrators.

Reporting another owned device must preserve
the current valid session.

Reporting the current device must invalidate
the affected session.

The session invalidation callback must clear
protected identity, authentication and recognition
state as applicable.

Present the confirmed result outside the protected
application layout when the current session ends.

Never preserve an invalidated session merely
to display a success popup.

If the mutation outcome is uncertain, reconcile
authoritative session and device information.

Do not automatically repeat an uncertain mutation.

Previously accepted evidence remains subject
to historical verification.

## 13. Session and request lifecycle

Use session-scoped cancellation for protected requests.

Ignore responses from obsolete or aborted sessions.

Preserve backend-issued access tokens and replacement
tokens according to the authoritative API contract.

The shared authentication layer must manage returning
device recognition and token rotation.

Do not use demonstration identity selection as
real-account authentication.

Shared frontend retry behavior must follow the
final team-approved HTTP idempotency contract.

Person 1 does not independently introduce a new
corroboration idempotency mechanism.

## 14. Independent validation

Recorded frontend regression results:

Existing Node.js tests: 682 passed
Existing React tests: 450 passed
Account Circle workflow tests: 15 passed
Account onboarding workflow tests: 12 passed

Total recorded passing tests: 1159

Final combined frontend regression completed successfully.

Node.js: 682 passed, 0 failed.
React: 477 passed, 0 failed.
Total: 1159 passed, 0 failed.

Final validation:
- Full frontend regression: exit code 0.
- Full ESLint: exit code 0.
- Test TypeScript validation: exit code 0.
- Production build: exit code 0.

Known non-fatal diagnostic:
Vite WebSocket port 24678 conflicts appeared
during Node.js test execution.
All tests passed despite these diagnostics.

Live account integration and consolidated
five-member acceptance testing remain pending.

Desktop and mobile development previews
have been reviewed.

Mobile review viewport: 390 x 844.

Workflow tests:

tests/react/accountCircleWorkflow.test.tsx
tests/react/accountOnboardingWorkflow.test.tsx

Preview tests verify frontend interactions using
fictional service implementations.

They do not verify real account persistence,
backend authorization or complete live integration.

## 15. Remaining consolidated integration

- Reconcile with the latest Person 2 frontend.
- Connect account authentication to the shared provider.
- Finalize production navigation.
- Connect returning device recognition.
- Connect Person 5 Onboarding Status.
- Mount account-mode Circle Management.
- Connect invitation and approval workflows.
- Validate current-device session invalidation.
- Review asynchronous session and mutation recovery.
- Verify final shared styling and responsive layout.
- Run live frontend-backend acceptance tests.

Full five-member integration has not yet
been independently verified by Person 1.

Do not describe preview completion as complete
production frontend-backend integration.

## 16. Handover safeguards

Preserve other members' independently validated work.

Review overlapping files individually.

Do not blindly replace the consolidated frontend.

Do not merge directly into main or develop without
the agreed team integration process.

Exclude local databases, environment secrets,
node_modules and generated build output from handover.

## 17. Account lifecycle and live API validation

The following additional frontend service has been implemented:

src/services/accountLifecycleApi.ts

Service factory:
createAccountLifecycleService(client)

Supported operations:

- login(input, signal)
- getSession(userId, signal)
- logout(signal)
- registerDevice(userId, input, signal)
- bindDevice(userId, deviceId, credential, signal)

Device registration returns a replacement access token
and a device recognition credential.

Returning-device binding returns a replacement access token
but does not return a new recognition credential.

The shared authentication provider must install replacement
tokens and preserve recognition credentials according to the
backend contract.

Do not log passwords, tokens or recognition credentials.

Do not infer verification readiness from successful login
or device binding alone.

Retrieve authoritative identity and onboarding status
after the appropriate lifecycle operations.

Additional lifecycle response tests:

tests/react/accountLifecycleApi.test.ts

Result: 36 passed, 0 failed.

Live HTTP integration script:

scripts/person1-live-account-check.mjs

Execution from frontend root:

node scripts/person1-live-account-check.mjs

Prerequisite:
Isolated Person 1 account backend running on
http://127.0.0.1:8011 with a disposable database.

Backend release:
94db7831468b97f38023579330c3b1e1231ab854

Live verification result:
32 successful checks, exit code 0.

Verified operations include:

- Real account registration and login
- Account session retrieval and logout
- Device registration and token replacement
- Registered device retrieval
- Circle creation and retrieval
- Invitation creation and history
- Invitation acceptance
- Membership application retrieval and approval
- Device approval request and approval
- Authoritative onboarding state transitions
- Unauthorized administrator operation rejection
- Returning-device binding
- Current-device compromise
- Invalidated session rejection
- Preservation of unaffected administrator access

HTTP 403 and 401 responses were intentionally verified
as expected authorization and session rejection outcomes.

The live script uses actual frontend API adapters.
It does not mount the production React application.

Production authentication, routing and browser-level
acceptance remain consolidated integration responsibilities.

## 18. Shared authoritative clock integration

Reuse the existing foundation service, shared
ServerClockSnapshot utility and useServerCountdown hook.

Existing demonstration clock operations:

GET /api/time
POST /api/demo/time/advance

The global demonstration clock controls have been
implemented and independently regression-tested.

Shared integration requirements:

- Obtain authoritative server time using the applicable
  backend time contract.
- Refresh the snapshot when the session changes.
- Refresh the authoritative snapshot after successful
  demonstration clock advancement.
- Notify or invalidate dependent countdown consumers.
- Refresh Inbox and challenge records when clock
  advancement may affect eligibility or expiry.
- Reconcile expired countdowns with the backend.
- Use monotonic elapsed time for local presentation,
  not browser-local time as authoritative server time.

Demo clock advancement must remain restricted to
authorized simulated sessions.

Person 2 and Person 5 must coordinate shared clock
state and invalidation with the Person 1 controls.

Cross-component countdown synchronization has not
yet been verified in the consolidated application.

Do not introduce a competing clock service.

## 19. Validation summary

Recorded independent backend regression:
2114 passing tests.

Previous combined frontend regression:
1159 passing tests.

Additional lifecycle response tests:
36 passing tests.

Live account API workflow:
32 successful checks.

Final combined frontend regression:
682 Node.js tests and 513 React tests passed.
1195 total passing frontend tests.
ESLint, TypeScript and production build passed.
Non-fatal Vite WebSocket port warnings were observed.

All 13 assigned account frame structures are implemented.

Existing foundation components and demonstration controls
are preserved and regression-tested.

No additional visual redesign is planned.

Full five-member integration, production account routing,
shared clock synchronization and genuine Midnight workflow
acceptance remain outside the verified independent scope.

## 20. Final independent visual review

Desktop browser screenshots were reviewed for the existing
foundation frontend and new account preview components.

The visual design remains consistent with the shared
DeepProof dark theme and branding.

A mobile preview at 390 x 844 was also reviewed.

No blocking visual defects were identified in the
screenshots inspected.

The isolated Person 1 demo backend does not provide the
complete consolidated request-management workflow.
The dashboard displayed its request retrieval error state.

Account preview data remains fictional.
Production routing and authentication must be connected
by the designated frontend integration owner.

Preview-only toolbars and workflow checkpoints must not
be included in the production account workflow.

Shared layout and router amendments require review
during consolidated frontend integration.

No additional visual redesign is required for this
independent handover.
