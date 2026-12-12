> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../../README.md#testing-and-validation) and [current limitations](../../README.md#security-audit-and-limitations).

DeepProof — Person 3 Decision API Contract
Version: Draft 4
Owner: Person 3
Last updated: 2026-11-25
Alignment: Request & Challenge Integration Specification v5.4 and subsequent Person 1/2 confirmations
Status: Independent backend implementation tested (40 regression scripts passed); shared integration and frontend pending.
1. Technologies
- Python + FastAPI (local API version 0.2.0); React + TypeScript frontend planned.
- Ed25519 signatures, Base64 signature encoding, RFC 8785 JCS, UTF-8, SHA-256 lowercase hexadecimal.
- UTC timestamps serialized as YYYY-MM-DDTHH:mm:ssZ.
- SQLite, foreign keys enabled, 10,000 ms busy timeout, BEGIN IMMEDIATE write transactions.
2. Decision values and identity
Direct decisions are CONFIRMED or REJECTED. Only the authenticated expected sender using a trusted registered device may submit a direct decision. User IDs, membership IDs and device IDs are separate. Device ownerId, requesterId and expectedSenderId are user account IDs; corroboratorId is a membership ID. Resolve memberships through Person 1's authoritative service.
3. Immutable request integrity
Canonical schema version is the string 1.1. Exactly 14 fields are hashed:
{
  "schemaVersion": "1.1",
  "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
  "circleId": "circle_perera",
  "requesterId": "alex",
  "expectedSenderId": "mum",
  "channel": "email",
  "requestType": "money",
  "amountMinor": 485000,
  "currency": "USD",
  "recipientName": "Northbridge Supplies",
  "destinationAccount": "example-account",
  "description": "Please confirm the request to transfer USD 4,850.00 to Northbridge Supplies for invoice NB-208.",
  "policyVersion": 1,
  "createdAt": "2026-11-23T12:00:00Z"
}
Hash: SHA256(JCS(immutableRequest)). Expected vector: ab1d301ab1f6e503e9a2257a3895e689bc2bbb5556d61b21e1be287e1b4d07c7 (Python match previously confirmed; cross-language verification pending).

Channels: voice, video, text, email. Monetary amounts are positive JavaScript-safe integer minor units; currency and destination are required for money requests, recipient name for bank transfers. Non-money requests use explicit JSON null for all four monetary/recipient fields. Description is nonempty and at most 280 characters. Policy version is a positive safe integer. Mutable lifecycle fields, evidence, receipt metadata and requestHash are excluded.

shared/canonical.py: canonical_serialize(data) -> bytes, sha256_hash(data) -> str.

decisions/integrity.py: build_canonical_request_payload(request) -> dict, verify_request_integrity(request, stored_request_hash) -> bool (True or raises). Extract only the canonical fields from authoritative get_request(); no separate get_request_details() dependency.
4. Signed decision payload
shared/schemas.py — strict SignedDecisionPayload:
{
  "version": 1,
  "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
  "requestHash": "ab1d301ab1f6e503e9a2257a3895e689bc2bbb5556d61b21e1be287e1b4d07c7",
  "requesterId": "alex",
  "expectedSenderId": "mum",
  "deviceId": "device_mum_001",
  "decision": "CONFIRMED",
  "challengeId": "ch_550e8400-e29b-41d4-a716-446655440001",
  "challengeCommitment": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "policyVersion": 1,
  "expiresAt": "2026-11-23T12:10:00Z",
  "signedAt": "2026-11-23T12:04:00Z"
}
Exactly 12 fields; additional fields forbidden. Strict integer version 1, positive safe integer policyVersion, lowercase UUID-based request/challenge IDs, lowercase 64-character hashes, nonempty identity fields and strict UTC second timestamps. Example commitment and device ID are illustrative. Sign original JCS bytes; never mutate signed values. Public keys come from the authoritative registry, not client input. submittedAt, receivedAt, acceptedAt and policyDecisionId are not signed fields.
5. Challenge commitment and timing
SHA256(UTF8("DeepProof:challenge:v1:") || random16Bytes); raw bytes, not hex text. Raw random bytes are discarded after commitment construction in Phase 1; no raw challenge retrieval or independent possession proof is required.

