> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../../README.md#testing-and-validation) and [current limitations](../../README.md#security-audit-and-limitations).

# DeepProof — Person 1 integration contract

**Status:** Independently validated foundation; consolidated activation pending.
**Source:** DeepProof-Person1-CurrentSource-20261204-102256.zip, base `a0bafff7c3eba2ed636fbe9a02ac2bcdae9849d6`, branch `feature/person1-circle-onboarding`, 23 modified and 14 new files. Final publication commit not yet assigned.
**Reported validation:** 2,114 passed, 1 Starlette/httpx deprecation warning, 0 failures, exit 0, 291.29 seconds, Windows Python 3.14.3. Log `person1-final-regression-20261204-005001.txt`. This is the supplied local run, not a fresh execution by the reviewer. 381 additional tests over the 1,733 baseline. Do not equate this with integrated end-to-end validation.

Use this contract as the latest source-derived clarification where the older Person 1 documents disagree. Retain the older documents for detailed workflows. The archive is a review snapshot, not a substitute for other members' frozen source.

## 1. Integration ownership and startup

`app.account_main:create_account_app(*, hooks=None)` mounts account, device and circle routers and initializes foundation tables. `app.account_main:app` is the standalone account-mode entry point; GET `/api/health` reports `status: ok`, `mode: account`, `scope: account-foundation`. Use a separate local database via `DEEPPROOF_DB_PATH`; never use the demo DB for real account mode. `DEEPPROOF_DEMO_AUTH=1` is rejected by the account app. This standalone app is not the consolidated request/decision/corroboration/receipt application.

Chenuli owns consolidated runtime mounting, migration order, genuine Midnight wiring and end-to-end backend integration; Nethara owns shared frontend consolidation and authoritative request context; Navoshi owns corroboration and receipt/Cardano services. Person 1 provides the contracts below. Do not copy older teammate modules from this baseline over newer member implementations.

## 2. Real-account HTTP contract (Aaidah / Nethara)

All paths below are actual backend paths, not frontend routes. JSON request models reject unknown fields and wrong types. Authenticated calls use `Authorization: Bearer <accessToken>`. `GET /api/auth/session` validates the account session; it does not require verification readiness. Account/auth/device/circle responses use `Cache-Control: no-store`. POST/PATCH request bodies limited to 16,384 bytes. The error envelope is `{"detail":{"code":"...","message":"..."}}`; inspect HTTP status and code. 401 is authentication failure, not necessarily only expiry; 403 is a restriction, 409 conflict, 422 invalid input, 429 throttling, 503 dependency/mode unavailable. Do not clear sessions solely for 403 or 503. Authentication rate limiting is process-local, not a distributed production rate limiter.

| Method and path | Request body | Successful response |
|---|---|---|
| POST `/api/auth/register` | `fullName,email,password,confirmPassword` | 201 account record; no token |
| POST `/api/auth/login` | `email,password` | 200 account record plus `accessToken,tokenType,expiresIn` |
| GET `/api/auth/session` | none | 200 account record merged with identity |
| DELETE `/api/auth/session` | none | 200 `{"signedOut":true}` |
| PATCH `/api/auth/profile` | `fullName` | 200 account record, NOT refreshed bound identity |
| POST `/api/auth/change-password` | `currentPassword,newPassword,confirmPassword` | 200 `{"passwordChanged":true,"signInRequired":true}` |
| GET `/api/account/identity` | none | 200 identity record |
| POST `/api/account/devices/register` | `deviceName,deviceType` | 201 device record plus registration/rotation fields below |
| POST `/api/account/devices/bind` | `deviceId,deviceRecognitionCredential` | 200 `accessToken,tokenType,expiresAt,device,verificationAccessGranted` |
| GET `/api/account/devices` | none | 200 `{"devices":[device records]}` |
| POST `/api/account/devices/{deviceId}/compromise` | none | 200 `device,changed,revokedSessions,sessionInvalidated` |
| GET `/api/account/onboarding-status` | none | 200 authoritative onboarding record |
| POST `/api/circles` | `circleName`, optional `description` | 201 `circle,membership,identity` |
| POST `/api/circles/{circleId}/invitations` | none | 201 invitation creation record |
| GET `/api/circles/{circleId}/invitations` | none | 200 `circleId,invitations` |
| POST `/api/circles/invitations/accept` | `invitationCode` | 201 `application,verificationAccessGranted` |
| GET `/api/circles/{circleId}/membership-applications` | none | 200 `circleId,pendingApplications` |
| POST `/api/circles/{circleId}/membership-applications/{applicationId}/decision` | `decision,expectedUpdatedAt` | 200 `application,membership,verificationAccessGranted` |
| POST `/api/circles/{circleId}/devices/approval-request` | none | 200 circle-device trust record |
| POST `/api/circles/{circleId}/devices/{deviceId}/approval-decision` | `decision,expectedUpdatedAt` | 200 circle-device trust record |
| GET `/api/circles/{circleId}/devices/pending-approvals` | none | 200 pending approval list |
| GET `/api/circles/{circleId}` | none | 200 circle detail and permission flags |

