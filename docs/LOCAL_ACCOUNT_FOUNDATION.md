# DeepProof ? Local Account Foundation

## 1. Purpose

The standalone account foundation provides an independently
runnable backend for account, device and circle onboarding.

It supports local frontend development without requiring
the complete consolidated DeepProof application.

Application entry point:

    app.account_main:app

This entry point does not replace the shared application.

## 2. Components

Account authentication:

- app/account_service.py
- app/account_api.py

Device onboarding:

- app/device_onboarding_service.py
- app/device_approval_service.py
- app/account_identity_service.py
- app/circle_device_trust.py
- app/device_api.py

Circle onboarding:

- app/circle_onboarding_schema.py
- app/circle_onboarding_service.py
- app/circle_api.py

Standalone application:

- app/account_main.py

## 3. Integration documentation

Use the following documents for detailed API contracts:

- ACCOUNT_AUTHENTICATION_INTEGRATION.md
- ACCOUNT_DEVICE_INTEGRATION.md
- CIRCLE_ONBOARDING_INTEGRATION.md
- MIDNIGHT_CREDENTIAL_V1_INTEGRATION.md

The existing account session security implementation has
been strengthened since the initial documentation was written.

## 4. Local environment

Use the repository's existing Python virtual environment
and installed project dependencies.

Run commands from the repository root.

Use a separate PowerShell terminal for the backend server.

Activate the environment:

    .\.venv\Scripts\Activate.ps1

Create a new isolated testing directory:

    $testDirectory = Join-Path $env:LOCALAPPDATA ("DeepProof\AccountTesting\" + [guid]::NewGuid().ToString())

    New-Item -ItemType Directory -Path $testDirectory -Force | Out-Null

Configure the database and authentication mode:

    $env:DEEPPROOF_DB_PATH = Join-Path $testDirectory "account-test.db"

    $env:DEEPPROOF_DEMO_AUTH = "0"

The database path must not point to an existing demo
or consolidated application database.

Use synthetic test accounts only.

Do not use OneDrive-synchronized storage for private
device keys, credentials or sensitive account databases.

## 5. Start the application

Start a fresh local server process:

    python -m uvicorn app.account_main:app --host 127.0.0.1 --port 8000

The server must run with a zero demo clock offset.

Do not expose this prototype server to the public internet.

Health endpoint:

    http://127.0.0.1:8000/api/health

Swagger:

    http://127.0.0.1:8000/docs

OpenAPI:

    http://127.0.0.1:8000/openapi.json

Expected health response:

    {
      "status": "ok",
      "mode": "account",
      "scope": "account-foundation"
    }

The application exposes 22 HTTP operations:

- 6 account authentication operations.
- 8 account device and approval operations.
- 7 circle onboarding operations.
- 1 health operation.

## 6. Stop the application

Press Ctrl+C in the backend server terminal.

After shutdown, remove the terminal-specific settings:

    Remove-Item Env:DEEPPROOF_DB_PATH -ErrorAction SilentlyContinue

    Remove-Item Env:DEEPPROOF_DEMO_AUTH -ErrorAction SilentlyContinue

Retain or dispose of synthetic databases according to
the local testing requirements.

Never delete a database that is in active use.

## 7. Frontend development

The frontend should communicate with the backend through
the agreed shared API client.

For local Vite development, a development proxy may
forward API requests to:

    http://127.0.0.1:8000

Shared authentication state, API routing and browser
credential persistence must be coordinated with the
frontend integration owner.

Do not introduce an independent authentication system.

Device registration and recognition return a replacement
access token. The frontend must replace its previous token.

The previous session must not be reused.

After state-changing operations, retrieve the authoritative
onboarding state from the backend.

Use GET /api/account/onboarding-status.

Do not assume that a successful registration or membership
approval automatically grants verification access.

## 8. Session security

Central session validation now checks the availability
and ownership of any associated registered device.

Bound sessions are refused when:

- The device association is inconsistent.
- The device is compromised.
- The device is revoked.
- The recognition credential is missing.
- The recognition credential has been revoked.

Relevant errors:

- DEVICE_BINDING_INVALID: HTTP 403.
- DEVICE_UNAVAILABLE: HTTP 403.
- UNAUTHENTICATED: HTTP 401.

Account-only sessions remain available for authentication
and recovery.

A newly registered suspended device can access permitted
onboarding services without receiving verification trust.

Explicit compromise reporting revokes associated sessions
and device recognition credentials.

Central validation additionally refuses unavailable devices
even if a stored session was not explicitly revoked.

Logout remains idempotent.

## 9. Timestamp handling

Existing second-precision UTC trust timestamps are preserved.

Trust history transitions require strictly increasing
effective timestamps.

Operations that conflict within the same UTC second may
return:

    HTTP 409
    TRUST_EVENT_TIME_CONFLICT

The frontend should display the conflict accurately
and permit an appropriate retry.

Do not fabricate future timestamps or advance the
demo clock to resolve account-mode conflicts.

The failed operation must not be represented as successful.

A same-second compromise report is not immediately effective
until a subsequent report succeeds.

This security limitation requires resolution or explicit
release acceptance during shared integration.

The current standalone application is intended for
a separate process with no demo clock manipulation.

## 10. Midnight integration boundary

The existing credential registry accepts membership
identities created through account onboarding.

The following existing internal functions remain available:

- issue_credential_v1
- replace_credential_v1
- get_member_credential
- get_credential_by_id

Credential issuance supports a caller-owned database
transaction.

Private witness management and provisioning eligibility
remain the responsibility of the Midnight provisioning
implementation.

No public credential issuance endpoint has been added.

Registry compatibility is not evidence of successful
Midnight proof generation or policy authorization.

Verification-ready foundation status must not be treated
as permission to bypass credential-dependent policy checks.

## 11. Verified test evidence

Circle onboarding package:

- 1712 tests passed in the complete repository regression.

Central session security:

- 8 new security tests passed.
- 145 account, device and circle compatibility tests passed.

Timestamp conflict handling:

- 4 new regression tests passed.

Standalone application:

- 5 new application tests passed.

Credential compatibility:

- 4 new account credential compatibility tests passed.
- 103 existing credential registry tests passed.

Live localhost smoke test:

- Server startup succeeded.
- Isolated database path was verified.
- Demo authentication was disabled.
- Demo clock offset was zero.
- Swagger and OpenAPI loaded successfully.
- 15 smoke test checks passed.
- Real-clock account and device onboarding succeeded.
- Circle creation and invitation acceptance succeeded.
- Membership and device approval succeeded.
- Circle directory retrieval succeeded.
- Compromise reporting invalidated the affected session.
- The administrator session remained available.
- Server shutdown completed successfully.

The existing Starlette TestClient deprecation warning
remains non-blocking.

## 12. Remaining shared integration responsibilities

The standalone account foundation does not include the
complete request verification application.

Remaining integration work includes:

- Shared application authentication and router mounting.
- Circle-aware identity and authorization integration.
- Shared React authentication and onboarding routing.
- Browser recognition credential persistence.
- Midnight credential provisioning and eligibility.
- Corroborator role and policy integration.
- Request, challenge, decision and corroboration integration.
- Cardano receipt integration.
- Consolidated acceptance testing.
- Resolution or release acceptance of known timing limitations.

The prototype uses server-managed device signing keys.
It is not hardware-backed browser device attestation.

Email verification, advanced recovery and production
deployment hardening remain outside the agreed local
prototype scope.

Do not include actual databases, passwords, access tokens,
private keys or private witnesses in handover packages.