Challenge fields: challengeId, requestId, requestHash, requesterId, expectedSenderId, challengeCommitment, issuedAt, expiresAt, state (issued, used, expired). Default expiry is ten minutes; use authoritative expiry rather than a hardcoded deadline.

Confirmed invariant: request.createdAt equals challenge.issuedAt, captured from the same shared-clock instant. verify_request_challenge_timing(request, challenge) checks equality, positive window and matching request expiry when present.

Timestamp semantics:
Timestamp	Meaning
submittedAt	Incoming API submission before signing
signedAt	Server-side signing time
receivedAt	Signed evidence receipt time
acceptedAt	Acceptance time
finalisedAt	Persisted final outcome time


Local acceptance checks full-precision order issuedAt <= submittedAt <= signedAt <= receivedAt <= acceptedAt < expiresAt. Serialized timestamps can coincide. Direct finalisedAt equals acceptedAt. submittedAt is not part of signed payload or portable receipt; internal persistence location remains pending (proposed decision record column). Exact submission deadline semantics beyond current local checks remain subject to agreement.
6. API endpoints
All three routes are implemented locally. Missing authoritative service configuration returns HTTP 503 INTEGRATION_PENDING. Authentication is provided by an injected service; no production mock identity is enabled.
GET /api/requests/{requestId}/review
Requester or expected sender may retrieve review details, subject to authenticated device ownership and current trust. Only the expected sender can submit a direct decision. Current response fields: requestId, requestDetails (14 canonical fields), requestHash, challengeId, challengeState, expiresAt, requestStatus, policyVersion, isExpectedSender. Frontend must not infer permission solely from a displayed button.
POST /api/challenges/{challengeId}/decision
{"decision":"CONFIRMED"}
The body is not signed evidence. Backend captures submittedAt, authenticates, constructs and signs the payload using the authoritative device signing service, validates and persists atomically, then triggers receipt creation after commit.

Successful response (DecisionResponse):
{
  "success": true,
  "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
  "decision": "CONFIRMED",
  "status": "confirmed",
  "signedAt": "2026-11-23T12:04:00Z",
  "signature": "<base64-signature>",
  "deviceId": "device_mum_001"
}
GET /api/requests/{requestId}/result
Authenticated requester or expected sender. Evaluates or retrieves finalisation. Current result endpoint authenticates the user; same-transaction device ownership/current trust enforcement remains a hardening task.
{
  "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
  "outcome": "DIRECTLY_AUTHORISED",
  "reason": "Expected sender confirmed",
  "reasonCode": "SENDER_CONFIRMED",
  "policyVersion": 1,
  "isFinal": true
}
OutcomeResponse enforces valid outcome/reason/finality combinations. Before expiry with no direct decision, UNVERIFIED/AWAITING_RESPONSES is provisional (isFinal: false). GET /health returns {"status":"ok"}.
7. Decision validation and atomic acceptance
decisions/decision_pipeline.py:
validate_signed_decision(*, request, challenge, device, request_details,
                         signed_payload, signature_b64, public_key,
                         current_user_id, current_time) -> bool
No challenge_code parameter. decisions/acceptance_workflow.py:
accept_sender_decision(*, request_service, membership_service,
                       identity_service, policy_service, clock_service,
                       authenticated_user_id, challenge_id, device_id,
                       decision, submitted_at, connection=None) -> dict
Within one write transaction: retrieve authoritative request/challenge; authenticate expected sender and validate device ownership/trust; check duplicate, status and expiry; extract canonical request and verify hash/binding; resolve membership and policy eligibility; construct, sign and verify evidence; validate timestamps and historical policy record; persist policy acceptance; consume challenge; insert decision; update request status; persist finalisation. Required lifecycle mutations must return exactly True or raise; refusal aborts transaction. Infrastructure errors propagate. Caller-owned transactions must be rolled back by caller on failure. Receipt trigger runs outside committed transaction.