### Account and identity records

Account record: `userId,fullName,email,emailVerified,deviceId,circleId,simulated`. Registration/login/profile responses use null `deviceId,circleId` and false `simulated`. Login returns `tokenType: Bearer`, `expiresIn: 3600` (seconds). Registration does not log in. Names max 120, email max 254, password 15–256 characters, Argon2id hashed. Email is read-only in profile and email verification is not implemented. Successful password change invalidates all account sessions, including current. Refresh session after profile update; do not replace bound identity with the profile response's null identifiers.

Identity record: `userId,deviceId,circleId,memberId,membershipStatus,deviceStatus,circleTrustStatus,verificationAccessGranted,simulated`. All association/status fields may be null before onboarding. Only active memberships are resolved; no active membership can mean null status even if inactive history exists. Account `simulated=false`. Global statuses `ACTIVE,SUSPENDED,COMPROMISED,REVOKED`; member `ACTIVE,SUSPENDED,REMOVED`; circle-device `PENDING_APPROVAL,TRUSTED,REJECTED,REVOKED`, or `NOT_APPROVED` for absent trust, null when not applicable. `GET /api/auth/session` merges account and identity fields. No session reference/hash is returned.

Device record: `deviceId,ownerId,deviceName,deviceType,status,registeredAt,lastUsed,compromisedAt`. Device name max 100; supported types `mobile,tablet,desktop,laptop,other`. Registration additionally returns `publicKey,registrationStatus: REGISTERED,accessToken,tokenType: Bearer,expiresAt,verificationAccessGranted:false,deviceRecognitionCredential,circleTrustStatus: NOT_APPROVED`. New device is suspended pending trust. Recognition credential is an opaque 43-character token issued once at registration, stored hashed on server; device ID alone is insufficient. Binding requires correct account ownership and recognition credential. Registration/binding rotate session token but preserve original expiry. Replace old token immediately. Binding response deliberately says false for access; fetch onboarding status afterwards. Browser storage mechanism is not yet agreed; avoid logging or exposing token/recognition credential and do not pretend an HttpOnly-cookie flow exists. Lost recognition can require a new device and approval; no trust inheritance. Compromise revokes relevant sessions/recognition and reports current-session invalidation. Real account profile/password routes unavailable in demo mode.

### Onboarding and frontend routing

GET `/api/account/onboarding-status` returns `state,identity,circle,membership,membershipApplication,applicationCircle,canCreateCircle,canJoinCircle,canRequestDeviceApproval,verificationAccessGranted`. Use server booleans, not inferred permissions. `circle`, `membership`, `membershipApplication`, `applicationCircle` can be null. Supported states:

| State | UI action |
|---|---|
| DEVICE_REGISTRATION_REQUIRED | Register/bind device |
| CIRCLE_REQUIRED | Create/join circle |
| MEMBERSHIP_PENDING | Show pending application |
| MEMBERSHIP_REJECTED | Reapply with new invitation if allowed |
| DEVICE_APPROVAL_REQUIRED | Request separate device approval |
| DEVICE_APPROVAL_PENDING | Show pending device approval |
| DEVICE_APPROVAL_REJECTED | Retry approval if allowed |
| DEVICE_UNAVAILABLE | Restricted/recovery |
| VERIFICATION_READY | Continue to dashboard only with verificationAccessGranted=true |

