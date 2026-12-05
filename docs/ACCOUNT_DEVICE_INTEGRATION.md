# DeepProof Account Device Integration

## 1. Scope

Account-enrolled device registration, returning-device recognition,
circle-specific approval, controlled activation, authenticated identity
resolution and compromise reporting.

The seeded demonstration workflow remains separate.

Server-held Ed25519 keys simulate registered device signing.
They do not establish hardware-backed device possession.

## 2. Backend modules

- app/device_onboarding_schema.py
- app/device_onboarding_service.py
- app/circle_device_trust.py
- app/device_approval_service.py
- app/account_identity_service.py
- app/device_api.py

Existing account, database and signing modules have been extended.

## 3. Authentication

All account-device endpoints require:

    Authorization: Bearer <account-access-token>

Device registration and returning-device recognition rotate the
session token while preserving its original expiry.

The frontend must replace its previous token with the returned
accessToken. The previous token becomes invalid.

Account-only authentication does not grant verification access.

## 4. Device registration

POST /api/account/devices/register

Request:

    {
      "deviceName": "My Phone",
      "deviceType": "mobile"
    }

Supported types: mobile, tablet, desktop, laptop, other.

Successful response: HTTP 201.

Returns the device record, public key, replacement accessToken,
tokenType, expiresAt and deviceRecognitionCredential.

The recognition credential is returned during registration.

New devices begin with global SUSPENDED status.

Registration alone does not grant verification access.

## 5. Returning-device recognition

POST /api/account/devices/bind

Request:

    {
      "deviceId": "<registered-device-id>",
      "deviceRecognitionCredential": "<recognition-credential>"
    }

Successful response: HTTP 200.

Returns accessToken, tokenType, expiresAt, device and
verificationAccessGranted.

Device ownership and credential validity are checked.

A device ID alone is not sufficient for recognition.

The recognition credential is a prototype bearer secret,
not proof of physical device possession.

## 6. Device listing

GET /api/account/devices

Response:

    {
      "devices": []
    }

Returns only devices owned by the authenticated account.

Private signing keys, credential hashes and recognition
credentials must not be returned.

## 7. Current identity

GET /api/account/identity

GET /api/auth/session

The session endpoint additionally includes account profile fields.

Identity fields:

- userId
- deviceId
- circleId
- memberId
- membershipStatus
- deviceStatus
- circleTrustStatus
- verificationAccessGranted
- simulated

Device, circle and membership fields may be null during onboarding.

One active circle per user is enforced at the identity-resolution
boundary. Membership lifecycle writes must also enforce this rule.

verificationAccessGranted represents identity and trust prerequisites.
It does not authorize a specific request, decision or corroboration.

## 8. Request device approval

POST /api/circles/{circleId}/devices/approval-request

No request body required.

The device is resolved from the authenticated session.

Active membership is required.

Duplicate pending requests return the existing request.

Rejected devices may submit a new request.
Revoked devices cannot automatically request approval again.

## 9. List pending approvals

GET /api/circles/{circleId}/devices/pending-approvals

Requires active administrator membership, APPROVE_MEMBERSHIP
permission and a currently trusted administrator device.

Response:

    {
      "circleId": "<circle-id>",
      "pendingApprovals": []
    }

Pending records contain:

- circleId
- deviceId
- memberId
- status
- requestedAt
- updatedAt
- decidedByMemberId
- userId
- fullName
- membershipStatus
- deviceName
- deviceType
- deviceStatus
- canDecide

canDecide is an advisory frontend indicator.

The actual decision endpoint independently revalidates authorization.

Compromised pending devices remain visible with canDecide false.

## 10. Approve or reject device

POST /api/circles/{circleId}/devices/{deviceId}/approval-decision

Request:

    {
      "decision": "APPROVE",
      "expectedUpdatedAt": "<pending-request-updatedAt>"
    }

Supported decisions: APPROVE and REJECT.

Requires active administrator membership, approval permission
and a currently trusted administrator device.

Self-approval of an additional administrator device is forbidden.