Historical verification is distinct from new acceptance: later expiry or suspension does not invalidate previously accepted evidence automatically.
8. Local decision storage and transaction ownership
decisions/decision_store.py uses provisional local tables:
- challenges: challenge_id PK, request_id unique, state.
- decisions: request_id PK, challenge_id unique FK, decision, device_id, signed_at, signature, signed_payload (JSON text), received_at, accepted_at, policy_decision_id.
- finalisations (finalisation_store.py): request_id PK, request_hash, outcome, reason_code, policy_version, is_final, finalised_at.
save_decision(*, request_id, challenge_id, decision, device_id, signed_at,
              signature, signed_payload, received_at, accepted_at,
              policy_decision_id, db_path=None, connection=None,
              request_service=None) -> None
has_accepted_sender_decision(request_id, connection=None) -> bool
get_accepted_sender_decision(request_id, connection=None) -> dict | None
get_finalisation_record(request_id, connection=None) -> dict | None
When request_service is supplied, challenge consumption uses its authoritative interface; otherwise local SQL is retained for independent tests. Storage assumes already validated cryptographic evidence. The provisional challenge FK must be reconciled with Person 2's shared schema; do not create duplicate production challenge tables.

Accepted direct evidence retrieval returns signedPayload, signature, receivedAt, acceptedAt, policyDecisionId. Finalisation retrieval returns requestId, requestHash, outcome, reasonCode, policyVersion, isFinal, finalisedAt. None means genuinely absent; infrastructure failures propagate.

Supplied connections are never committed, rolled back or closed by a callee; supplied write connections require an active transaction. Owned writes use BEGIN IMMEDIATE, commit on success, rollback on failure, close afterwards. Owned reads close afterwards. Shared schema migration must be non-destructive. Person 1 confirmed the 10-second timeout and FK enforcement; actual shared connection integration remains pending.
9. Error codes and HTTP handling
Current local FastAPI error envelope: {"detail":{"code":"...","message":"..."}}. Proposed team envelope {"error":{"code":"...","message":"..."}} remains pending.
HTTP	Representative local codes
400	INVALID_REQUEST, INVALID_SIGNATURE, REQUEST_HASH_MISMATCH, INVALID_SUBMITTED_TIME, INVALID_TIMESTAMP_ORDER, REQUEST_CHALLENGE_TIME_MISMATCH, INVALID_CHALLENGE_WINDOW
401	UNAUTHENTICATED
403	ACCESS_DENIED, UNAUTHORISED_SENDER, DEVICE_NOT_TRUSTED, MEMBERSHIP_CONTEXT_MISMATCH, policy eligibility refusals
404	REQUEST_NOT_FOUND, CHALLENGE_NOT_FOUND, DEVICE_NOT_FOUND
409	DECISION_ALREADY_ACCEPTED, CHALLENGE_ALREADY_USED, CHALLENGE_NOT_AVAILABLE, INVALID_REQUEST_STATUS
410	CHALLENGE_EXPIRED, REQUEST_EXPIRED
503	INTEGRATION_PENDING, DEPENDENCY_UNAVAILABLE, VERIFIER_UNAVAILABLE, POLICY_NOT_FOUND
500	Unmapped unexpected failures (generic message)


See api/error_handlers.py for complete local mapping. Remaining compatibility and policy codes need integration review.
10. Request status and expiry
Statuses: created, delivered, confirmed, rejected, expired, cancelled. Active direct acceptance requires delivered. Direct confirmation/rejection consumes the challenge and sets confirmed/rejected respectively. At expiry without direct acceptance, finalisation persists the outcome, expires the issued challenge and transitions delivered to expired in one transaction. Already expired states need no redundant mutation. Refused transitions roll back. Existing finalisation is preserved. Cancellation remains outside active workflow until outcome/receipt rules are agreed. Local status helpers are not authoritative lifecycle services.
11. Outcome rules
decisions/outcome_engine.py:
evaluate_outcome(*, sender_decision, corroborations, expires_at,
                 current_time, issued_at, requester_member_id,
                 expected_sender_member_id, policy_version,
                 required_corroborations, corroboration_unlock_minutes,
                 early_corroboration_allowed,
                 early_corroboration_requested_at=None) -> dict