Proposed frontend paths `/signup` and `/login` (all homepage Get Started buttons use signup); `/onboarding/register-device`, `/onboarding/circle`, `/onboarding/status`, `/dashboard`, `/profile` are coordination proposals, not established backend routes. Reuse the shared router/guards/provider. Keep demo authentication separate and credential readiness separate. Credential status: existing Person 5 contract GET `/api/midnight/credentials/{circle_id}/status` with authoritative `identity.circleId` and backend-authenticated membership; not mounted by standalone P1. No P1 public credential retry endpoint. Do not infer retry permission from failed readiness.

Circle record: `circleId,circleName,description,createdByUserId,createdAt`. Name 1–100; optional description max 500, blank normalized null. Membership record: `memberId,circleId,userId,status,joinedAt,updatedAt,roles,permissions`. Application: `applicationId,invitationId,circleId,userId,deviceId,status,submittedAt,updatedAt,decidedAt,decidedByMemberId,approvedMemberId`; statuses PENDING_APPROVAL, APPROVED, REJECTED. Pending admin list adds `fullName,deviceName,deviceType,deviceStatus,canApprove,canReject`. Invitation creation: `invitationId,circleId,invitationCode,createdAt,expiresAt,status`; code 43 chars, 24-hour lifetime, single use, stored hashed. List returns metadata `invitationId,circleId,createdByMemberId,createdAt,expiresAt,consumedAt,revokedAt,status`, never raw code/hash. Decisions APPROVE/REJECT and exact server `expectedUpdatedAt` for concurrency. Do not truncate timestamps. Creator receives administrator role/trusted initial device; membership approval alone does not grant device trust. Existing pending application stays bound to original device; replacement does not move it. Admin can reject unavailable original device application; new invitation permits new application. If original application is approved, replacement requires separate device approval.

## 3. Authoritative protected service interfaces

`app.account_authentication.AccountAuthenticationService.authenticate(request)` and `authenticate_account_token(*, token, connection=None)` return frozen `AccountAuthenticatedIdentity` for protected verification, not incomplete onboarding. Fields: `user_id,device_id,circle_id,member_id,membership_status,device_status,circle_trust_status,verification_access_granted,simulated`, private `_session_reference` (server-derived token hash). Never serialize/log this object or its reference. Protected auth requires bound device, active member and current circle trust; does not grant action/policy authorization. `revalidate_authenticated_identity(*, identity, circle_id, connection)` returns refreshed typed identity, checking session and stable user/device/member/circle bindings. Caller owns active BEGIN IMMEDIATE for protected writes. No commit/rollback/close. Preserve 401/403 vs dependency failure. Account-only endpoints remain separate.

`app.membership_service`: `get_membership(*, circle_id, user_id, connection=None)`, `get_member_by_id(member_id, connection=None)`, `get_membership_at(circle_id,user_id,checked_at,connection=None)`, `get_membership_history(member_id,connection=None)`. `app.circle_trust_service` keyword interfaces:

- `is_device_trusted_now(*,device_id,circle_id,connection=None)`
- `is_device_trusted_at(*,device_id,circle_id,checked_at,connection=None)`
- `has_trusted_device(*,member_id,circle_id,connection=None)`
- `has_trusted_device_at(*,member_id,circle_id,checked_at,connection=None)`

No global-only trust fallback. Historical lookups take timezone-aware datetime; future/invalid/inconsistent observations must not grant access. Distinguish refusal from dependency failure. For Person 2 use `AuthoritativeRequestContextService.get_request_context(request_id, connection=None)` to resolve circle/request/challenge from stored context (missing request -> None, inconsistent -> error). Its authentication compatibility adapter projects only user/device IDs; consolidated integration must retain typed identity for protected writes instead of reconstructing it from IDs.

`app.device_signing.sign_as_device(*,authenticated_user_id,device_id,circle_id,payload,connection=None)->str` produces simulated server-side Ed25519 signature over canonical payload; verifies payload device binding, membership, ownership, device and account circle trust, recognition and key consistency. Never expose generic signing endpoint. Not hardware-backed. Caller enforces request/action/policy and revalidates session under same protected transaction. Existing demo path is deliberately distinct; no automatic simulated fallback for genuine failures.

## 4. Historical evidence and precision

`app.clock.format_timestamp` retains external whole-second UTC `YYYY-MM-DDTHH:MM:SSZ`. `format_internal_timestamp` emits six fractional digits UTC `YYYY-MM-DDTHH:MM:SS.ffffffZ`; `parse_internal_timestamp` accepts both canonical forms. Do not rewrite signed payloads or compare mixed timestamp text lexicographically. Account session/invitation expiry uses real time; lifecycle uses shared clock. Isolate demo clock controls from account mode.

