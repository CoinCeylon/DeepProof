# DeepProof Account Authentication Integration

## 1. Ownership and implementation status

Person 1 owns the account authentication foundation.

Implemented components:

- Persistent account registration.
- Email uniqueness and normalization.
- Argon2id password hashing.
- Email and password authentication.
- Persistent account session management.
- Session expiry and revocation.
- Profile name editing.
- Password changes.
- Session invalidation after password changes.
- Basic authentication request throttling.
- Account request body size limits.
- Sanitized account validation responses.
- Registered-account demo reset protection.

The account router is independently implemented.

Shared application mounting and trusted device session
integration remain separate integration tasks.

## 2. Modules

app/account_schema.py
Persistent account credentials and session schema.

app/password_security.py
Password validation and Argon2id hashing.

app/account_service.py
Authoritative account operations.

app/account_api.py
FastAPI account authentication router.

app/auth_rate_limit.py
Process-local authentication rate limiter.

app/database.py
Existing database initializer with additive account tables.

## 3. Register account

POST /api/auth/register

Request:

    {
      "fullName": "Example User",
      "email": "example@example.test",
      "password": "Example-Test-Password",
      "confirmPassword": "Example-Test-Password"
    }

Successful status: HTTP 201

Registration creates the account but does not automatically
create an authenticated session or grant trusted-circle access.

## 4. Login

POST /api/auth/login

Request:

    {
      "email": "example@example.test",
      "password": "Example-Test-Password"
    }

Successful status: HTTP 200

Response:

    {
      "accessToken": "<opaque bearer token>",
      "tokenType": "Bearer",
      "expiresIn": 3600,
      "userId": "usr_<UUID>",
      "fullName": "Example User",
      "email": "example@example.test",
      "emailVerified": false,
      "deviceId": null,
      "circleId": null,
      "simulated": false
    }

The frontend must not log the access token.

For the prototype, keep bearer tokens in application memory.

Do not put tokens in URLs or persistent browser storage.

## 5. Current account session

GET /api/auth/session

Required header:

    Authorization: Bearer <accessToken>

Successful status: HTTP 200

Response contains account identity fields without issuing
another token.

## 6. Logout

DELETE /api/auth/session

Required header:

    Authorization: Bearer <accessToken>

Successful response:

    {
      "signedOut": true
    }

The corresponding session is revoked.

The frontend must discard its local authentication state.

## 7. Edit profile

PATCH /api/auth/profile

Required header:

    Authorization: Bearer <accessToken>

Request:

    {
      "fullName": "Updated Example User"
    }

Successful status: HTTP 200

Response contains the updated account identity.

Only the authenticated account's name can be changed.

Email changes, role changes, device changes and membership
changes are not supported by this endpoint.

## 8. Change password

POST /api/auth/change-password

Required header:

    Authorization: Bearer <accessToken>

Request:

    {
      "currentPassword": "Example-Test-Password",
      "newPassword": "Example-Replacement-Password",
      "confirmPassword": "Example-Replacement-Password"
    }

Successful response:

    {
      "passwordChanged": true,
      "signInRequired": true
    }

All existing sessions belonging to that account are revoked.

The frontend must clear its authentication state and direct
the user to the login screen.

Other users' sessions are unaffected.

## 9. Account security rules

- Email addresses are normalized to lowercase.
- Email uniqueness is enforced by the database.
- Password length is between 15 and 256 characters.
- Passwords are not trimmed or silently truncated.
- Passwords use Argon2id with independent random salts.
- Raw passwords are not stored.
- Only SHA-256 digests of session tokens are stored.
- Session lifetime is 3600 seconds.
- Authentication timing uses real UTC time.
- Demo clock advancement does not extend account sessions.
- Password changes increment the authentication version.
- Unknown emails and incorrect passwords use the same
  login error code.
- Unexpected request fields are rejected.
- Account POST and PATCH bodies are limited to 16384 bytes.
- Account responses must not be cached.
- Basic throttling is process-local and intended for the
  single-process local prototype.

## 10. Errors

Independent router error structure:

    {
      "detail": {
        "code": "INVALID_CREDENTIALS",
        "message": "Invalid email or password."
      }
    }

Expected HTTP status codes:

201 - Account created
200 - Operation successful
401 - Authentication missing, invalid, expired or revoked
403 - Incorrect current password
409 - Email already registered
413 - Request too large
422 - Invalid input
429 - Authentication rate limit reached
503 - Dependency or account environment unavailable

Shared application error-envelope compatibility must be
confirmed during Person 2 integration.

## 11. Account and verification identity separation

An authenticated account alone must not be considered
an authenticated trusted verification device.

Until onboarding is implemented:

    deviceId = null
    circleId = null

Account sessions must not authorize:

- Request creation requiring a trusted verification identity.
- Signed sender decisions.
- Corroboration.
- Circle administration.
- Device trust approval.
- Credential-dependent proof operations.

These require the subsequent authoritative device,
membership and circle-specific trust integration.

## 12. Demo isolation

Existing seeded demonstration users remain independent
of password-authenticated accounts.

Account operations are refused when local demonstration
authentication is enabled or the configured database is
the dedicated demonstration database.

Demo reset refuses database replacement if registered
account credentials exist in the inspected backup.

The reset operation remains an offline administrative
operation requiring all backend processes to be stopped.

## 13. Router integration

Independent account router factory:

    from app.account_api import create_account_router

Mounting in a FastAPI application:

    application.include_router(create_account_router())

Database initialization must be completed before use.

The existing shared authentication dependencies must not
be replaced without coordinating with their owners.

## 14. Deferred and remaining work

- Shared application authentication integration.
- Device registration and account-session device binding.
- Circle-specific current and historical device trust.
- Circle creation, invitations and membership approval.
- Credential provisioning integration.
- Frontend integration.
- Email verification delivery.
- Forgotten-password recovery.
- Production-grade distributed throttling and deployment.
- Storage protection review before real credentials are used.

This implementation does not claim browser-held signing
keys, verified email ownership, production deployment
readiness or complete trusted verification authorization.

Use synthetic accounts in the current local prototype.