Condition	Outcome	Reason code	Final
Accepted direct confirmation	DIRECTLY_AUTHORISED	SENDER_CONFIRMED	Yes
Accepted direct rejection	REJECTED	SENDER_REJECTED	Yes
No direct decision, before expiry	UNVERIFIED	AWAITING_RESPONSES	No
At expiry, sufficient support and no concern	CORROBORATED_NOT_AUTHORISED	THRESHOLD_MET	Yes
At expiry, support and concern	UNVERIFIED	CORROBORATION_CONFLICT	Yes
At expiry, concern only	UNVERIFIED	CORROBORATION_CONCERN	Yes
At expiry, insufficient support	UNVERIFIED	THRESHOLD_NOT_MET	Yes
At expiry, no corroboration	UNVERIFIED	NO_CORROBORATION	Yes


Default threshold two distinct eligible verified members; default unlock five minutes. Original policy snapshot governs threshold and timing. Effective unlock is the earlier of normal unlock and valid permitted early request; early request never extends expiry or prevents sender response. Requester and expected sender membership IDs are excluded. Multiple devices do not count as multiple members. Accepted direct evidence takes precedence. Corroboration never directly authorises the underlying request; UI label: “Corroborated without direct authorisation”.

Engine consumes preverified evidence, enforces verified/eligible flags for corroborations and checks timing and policy version; it does not independently perform all cryptographic or historical policy checks. finalise_authoritative_request() coordinates retrieval, evaluation, persistence and expiry; existing finalisation is returned without rewriting it.
12. Device trust (Person 1)
Expected identity interfaces:
get_device_public_key(device_id, connection=None)
is_device_trusted_at(device_id, checked_at, connection=None) -> bool
is_device_trusted_now(device_id, connection=None) -> bool
sign_as_device(*, authenticated_user_id, device_id, payload, connection=None) -> str
get_device(device_id, connection=None) -> dict | None
get_membership(*, circle_id, user_id, connection=None) -> dict | None
Person 1 owns authentication, registry, historical trust and keys. Local device_trust.py helpers use registeredAt/suspendedAt and cannot represent full reactivation history. trustedAtSigning describes historical device trust; trustedNow is current trust. Receipt validWhenSigned is a distinct verification concept. Missing public key handling and final registry representation must be checked against Person 1's implementation. Person 1 reports 15 foundation regression tests passing and authoritative registry implementation underway.
13. Signature verification
shared/signatures.py: verify_signature(payload, signature_b64, public_key) -> bool; sign_with_test_key(payload, private_key) for tests only. Base64 decoded signature is verified against original RFC 8785 bytes using Ed25519. decision_signing.py delegates signing and independently verifies authoritative trust and signature. identity_verification.py checks current and historical trust for new acceptance. Cross-language vectors and final public key encoding interoperability remain pending.
14. Person 4 corroboration integration
Confirmed naming: corroboratorId (membership ID), CORROBORATED, separate verified and eligible flags. Signed payload contains version, requestId, requestHash, requesterId, expectedSenderId, corroboratorId, deviceId, decision, response, challengeId, challengeCommitment, policyVersion, expiresAt, signedAt. Response is SUPPORTS_REQUEST or RAISES_CONCERN.

