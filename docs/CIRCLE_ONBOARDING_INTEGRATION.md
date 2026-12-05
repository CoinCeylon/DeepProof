# DeepProof ? Account Circle Onboarding Integration

## 1. Purpose

This document describes the account-mode circle onboarding
implementation maintained by Person 1.

It extends the existing account authentication and device
onboarding packages.

Related documentation:

- ACCOUNT_AUTHENTICATION_INTEGRATION.md
- ACCOUNT_DEVICE_INTEGRATION.md
- MIDNIGHT_CREDENTIAL_V1_INTEGRATION.md

## 2. Implementation files

- app/circle_onboarding_schema.py
- app/circle_onboarding_service.py
- app/circle_api.py
- app/database.py

Regression tests:

- tests/test_circle_onboarding_schema.py
- tests/test_circle_onboarding_service.py
- tests/test_circle_api.py

## 3. Scope

Supported operations:

- Create a circle.
- Establish the creator's initial administrator membership.
- Establish the creator's initial registered device trust.
- Generate single-use invitations.
- Accept an invitation.
- Submit a membership application.
- Approve or reject membership applications.
- Retrieve authoritative onboarding status.
- Retrieve pending membership applications.
- Retrieve circle members and circle devices.

Membership approval and device approval are separate operations.

Phase 1 permits one active circle per account.

The database architecture retains separate circle identities
and membership identities.

## 4. Authentication

All circle endpoints require a valid account access token.

Send the access token using:

    Authorization: Bearer ACCESS_TOKEN

The server derives the authenticated user and registered
device from the session.

The frontend must not supply an alternative user identity
to bypass authentication.

Account-only sessions may retrieve their onboarding status
but cannot create circles or accept invitations.

Administrator operations require an active membership,
a currently trusted device and the required permissions.

Demo authentication must remain isolated from account mode.

## 5. HTTP endpoints

| Method | Endpoint | Success |
| --- | --- | --- |
| POST | /api/circles | 201 |
| POST | /api/circles/{circleId}/invitations | 201 |
| POST | /api/circles/invitations/accept | 201 |
| GET | /api/account/onboarding-status | 200 |
| GET | /api/circles/{circleId}/membership-applications | 200 |
| POST | /api/circles/{circleId}/membership-applications/{applicationId}/decision | 200 |
| GET | /api/circles/{circleId} | 200 |

These endpoints are implemented and tested in an isolated
FastAPI application.

Shared application mounting and route compatibility require
coordination with the application integration owner.

## 6. Create circle

Endpoint:

    POST /api/circles

Request:

    {
      "circleName": "Family Circle"
    }

Requirements:

- Authenticated account.
- Registered and bound device.
- Available device recognition credential.
- No active circle.
- No pending membership application.
- Circle name contains 1 to 100 printable characters
  after service-level normalization.

Successful response contains:

- circle
- membership
- identity

The circle object contains:

- circleId
- circleName
- createdByUserId
- createdAt

The creator receives MEMBER and CIRCLE_ADMIN roles.

The initial registered device is activated and receives
circle-specific trust within the same transaction.

The operation does not grant unrelated policy privileges.

Historical membership and device trust records are retained.

## 7. Generate invitation

Endpoint:

    POST /api/circles/{circleId}/invitations

No request body is required.

The administrator must have INVITE_MEMBER permission.

Successful response contains:

- invitationId
- circleId
- invitationCode
- createdAt
- expiresAt
- status

The status is ISSUED.

Invitation codes:

- Generated using cryptographically secure randomness.
- Contain 43 URL-safe characters.
- Expire after 24 hours.
- Can be consumed only once.
- Are manually shared.
- Are stored as SHA-256 hashes in the database.

The plaintext code is returned at creation.

Do not log invitation codes or place them in URLs.

Unused invitations are rejected if the issuer loses
the required administrator role or permission.

Expiration uses real account time, not the demo clock.

## 8. Accept invitation

Endpoint:

    POST /api/circles/invitations/accept

Request:

    {
      "invitationCode": "BACKEND_GENERATED_CODE"
    }

Requirements:

- Valid authenticated account and registered device.
- No existing active circle.
- No pending membership application.
- Valid, unexpired and unused invitation.
- Invitation has not been revoked.
- Authorized invitation issuer.
- No existing membership in the destination circle.

Successful response contains:

- application
- verificationAccessGranted

The application contains:

- applicationId
- invitationId
- circleId
- userId
- deviceId
- status
- submittedAt
- updatedAt
- decidedAt
- decidedByMemberId
- approvedMemberId

The initial application status is PENDING_APPROVAL.