`app.historical_trust_service.capture_historical_trust_reference(*,user_id,member_id,circle_id,device_id,connection)` returns schema v1 record: `schemaVersion,userId,memberId,circleId,deviceId,deviceTrustEventId,circleTrustEventId,membershipEventId,observedAt`. `schemaVersion=1`, event IDs positive integers, observedAt precise canonical server time. `validate_historical_trust_reference(*,reference,user_id,member_id,circle_id,device_id,connection)->bool` validates persisted history. Capture only within protected transaction with revalidated identity. Capture signing and acceptance separately where state/time differ. Caller binds reference to immutable accepted evidence, signature, request, original observation and decision; it is not a self-authenticating client claim. Later compromise/removal does not retroactively invalidate valid earlier evidence. Legacy `assess_legacy_historical_trust(*,user_id,member_id,circle_id,device_id,signed_at,connection)` yields TRUSTED/NOT_TRUSTED/INDETERMINATE; compare explicit enum, never truthiness. TRUSTED means whole signed second supported; ambiguity must not be accepted.

`app.historical_credential_service.capture_historical_credential_reference(*,member_id,credential_id,connection)` returns schema v1 `schemaVersion,memberId,credentialId,credentialCommitment,commitmentVersion,credentialVersion,observedAt`. `validate_historical_credential_reference(*,reference,member_id,credential_id,connection)` validates persisted eligibility and exact metadata, not proof cryptography or arbitrary reference authenticity. Require active transaction; bind to original evidence and other trust references. Legacy credential intervals and equal-instant lifecycle ordering are not fully reconciled with accepted evidence; do not invent precision for old records.

## 5. Credential lifecycle and onboarding callbacks

`app.credential_registry` public record: `credentialId,memberId,credentialCommitment,commitmentVersion,credentialVersion,status,createdAt,expiresAt,revokedAt`. ACTIVE/REVOKED stored status; expiry derived from interval. `issue_credential_v1(*,member_id,secret,expires_at,connection=None)`, `replace_credential_v1(*,member_id,expected_credential_id,secret,expires_at,connection=None)`, `revoke_credential(*,credential_id,connection=None)`, `revoke_member_credential(*,member_id,connection)`, `get_member_credential(member_id,connection=None)`, `get_credential_by_id(credential_id,connection=None)`, `get_member_credential_at(member_id,checked_at,connection=None)`, `get_member_credential_history(member_id,connection=None)`, `is_credential_valid_at(credential_id,checked_at,connection=None)`. Validity is created <= observation < expiry and < revocation if present. Preserve immutable metadata and version history. `app.credential_commitment.calculate_credential_commitment(*,member_id,credential_id,secret)` is SHA256 of 32-byte padded domain DeepProof:credential:v1, SHA256 UTF-8 member ID, SHA256 UTF-8 credential ID, 32-byte secret (128-byte input), lowercase 64 hex. Secret generation/witness storage is P5 responsibility. Never export secrets. P1 trusted issuance API is not an authorization endpoint. Permanent removal via `update_demo_membership` atomically revokes current credential, suspension preserves history and blocks eligibility; no public real-account removal endpoint yet. Device compromise alone does not revoke membership credential. Lifecycle transitions require advancing compatible time; legacy same-second transition may be refused.

`app.onboarding_hooks.OnboardingHooks(initialize_circle_policy,provision_credential)` supplied to `create_circle_router(*,hooks=None)` / `create_account_app(*,hooks=None)`. Policy callback keyword arguments `circle_id,creator_member_id,connection`; runs in same circle-creation transaction, failure rolls back. Provision callback `connection,member_id,expires_at` at active membership activation for MEMBER + CORROBORATE_REQUEST, expiry shared clock +365 days. Creator also eligible. Explicit `CredentialProvisioningUnavailable` rolls back provisioning savepoint only, preserves activation; unexpected error propagates and rolls back outer operation. Callback must not commit/rollback/close; savepoints cannot undo an illicit callback commit. P5 must ensure registry and encrypted witness changes atomic. Hooks optional in standalone; consolidated startup must require both and validate actual callback success. No public retry/renew/recovery API finalised here. P3/P5 runtime in Dec 2 archive explicitly fails closed without genuine verifier; retain that behaviour.

