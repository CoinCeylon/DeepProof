> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../../README.md#testing-and-validation) and [current limitations](../../README.md#security-audit-and-limitations).

# DeepProof — Person 1 Authentication and Frontend Integration

## 1. Ownership and scope

Person 1 provides the implemented account components,
foundation services, account lifecycle services, device
services and independently validated backend.

Nethara owns consolidated frontend routing, shared
authentication integration and mounting the assigned
pages into the main application.

Independent preview entry points are intentional
development and testing interfaces.

They must not become production navigation destinations.

The existing frontend integration document remains
applicable and should be read alongside this supplement.

## 2. Release references

Validated frontend implementation and browser corrections:

05b712ae11cdf78743ac139575fb5ca25ea0e709

Backend:

94db7831468b97f38023579330c3b1e1231ab854

Branches:

- feature/person1-frontend-integration
- feature/person1-circle-onboarding

## 3. Required frontend components

Account onboarding:

- AccountSignUpPage
- AccountLoginPage
- AccountRegisterDevicePage
- AccountCircleChoicePage
- AccountCircleForms
- AccountInviteMembersPage

Account management:

- AccountCircleManagement

Existing foundation:

- CircleManagement
- VerificationRules
- GlobalDemoClock
- GlobalDemoControls

Preserve the shared component library and design system.

Do not import the preview wrappers into production routes.

## 4. Proposed route mapping

These are integration proposals, not claims that all
routes are currently mounted.

| Route | Responsibility |
|---|---|
| / | Public homepage |
| /signup | Account registration |
| /login | Real account login |
| /onboarding/register-device | Device registration |
| /onboarding/circle | Create or join circle selection |
| /onboarding/circle/create | Create trusted circle |
| /onboarding/circle/join | Accept invitation |
| /onboarding/status | Authoritative onboarding status |
| /dashboard | Verification-ready dashboard |
| /circle/members | Circle members and approvals |
| /circle/devices | Registered devices and approvals |
| /circle/invite | Invite members |
| /circle/rules | Verification Rules |
| /profile | Profile and settings |

Coordinate final route names with the shared router
and Person 5 page ownership.

Preserve public homepage access and signed-out
redirects from protected routes.

Keep demonstration login explicitly distinguished
from real account login.

## 5. Authoritative account API services

Use the existing services rather than creating
duplicate request implementations.

Source files:

- src/services/accountRegistrationApi.ts
- src/services/accountLifecycleApi.ts
- src/services/accountFoundationApi.ts
- src/services/accountDeviceApi.ts
- src/types/accountFoundation.ts
- src/utils/accountFoundationValidators.ts

Use the existing shared ApiClient.

The service factories receive the shared client
and should remain stable during a session.

Pass cancellation signals to supported operations.

The backend is authoritative for account identity,
circle membership, device status and eligibility.

## 6. Authentication lifecycle

### Account registration

POST /api/auth/register

Registration creates the account.

Do not treat registration alone as successful
authentication or completed onboarding.

Use the normal login operation afterwards.

### Account login

POST /api/auth/login

Install the returned access token through the
shared authentication provider.

Retrieve authoritative session and onboarding
information before selecting the next route.

GET /api/auth/session

GET /api/account/identity

GET /api/account/onboarding-status

### Device registration

POST /api/account/devices/register

The response includes a newly issued access token,
device information and device recognition credential.

Replace the previous access token.

Retain the recognition credential securely according
to the agreed returning-device implementation.

Registration does not establish trusted circle
device status or verification access.

### Returning-device binding

POST /api/account/devices/bind

Use the registered device identifier and its
existing device recognition credential.

Install the replacement access token returned
by the backend.

The binding response does not issue a new
recognition credential.

Preserve the existing credential unless the
authoritative contract explicitly changes.

Refresh identity and onboarding status.

### Logout

DELETE /api/auth/session

Clear the active authenticated session.

Cancel outstanding session-scoped operations.

Clear protected data and reset shared session state.

Navigate to the appropriate signed-out route.

## 7. AuthContext integration requirements

The existing shared frontend context supports
simulated demonstration identities.

Do not coerce real accounts into simulated:true.

Support the real account identity contract with
simulated:false and the corresponding authoritative
account, circle and device properties.

Keep the authentication provider as the single
owner of the active session and access token.

The shared API client must read the current token
rather than retaining an obsolete token.

For device registration, binding, logout, identity
replacement and invalidation, coordinate:

1. Access-token replacement or clearing.
2. Cancellation of obsolete session requests.
3. Session version advancement.
4. Protected component remounting.
5. Authoritative identity and onboarding refresh.
6. Navigation to the appropriate permitted route.

Preserve the existing sessionVersion and
sessionSignal isolation mechanisms.

Do not retain protected data from an earlier
identity or invalidated session.

Do not expose access tokens or recognition
credentials in URLs, screenshots or logs.

Do not place secret credentials in VITE_ variables.

Credential persistence and browser security must
be agreed with the shared authentication owner.

## 8. Authentication and verification guards

Authentication and verification readiness
are separate conditions.

An authenticated account may still require
device registration or membership approval.