Verification access remains false.

Invitation consumption and application creation occur
within one database transaction.

A failed application insertion rolls back invitation
consumption.

No active membership or device trust is created by
invitation acceptance.

## 9. Membership applications

Endpoint:

    GET /api/circles/{circleId}/membership-applications

Requires a currently trusted administrator with
APPROVE_MEMBERSHIP permission.

Response contains:

- circleId
- pendingApplications

Each pending application includes the application fields
defined above, together with:

- fullName
- deviceName
- deviceType
- deviceStatus
- canApprove
- canReject

Only pending applications are included.

The availability flags are advisory frontend controls.
The decision endpoint independently validates authorization
and the current application state.

## 10. Membership decision

Endpoint:

    POST /api/circles/{circleId}/membership-applications/{applicationId}/decision

Request:

    {
      "decision": "APPROVE",
      "expectedUpdatedAt": "APPLICATION_UPDATED_AT"
    }

Supported decisions:

- APPROVE
- REJECT

The expectedUpdatedAt value must be copied exactly from
the current application record.

It must not be generated by the frontend.

A stale or previously decided application returns
a conflict response.

Successful response contains:

- application
- membership
- verificationAccessGranted

Approval:

- Creates an ACTIVE membership.
- Assigns the ordinary MEMBER role.
- Preserves membership history.
- Does not automatically grant administrator privileges.
- Does not automatically grant corroborator privileges.
- Does not automatically trust the applicant's device.

Rejection:

- Changes the application status to REJECTED.
- Does not create an active membership.
- Preserves the application record.
- Requires a new invitation for another application.

An applicant with an unavailable or compromised original
device cannot be approved.

The administrator may reject that application so the
applicant can restart through a valid registered device.

Invitation expiry is checked at acceptance. A submitted
application does not automatically expire when its invitation
expires.

## 11. Device approval after membership approval

Reuse the existing device onboarding APIs.

Request approval:

    POST /api/circles/{circleId}/devices/approval-request

Retrieve pending approvals:

    GET /api/circles/{circleId}/devices/pending-approvals

Approve or reject a device:

    POST /api/circles/{circleId}/devices/{deviceId}/approval-decision

Decision request:

    {
      "decision": "APPROVE",
      "expectedUpdatedAt": "DEVICE_APPROVAL_UPDATED_AT"
    }

Use ACCOUNT_DEVICE_INTEGRATION.md for the full device
approval contract.

Membership and device approval must remain independent.

## 12. Onboarding status

Endpoint:

    GET /api/account/onboarding-status

Response fields:

- state
- identity
- circle
- membership
- membershipApplication
- applicationCircle
- canCreateCircle
- canJoinCircle
- canRequestDeviceApproval
- verificationAccessGranted

The circle and membership application objects may be null.

The state is derived from authoritative backend records.

| State | Frontend interpretation |
| --- | --- |
| DEVICE_REGISTRATION_REQUIRED | Register or recognize a device |
| CIRCLE_REQUIRED | Create or join a circle |
| MEMBERSHIP_PENDING | Await membership decision |
| MEMBERSHIP_REJECTED | Obtain a new invitation or create a circle if permitted |
| DEVICE_APPROVAL_REQUIRED | Request device approval |
| DEVICE_APPROVAL_PENDING | Await device decision |
| DEVICE_APPROVAL_REJECTED | Submit another permitted approval request |
| DEVICE_UNAVAILABLE | Device cannot currently be used |
| VERIFICATION_READY | Foundation-level membership and device trust requirements satisfied |

VERIFICATION_READY does not override action-specific
authorization or Midnight credential and policy requirements.

The frontend must not infer authorization solely from
a displayed success popup.

After a successful state-changing operation, retrieve
the latest onboarding status from the backend.

Do not automatically retry rejected operations.

For expired or invalid sessions, return to the
appropriate authentication flow.

## 13. Circle directory

Endpoint:

    GET /api/circles/{circleId}

Requires an active membership and a currently trusted device.

Response contains:

- circle
- currentMembership
- members
- devices
- permissions

Member records contain membership identity, roles,
permissions, membership status and display name.

Additional member fields:

- fullName
- isCurrentUser

Device directory fields:

- deviceId
- memberId
- userId
- fullName
- deviceName
- deviceType
- deviceStatus
- membershipStatus
- circleTrustStatus
- createdAt
- lastUsed
- compromisedAt
- isOwnDevice
- isCurrentDevice
- canReportCompromised

Permission flags:

- canInviteMembers
- canApproveMembership
- canApproveDevices

Global device status and circle-specific trust status
must be displayed separately when they differ.