Current Person 3 expected internal wrapper (exact structure awaiting Person 4 confirmation):
{
  "signedPayload": {"decision":"CORROBORATED","response":"SUPPORTS_REQUEST"},
  "signature":"<base64-signature>",
  "verified":true,
  "eligible":true,
  "receivedAt":"2026-11-23T12:06:01Z",
  "acceptedAt":"2026-11-23T12:06:02Z",
  "policyDecisionId":"<policy-decision-id>"
}
The nested payload above is abbreviated; all 14 signed fields are required. No duplicated signed fields at outer level. get_verified_corroborations(request_id, connection=None) -> list[dict] returns accepted evidence only, empty list if none, errors propagate. shared/corroboration_schemas.py, corroboration_validation.py, corroboration_collection.py enforce strict shape, binding, distinct members and policy IDs, verified/eligible true, valid unlock/signing/receipt/acceptance window. Person 4 must verify signatures, historical trust and policy acceptance. Person 4/5 must check accepted direct decision in same transaction before corroboration acceptance.
15. Person 4 receipt integration
Commitment: SHA256(UTF8("DeepProof:receipt:v1:") || saltBytes || JCS(receipt)). Fresh cryptographically secure 32-byte salt per receipt, stored off-chain as lowercase 64-character hex and decoded to raw bytes before hashing. Only inner receipt is canonicalized. Cardano Preprod metadata label 2026 stores {"v":1,"hash":"<commitment>"}; no private evidence on-chain.

Working receipt structure (exact portable evidence wrapper pending Person 4):
{
  "receipt": {
    "version":1,
    "receiptId":"rcpt_<UUID>",
    "requestId":"req_<UUID>",
    "requestHash":"<sha256-hex>",
    "outcome":"DIRECTLY_AUTHORISED",
    "reasonCode":"SENDER_CONFIRMED",
    "policyVersion":1,
    "evidence":[{"signedPayload":{},"signature":"<base64-signature>","receivedAt":"2026-11-23T12:04:00Z","acceptedAt":"2026-11-23T12:04:00Z","policyDecisionId":"<id>"}],
    "createdAt":"2026-11-23T12:04:00Z"
  },
  "salt":"<64-lowercase-hex>",
  "cardano":{"network":"preprod","metadataLabel":2026,"commitment":"<sha256-hex>","txHash":"<transaction-hash>","status":"CONFIRMED"}
}
Empty payload is a placeholder for full original evidence. createdAt must equal persisted finalisedAt. Preserve all applicable accepted evidence and original values. Receipt trigger is implemented locally and tested with mocks; actual Cardano integration is pending. Proposed create_receipt_for_request(request_id) -> dict reads committed finalisation. Failure does not undo final outcome. Retry must preserve receipt ID/content/salt/commitment and reconcile uncertain transactions before resubmission. Local recovery helper accepts request IDs; proposed get_pending_receipt_request_ids() discovery interface is not implemented/confirmed.

Existing verification dimensions: signatureValid, requestBindingValid, validWhenSigned, trustedNow, cardanoCommitmentValid. Proposed additional historicalAcceptanceValid and outcomeConsistencyValid (seven checks total) await Person 4 confirmation. Current trust is distinct from historical validity; no evidence must not be represented as successful signature verification. Exact tri-state aggregation and portable wrapper remain integration items.
16. Authoritative request/challenge interfaces (Person 2)
Confirmed retrieval and lifecycle contract:
get_request(request_id, connection=None) -> dict | None
get_challenge(challenge_id, connection=None) -> dict | None
get_challenge_for_request(request_id, connection=None) -> dict | None
get_request_context(request_id, connection=None) -> dict | None
update_request_status(*, request_id, status, connection) -> bool
consume_challenge(*, challenge_id, connection) -> bool
expire_challenge(*, challenge_id, connection) -> bool
get_request() returns all 14 original canonical fields plus requestHash, status and earlyCorroborationRequestedAt. Challenge retrieval supplies all binding fields and timing/state. Context returns requestId, circleId, requesterId, expectedSenderId, createdAt, expiresAt, policyVersion, requestHash, challengeId, challengeCommitment, earlyCorroborationRequestedAt. Optional commitment lookup get_challenge_commitment(challenge_id, connection=None) remains available in team design. No separate raw challenge code or sender-unavailable timestamp lookup required. False on required lifecycle mutation aborts acceptance/finalisation; errors propagate. Actual service implementation belongs to Person 2.
17. Integration dependencies and policy (Person 5)
Current provisional Person 3 policy interfaces:
check_eligibility(*, circle_id, member_id, action, requester_id=None,
                  request_id=None, expected_sender_id=None, device_id=None,
                  proof=None, connection=None)