Onboarding routes must be available to an
authenticated but not verification-ready account.

Verification workflows must additionally require
authoritative verificationAccessGranted.

Do not infer readiness from the existence of
a user identifier, circle identifier or device.

Do not automatically send every authenticated
account to the Dashboard.

Use the authoritative onboarding status to
select the appropriate next screen.

Preserve signed-out protected-route exclusion.

## 9. Authoritative onboarding states

| State | Proposed destination or action |
|---|---|
| DEVICE_REGISTRATION_REQUIRED | Register device |
| CIRCLE_REQUIRED | Create or join circle |
| MEMBERSHIP_PENDING | Onboarding status |
| MEMBERSHIP_REJECTED | Status and allowed recovery |
| DEVICE_APPROVAL_REQUIRED | Device approval action |
| DEVICE_APPROVAL_PENDING | Onboarding status |
| DEVICE_APPROVAL_REJECTED | Status and allowed recovery |
| DEVICE_UNAVAILABLE | Status and permitted device recovery |
| VERIFICATION_READY | Dashboard |

Use backend-provided capability flags for
the available actions.

Do not invent approval privileges or assume
that successful membership approval also
establishes trusted device status.

Coordinate the Onboarding Status page with
its assigned owner.

## 10. Circle management and session safety

Use the account circle service for member,
device and permission information.

Use server-provided permissions and capability
flags for invitations and approval actions.

Use exact expectedUpdatedAt values for approval
decisions where required by the contract.

Do not automatically retry uncertain mutations.

Reconcile authoritative state when a mutation
may have succeeded but its response was lost.

Reporting the current device as compromised
can invalidate the active session.

Handle the result outside the invalidated
protected layout where necessary.

Reporting another owned device does not
automatically imply current-session invalidation.

Follow the backend response and refresh
authoritative state.

Do not treat every HTTP 403, validation failure
or dependency failure as an expired session.

For HTTP 401 and uncertain session outcomes,
coordinate authoritative session reconciliation.

## 11. Canonical membership contract

Membership status: ACTIVE

Required role: MEMBER

Required permission: CORROBORATE_REQUEST

Membership approval permission: APPROVE_MEMBERSHIP

Eligibility remains circle-specific.

Device trust, policy requirements, credential
readiness and applicable exclusion rules
remain separate restrictions.

Previously accepted historical evidence must
not be rewritten by current membership changes.

P2 and P4 have agreed to these definitions
in the team discussion.

The proposed shared HTTP Idempotency-Key
mechanism belongs to the submission workflow.

Use the final submission-owner contract and
error mappings during consolidation.

Do not introduce another independent
Person 1 submission-idempotency mechanism.

## 12. Demonstration clock

Reuse the shared ServerClockSnapshot and
useServerCountdown infrastructure.

Backend time is authoritative for expiry.

Local countdown progression is presentation
only and must not determine backend acceptance.

After a successful demonstration time advance,
refresh the authoritative time snapshot and
invalidate affected request and challenge data.

Coordinate cross-page countdown synchronization.

Reset relevant cached state on session changes.

Do not expose demonstration time mutation
controls in normal real-account flows.

## 13. Dependencies and configuration

Use the supplied frontend package.json and
package-lock.json as the dependency authority.

From the frontend directory:

    npm ci

The implementation uses React, TypeScript,
React Router, Vite and the existing component
and icon dependencies.

No additional package installation is required
solely for this documentation supplement.

Inspect vite.config.ts or the actual consolidated
Vite configuration before changing API proxy settings.

The local frontend currently attempts to proxy
API requests to 127.0.0.1:8000.

A compatible backend must be running at the
configured target for normal API-backed screens.

ECONNREFUSED indicates an unavailable configured
backend, not by itself a frontend regression.

The independent live account validation script
uses a disposable account backend at:

    http://127.0.0.1:8011

These are separate local development targets.

Do not assume that the account-only backend
provides every demonstration or consolidated API.

Use the existing backend environment configuration.

No new secret environment variables are introduced
by this frontend documentation supplement.

Any deployment-specific configuration remains
the responsibility of the consolidated environment.

## 14. Development preview entry points

Run:

    npm run dev -- --port 5174 --strictPort

Independent preview paths:

- /account-preview.html
- /account-circle-preview.html
- /foundation-preview.html

Preview account records are fictional.

Preview toolbar controls, role selectors and reset
buttons are development-only.

Do not mount them into the main production router
or expose them as production authentication.

## 15. Final independent validation

Backend regression: 2114 passed.

Frontend Node.js regression: 682 passed.

Frontend React regression: 513 passed.

Frontend standard regression total: 1195 passed.

Live account HTTP integration: 32/32 passed.

Final Playwright browser regression: 44/44 passed.

TypeScript: passed.

ESLint: passed.

Production build: passed before the test-only
browser corrections.

The four initial Playwright failures were resolved
through test fixtures and assertion corrections.

Final browser test changes:

- tests/browser/harness.tsx
- tests/browser/layout.spec.ts

The signed-out protection assertion verifies
absence of the protected layout, primary navigation,
Dashboard heading and protected main content.