The circle device directory includes devices with
existing circle-specific trust records.

New registered devices without circle approval records
remain accessible through the account device service.

Only device owners may report their devices compromised
through the existing account device endpoint.

## 14. Standard errors

The existing account HTTP error envelope is reused.

Example:

    {
      "detail": {
        "code": "INVALID_INVITATION",
        "message": "The invitation is invalid or unavailable."
      }
    }

Common HTTP statuses:

- 401: Invalid or expired authenticated session.
- 403: Insufficient permission, membership or device trust.
- 404: Application not available within the authorized circle.
- 409: Conflicting state or stale application version.
- 413: Request body too large.
- 422: Invalid input or unavailable invitation.
- 429: Rate limit exceeded.
- 503: Account mode or required dependency unavailable.

Relevant service error codes include:

- UNAUTHENTICATED
- DEVICE_REQUIRED
- ACTIVE_CIRCLE_EXISTS
- ACTIVE_MEMBERSHIP_REQUIRED
- TRUSTED_DEVICE_REQUIRED
- MEMBERSHIP_APPLICATION_PENDING
- MEMBERSHIP_ALREADY_EXISTS
- INVALID_INVITATION
- APPLICATION_NOT_FOUND
- MEMBERSHIP_APPLICATION_CONFLICT
- MEMBERSHIP_APPROVAL_FORBIDDEN
- INVALID_MEMBERSHIP_DECISION
- APPLICANT_DEVICE_UNAVAILABLE
- CIRCLE_PERMISSION_REQUIRED
- INVALID_INPUT
- ACCOUNT_MODE_UNAVAILABLE
- DEPENDENCY_UNAVAILABLE
- REQUEST_TOO_LARGE

Frontend messages must not depend on parsing exception text.

Use the structured error code and HTTP status.

## 15. Rate limits

The circle router currently applies local request limits.

| Operation | Requests per 60 seconds per client |
| --- | --- |
| Create circle | 10 |
| Generate invitation | 15 |
| Accept invitation | 15 |
| Membership decision | 30 |

These are local application controls.

Production-grade distributed rate limiting is outside
the current local deployment scope.

## 16. Database and security

New tables:

- circle_invitations
- membership_applications

Existing membership and device tables are reused.

The schema initializer participates in the existing
database initialization transaction.

The implementation preserves:

- Invitation consumption records.
- Membership applications and decisions.
- Membership history.
- Device trust history.
- Circle-specific membership identities.

Database write transactions protect against simultaneous
invitation consumption and membership decisions.

Only hashes of invitation bearer secrets are persisted.

Account passwords, recognition credentials and private
signing keys must never be included in frontend source,
logs, screenshots or integration packages.

Historical trust must not be replaced by current status
when validating previously recorded evidence.

## 17. Frontend integration boundaries

Person 1 retains responsibility for the backend foundation.

Relevant frontend screens:

- Create Circle.
- Invite Member.
- Join Circle.
- Membership approval waiting and rejection states.
- Device approval waiting and rejection states.
- Circle Members.
- Circle Devices.
- Administrator membership approval controls.
- Administrator device approval controls.

Final frontend screen ownership and routing must be
coordinated with the shared frontend integration owner.

The account access token must be replaced after device
registration or recognition when a replacement is returned.

The frontend must not create synthetic trust or approval
responses as an authorization fallback.

## 18. Test evidence

Completed targeted regressions:

- Circle schema and service regression: 103 passed.
- Circle HTTP regression: 26 passed.

The complete HTTP lifecycle test uses actual account,
device and circle endpoints together.

Each test environment uses an isolated temporary database.

The existing Starlette TestClient deprecation warning
does not prevent the HTTP regression from passing.

Full repository regression must be completed before
closing this development checkpoint.

## 19. Remaining integration work

The following are not claimed as completed by this package:

- Shared application account-mode router mounting.
- Shared frontend authentication and routing integration.
- Centralized invalidation of externally compromised
  or revoked device-bound sessions across account services.
- Real browser recognition credential persistence strategy.
- Midnight credential provisioning orchestration.
- Corroborator role assignment policy integration.
- Complete request, decision and receipt integration.
- Public invitation revocation endpoint.
- Advanced administrator recovery.
- Production deployment and operational hardening.

The registered device signing implementation uses
server-managed prototype keys.

This is not hardware-backed browser device attestation.

The existing second-precision trust event ordering can
refuse conflicting events within the same second. Clients
must handle this safely rather than invent future timestamps.

Actual shared application compatibility and real-time
onboarding must be validated before release.

Do not use actual personal credentials or production
signing secrets in local synthetic testing environments.