## 6. Migration and identity safeguards

`app.migrations.Migration(migration_id,description,apply,dependencies=())`; `apply_migrations(*,connection,migrations)` returns newly applied IDs in dependency order. Caller owns active FK-enabled transaction and rollback on failure. Versioned registry `schema_migrations` records applied IDs, descriptions, timestamps; no destructive schema rebuild. Foundation initializer installs `p1.0001.history_immutability` and dependent `p1.0002.identity_immutability`, checks required trigger names. Protect history update/delete/replacement; immutable device ID/owner/createdAt, membership ID/circle/user/joinedAt, circle-device binding, account-device registration; established account public keys protected. Demo keys intentionally mutable for controlled reset preparation; universal key immutability not claimed. Trigger presence checks are not SQL integrity checks or protection against unrestricted DB administrators. Account key initially NULL can still be set. Preserve idempotent seed operations and isolated demo reset. Do not reset account DB or accepted evidence. Corruption fixtures deliberately simulate inconsistent temporary data; never copy fixture preparation into production.

Consolidated order: foundation users/devices/accounts/membership/trust and credential registry before request/challenge tables and policy/proof/witness tables; then decision/corroboration/finalisation and receipt integration; respect actual dependency graph. Register other member migrations with their owners, preserve original IDs/payloads/signatures/evidence/receipt salts/commitments/transaction hashes. Do not assume P1 initializer alone migrates all modules.

## 7. Cross-member integration checklist (blocking consolidated activation)

- P2 frozen archive: authentication projection retains only user/device IDs; adapt shared service retaining authenticated identity and request context. Use original durable submission ID/time and content-bound retry; reconcile HTTP transport with P3/P4, not invented timestamps.
- P3 Dec 2 integration review: genuine verifier defaults unavailable, preserve fail-closed. Revalidate and capture signing/acceptance references inside protected transaction; persist evidence with decisions/challenge consumption/finalisation as appropriate. Receipt trigger post-commit and idempotent. No changes to original signed formats.
- P4 final overlay: session validation callback expects boolean with supplied connection and authenticated user/device IDs; adapt using original backend typed session identity and authoritative request circle, not identifiers alone. Distinguish auth refusal and dependency error. Historical credential validator currently insists on whole-second timestamps; do not truncate precise lifecycle events or rewrite signed records. P4 eligibility still requires CORROBORATOR role in addition to permission; reconcile with agreed MEMBER + CORROBORATE_REQUEST eligibility (seeded demo roles preserved). Maintain original accepted evidence/retry/receipt identifiers and historical verification. Cardano production activation and interrupted-wallet recovery remain P4/shared concerns.
- P5: wire mandatory policy bootstrap/provisioning callbacks, durable genuine proof metadata/retrieval/restart provenance, verify credential history and evidence binding; no fallback to demo. Exact latest standalone P5 runtime archive was not identified in the supplied sources for this review; recheck against frozen PR #12 and Chenuli's final runtime. Credential readiness separate from general onboarding.
- All: test shared migration from existing DB, actual router activation, real and demo modes, session rotation/revocation, interrupted onboarding, historical evidence after revocation, concurrency, idempotency and end-to-end genuine integrations. Independent P1 test success does not authorize consolidated activation.

## 8. References and handover status

Source modules cited above; older docs `ACCOUNT_AUTHENTICATION_INTEGRATION.md`, `ACCOUNT_DEVICE_INTEGRATION.md`, `CIRCLE_ONBOARDING_INTEGRATION.md`, `DEMO_RESET_SAFEGUARDS.md`, `LOCAL_ACCOUNT_FOUNDATION.md`, `MIDNIGHT_CREDENTIAL_V1_INTEGRATION.md` in docs; root integration documents remain historical reference. Comparison sources: DeepProof-Person2-Final-Backend.zip (`authentication_compatibility.py`, `request_context_service.py`); DeepProof-Person3-Integration-Review-20261202-213303(1).zip (`app/policy_runtime.py`); DeepProof-Person4-Final-Backend-Validated.zip (`final-compatibility-overlay/app/corroboration_service.py`, `corroboration_historical_credential.py`). Static interface review only, no integrated execution. Final commit and ZIP manifest must accompany this document. Do not claim a complete production security audit or genuine Midnight end-to-end validation.