get_policy_decision(policy_decision_id, connection=None)
get_request_policy_snapshot(request_id, connection=None)
record_policy_acceptance(*, policy_decision_id, received_at, accepted_at, connection)
EligibilityResult fields: eligible, reason_code, policy_version, proof_status, policy_decision_id. Direct action DIRECT_SENDER_RESPONSE requires no Midnight proof. Historical record checks bind ID, request, circle, member, device, action, eligibility, version and acceptance timestamps. Current local snapshot expects circleId, policyVersion, requiredCorroborations, corroborationUnlockMinutes, earlyCorroborationAllowed. Exact acceptance persistence and snapshot representation remain pending Person 5 confirmation. Separate policy_audit table agreed in team discussion; final audit persistence integration pending.

Two-stage Midnight verification is proposed, not final: bounded proof verification outside write lock, then exact context binding and revalidation of all mutable acceptance conditions inside BEGIN IMMEDIATE before atomic persistence. Persons 4/5 must confirm approach. Fail closed for invalid proof or unavailable verifier. Direct sender workflow does not require Midnight.
Owner	Remaining dependency
Person 1	Authenticated identity, authoritative registry/signing/trust, shared DB and clock integration
Person 2	Actual request/challenge services, schema compatibility, submission persistence/deadline details, final error envelope
Person 4	Exact corroboration and portable receipt wrappers, seven-check response, recovery interface, live Cardano integration
Person 5	Policy acceptance persistence, snapshot representation, historical policy integration, Midnight transaction approach


18. Local testing status
Latest user-reported run: 2026-11-25, python -m pytest -v, 40 passed. These are grouped regression script checks, not 40 individual assertions. No fresh execution time or warning count was supplied for this run.
New script	Individual scenarios
test_v54_alignment.py	7
test_direct_acceptance_v54.py	11
test_expiration_v54.py	8
Total new scenarios	26


New coverage: timing consistency and invalid windows; real Ed25519 direct confirmation/rejection with test keys; unauthorized sender, untrusted device, invalid signature, expired submission, duplicate acceptance; authoritative consumption and expiration through mocked services; refused lifecycle transitions; rollback on policy/finalisation/infrastructure failure; repeated finalisation; preservation of direct outcome; post-commit receipt triggering and receipt failure isolation.

Earlier regression coverage includes canonicalization, request hash vector, strict schemas, binding, local device trust, atomic storage, concurrency, policy validation, corroboration collection, outcome rules, receipt trigger/recovery and API integration-pending responses. Tests use temporary SQLite databases and mocked external services. Passing local tests does not establish actual cross-member integration, live Midnight/Cardano operation or full authenticated API security. Latest test result is user-reported, not independently rerun for this document.
19. Remaining work
- Begin React/TypeScript Review & Respond and result screens using current response contracts; avoid real submissions until dependencies are connected.
- Confirm outstanding Person 4/5 interfaces and submission persistence/deadline semantics; update this contract after agreement.
- Reconcile provisional database schema with shared schema and authoritative connection ownership; avoid destructive initialization.
- Harden result endpoint device validation inside finalisation transaction; review active membership checks, existing finalisation consistency and application service configuration isolation.
- Complete final HTTP error mapping, historical evidence verification, cross-language cryptographic vectors and receipt recovery/idempotency integration.
- Run integrated authenticated API, concurrency, expiry boundary, rollback, historical trust/policy, Midnight and Cardano Preprod end-to-end tests.
Do not enable real decision submissions until required security dependencies are connected and verified.