expectedUpdatedAt protects against stale decisions.

Approval and initial global activation occur in one transaction.

Rejection does not activate the device.

Later administrative suspension cannot be automatically reversed.

Initial circle creator bootstrap belongs to the circle creation package.

## 11. Report compromised device

POST /api/account/devices/{deviceId}/compromise

No request body required.

Authenticated accounts may report their own registered devices.

Response fields:

- device
- changed
- revokedSessions
- sessionInvalidated

The operation revokes the recognition credential and associated
account sessions in the same transaction as device compromise.

If sessionInvalidated is true, clear the frontend session
and return to the sign-in workflow.

Other owned devices remain unaffected.

Historical public keys and previous trust records are preserved.

## 12. Internal identity interfaces

Module: app.account_identity_service

    resolve_account_identity(
        *,
        token,
        connection=None
    )

    require_verification_identity(
        *,
        token,
        circle_id,
        connection=None
    )

The second function requires a bound device, active membership
in the specified circle and combined current device trust.

Security-sensitive writes must revalidate authorization inside
the authoritative workflow transaction.

## 13. Current and historical trust

Module: app.circle_device_trust

    is_circle_device_trusted_now(
        *,
        circle_id,
        member_id,
        user_id,
        device_id,
        connection=None
    )

    is_circle_device_trusted_at(
        *,
        circle_id,
        member_id,
        user_id,
        device_id,
        checked_at,
        connection=None
    )

checked_at must be a timezone-aware datetime.

Combined trust requires matching identities, applicable active
membership, circle-specific approval and global device trust.

Historical trust and current trust are separate results.

Missing or inconsistent authoritative history is an error.

Historical trust does not independently establish signature
validity or prove that a claimed signing timestamp is genuine.

## 14. Signing compatibility

The existing sign_as_device signature and canonical payload
format are preserved.

Account-enrolled devices additionally require circle-specific
trust and a non-revoked recognition credential.

The calling workflow must authenticate the identity and validate
the request, action and policy.

No generic signing HTTP endpoint is exposed.

## 15. Error handling

- 401: Missing, expired or revoked account session.
- 403: Insufficient membership, device trust or permission.
- 404: Unavailable or inaccessible record.
- 409: Conflicting or stale state.
- 413: Oversized request body.
- 422: Invalid request.
- 429: Rate limit exceeded.
- 503: Account mode unavailable or dependency failure.

Errors use detail.code and detail.message.

Do not blindly retry device registration, session rotation
or approval decisions after an uncertain response.

Refresh authoritative state before deciding whether to retry.

## 16. Integration boundaries

Router factory:

    app.device_api.create_device_router()

The router has been tested using isolated FastAPI applications.

Do not mount it into the shared application until account
authentication and verification adapters are correctly integrated.

Person 2:
Account sessions, onboarding routing, replacement tokens
and account-device HTTP contracts.

Person 3:
Authoritative account identity, circle-specific trust,
direct decision authorization and historical verification.

Person 4:
Historical circle trust for corroboration and receipt
verification, separately from signature validity.

Person 5:
Membership-bound credential eligibility and automatic
credential provisioning integration.

Device approval does not independently issue a Midnight credential.

## 17. Validation

Full backend regression:

- 1590 tests passed.
- Zero failed tests.
- One existing Starlette TestClient deprecation warning.
- Execution time: 232.70 seconds.

Device HTTP regression: 38 tests passed.

## 18. Known limitations

- Endpoint names and permission mappings require team confirmation.
- Safe browser recognition credential persistence remains outstanding.
- Do not store recognition secrets in logs or shared documents.
- Server-held signing keys are not hardware-backed.
- Private key storage requires protection before real use.
- Rate limiting is process-local.
- Shared verification and receipt adapters remain outstanding.
- Actual circle creation and membership lifecycle remain outstanding.
- Account and demonstration clock isolation requires integration checks.
- Historical records are not independently tamper-proof.
- Membership lifecycle writes must enforce one active circle per user.

This package is intended for controlled local testing with synthetic
accounts and data, not public production deployment.