The Circle test verifies rendered fixture records.

The theme tests verify the actual dark-theme
background and navigation styling.

No production application code was changed
by these browser test corrections.

The browser suite uses isolated test fixtures.
It is not full production browser acceptance.

## 16. Remaining consolidated acceptance

The integration owner should verify:

- Real account signup and login through normal routes.
- Device registration and replacement-token handling.
- Returning-device recognition and binding.
- Create-circle and join-circle navigation.
- Membership and device approvals.
- Verification readiness redirects.
- Real-account Circle Management.
- Current-device compromise and session invalidation.
- Person 5 onboarding and profile integration.
- Shared verification rules and clock synchronization.
- Complete request, corroboration and receipt workflows.
- Absence of development preview controls in production.

The team has reported a successful genuine Midnight
corroboration integration test involving P1, P2,
P3 and P5.

That result is team-reported integration evidence,
not an independently executed Person 1 acceptance test.

Complete five-member browser acceptance remains
a separate consolidated responsibility.


## 17. Shared implementation extension points

The existing authentication implementation is located in:

- src/context/AuthContext.ts
- src/context/AuthProvider.tsx
- src/types/auth.ts
- src/services/authService.ts
- src/services/apiClient.ts
- src/routes/AuthGuards.tsx
- src/routes/AppRouter.tsx

AuthContext.ts defines the existing shared context.

AuthProvider.tsx owns the active demonstration
session, token, expiration and cancellation scope.

The provider currently implements:

- selectIdentity
- refreshIdentity
- signOut
- Session-scoped API client
- Session expiration
- Concurrent session-operation protection
- Stale-response rejection
- Session cancellation and version changes

Preserve these mechanisms when extending the
provider for real account authentication.

The current AuthIdentity type requires
simulated:true and a non-null deviceId.

Introduce an appropriate distinction between
demo and real account identities.

Real accounts may have a null deviceId before
registration and a null circleId before onboarding.

Update consumers safely instead of bypassing
the type system with unsafe assertions.

Extend the shared provider with account login,
device registration and device binding operations
using the existing account lifecycle services.

Keep demo session selection separate from account
authentication.

Dispatch identity refresh and logout according
to the active session mode.

The current demo identity refresh behaviour
must not be blindly applied to account errors.

Account authorization failures must follow
the authoritative account API contract.

Preserve concurrent-operation protection and
reject stale responses after session replacement.

Use the real token expiration information returned
by the corresponding login or device operation.

Avoid partially installing a replacement session.

Do not allow an obsolete operation to clear
or overwrite a newer authenticated session.

Preserve the existing ProtectedRoute mechanism:

    <Outlet key={sessionVersion} />

Introduce an additional verification-readiness
guard for protected verification workflows.

The current RootRedirect and PublicOnlyRoute
default authenticated users to the Dashboard.

These behaviours require reconciliation with the
public homepage and authoritative onboarding flow.

The proposed homepage route is not currently
implemented by this Person 1 router.

The consolidated homepage remains subject to
the assigned frontend implementation.

## 18. Shared API client requirements

The existing createApiClient factory accepts:

- A dynamic access-token provider.
- An optional fetch implementation.

Its request interface supports:

- HTTP method.
- Request body.
- Authentication requirement.
- Expected HTTP status.
- AbortSignal.
- Response decoder.

Preserve the existing relative /api/ path
restrictions and Bearer authentication.

The client currently uses:

- credentials: omit
- cache: no-store
- redirect: error

Registration and login requests must use
their existing unauthenticated service options.

The shared provider adds session-scope cancellation
and stale-response checks around the API client.

Preserve those checks during consolidation.

The current API client does not expose a general
custom request-header option.

If the proposed Idempotency-Key submission contract
is adopted, extend the shared request interface in
coordination with the submission owners.

Do not change the behaviour of existing requests
that do not supply an idempotency key.

The frontend must use the final consolidated
submission retry and conflict mappings.

## 19. Confirmed local configuration

The current vite.config.ts specifies:

- Host: localhost
- Default frontend port: 5173
- Strict port selection: enabled
- API proxy target: http://127.0.0.1:8000
- Proxy changeOrigin: true

The independent preview command overrides the
frontend port to 5174.

The current proxy target is configured directly
in vite.config.ts rather than through a required
VITE_ environment variable.

The isolated live account integration script
targets port 8011.

Use a compatible consolidated backend when
testing the integrated application.

The standard frontend API client does not require
a separate public API secret.

All dependency versions remain governed by
package.json and package-lock.json.

## 20. Validation evidence and release boundary

The final corrected browser execution completed
with 44 passing tests and exit code zero.

The browser correction commit is:

05b712ae11cdf78743ac139575fb5ca25ea0e709

The browser validation log is:

person1-browser-final-20261204-215827.txt

The previous 40/44 and 42/44 executions are
superseded by the final corrected regression.

The original application source remains unchanged
by the browser test corrections.

Documentation commits after this validated commit
do not represent additional application changes.

The final handover package must include this
supplement, the original integration documentation
and the corrected browser validation evidence.

Full consolidated application acceptance remains
the responsibility of the integration team.
