# DeepProof - Consolidated Backend v1.3

**Release date:** 28 November 2026
**Local regression baseline:** 1,166 passing tests
**Integration status:** Initial GitHub integration baseline

## 1. Overview

This package contains the consolidated DeepProof backend, including the currently available integrations from Persons 1, 2, 3 and 4.

It includes Phase 34 durable receipt recovery, Phase 35 request and receipt verification integration, and Phase 36 demo controls integration.

This is a consolidated backend snapshot, not an incremental patch or the final submission-ready application.

## 2. Integration Status

### Person 1 - Foundation

- Authentication and demo identity integration.
- Authoritative membership resolution.
- Device ownership and trust verification.
- Circle-specific device signing.
- Shared authoritative clock.
- Demo identity and circle retrieval.
- Device compromise reporting.
- Administrator-authorised demo time advancement.
- Remaining foundation updates and credential registry integration pending.

### Person 2 - Request and Challenge Management

- Authoritative request and challenge repositories.
- Request context and lifecycle integration.
- Authoritative outcome adapter.
- Request and challenge API router integration.
- Lowercase UUID validation and associated regression tests.
- Cancellation lifecycle integration pending.

### Person 3 - Decision and Outcome Management

- Sender request review.
- Signed sender decision acceptance.
- Signature and challenge binding validation.
- Atomic decision acceptance and finalisation.
- Authoritative accepted sender decision retrieval.
- Outcome evaluation.
- Post-commit receipt triggering.
- Durable receipt recovery.
- Authoritative two-stage policy integration pending.
- Cancellation handling pending.

### Person 4 - Corroboration and Receipts

- Authoritative corroboration repository integration.
- Receipt construction and registration adapters.
- Cardano service integration.
- Strict receipt envelope validation.
- Receipt failure classification.
- Authoritative receipt verification integration.
- Persisted receipt identity verification.
- Caller-owned verification connection support.
- Remaining corroboration and Cardano updates pending selective comparison.

### Person 5 - Policy and Eligibility

Pending final integration of:

- Two-stage authoritative eligibility evaluation.
- Immutable policy decision recording.
- Policy snapshot retrieval.
- Policy refusal and rollback auditing.
- Historical policy acceptance verification.
- Policy-based corroboration acceptance.
- Durable proof persistence and retrieval.
- Midnight proof verification.
- Credential eligibility integration.

## 3. Authoritative Interfaces

The following Person 3 interfaces are available:

- `get_accepted_sender_decision(request_id, connection=None)`
- `has_accepted_sender_decision(request_id, connection=None)`
- `get_finalisation_record(request_id, connection=None)`

Caller-owned active database connections must be preserved. Components must not independently commit, roll back or close another component's connection.

Accepted sender evidence contains:

- signedPayload
- signature
- receivedAt
- acceptedAt
- policyDecisionId

Finalisation records contain:

- requestId
- requestHash
- outcome
- reasonCode
- policyVersion
- isFinal
- finalisedAt

## 4. API Endpoints

### Sender Decisions and Outcomes

- GET `/api/requests/{requestId}/review`
- POST `/api/challenges/{challengeId}/decision`
- GET `/api/requests/{requestId}/result`

### Demo Controls

- GET `/api/demo/identities`
- GET `/api/demo/circle`
- POST `/api/devices/{device_id}/compromise`
- GET `/api/time`
- POST `/api/demo/time/advance`

Refer to `decision-api-contract.md` for additional contract details.

Where provisional documentation differs from the current implementation, the current source takes precedence.

Demo controls are intended for the controlled hackathon prototype.

## 5. Integrated Application

The integrated application factory is:

`main.create_integrated_app()`

Compatible policy and corroboration services must be supplied.

The module-level application is not the fully integrated production runtime.

Preserve the existing foundation adapters, authoritative request integration, receipt verification adapters and receipt service factory during consolidation.

Demo authentication and demo controls must share the same authentication service instance.

## 6. Phase 34 - Durable Receipt Recovery

The recovery implementation includes:

- Authoritative committed finalisation discovery.
- Persistent request-level recovery records.
- Receipt processing failure classification.
- Controlled retry eligibility.
- Protection against concurrent recovery attempts.
- Receipt recovery across application restarts.
- Preservation of existing receipt registration idempotency.

Confirmed receipts are marked complete. Pending registrations and explicitly retryable failures are eligible for controlled recovery.

Permanent failures, unknown failures and interrupted processing require controlled reconciliation rather than unrestricted automatic retries.

Relevant files:

- `decisions/durable_receipt_recovery.py`
- `recover_receipts.py`

Automatic scheduling, retry backoff and operator reconciliation tooling remain pending.

Do not run recovery against a live database or funded wallet without confirming configuration and authorisation.

## 7. Identifier Standards

Request, challenge and receipt identifiers follow the agreed lowercase prefixed UUID convention.

Noncanonical identifiers must be rejected rather than silently modified within signed evidence.

Existing user, membership, circle and device identifiers remain unchanged.

Canonical member IDs are used for membership and corroborator identification. User IDs are used for requester and expected sender identification.

Cross-component identifier consistency must be verified during final integration.

## 8. Installation

Use Python 3.14 and create a local virtual environment.

Run the following commands from the project root:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Do not commit the virtual environment to GitHub.

## 9. Regression Testing

Run the complete regression suite from the project root:

```powershell
python -m pytest -q
```

Current locally verified baseline: **1,166 passing tests**.

### Test Directory Structure

All regression test files are consolidated under `tests/`.

- `tests/` contains 32 native pytest test files and the legacy test runner.
- `tests/legacy/` contains 40 legacy regression scripts.
- `tests/test_legacy_scripts.py` executes the legacy scripts through subprocesses.
- `legacy_receipt_fixtures.py` remains available at the project root.
- `pytest.ini` configures test discovery and import paths.

The legacy directory is excluded from direct pytest discovery to prevent duplicate execution. Legacy scripts are executed through the dedicated runner.

### Test Organisation Guidelines

- Place new native pytest tests inside `tests/`.
- Do not introduce new root-level test files.
- Preserve existing legacy regression coverage.
- Verify imports and test discovery when relocating test files.
- Run the complete regression suite after each integration.

### Regression History

| Integration milestone | Passing tests |
|---|---:|
| Pre-Phase 35 baseline | 255 |
| Phase 35 completed | 1,143 |
| Phase 36 completed | 1,166 |
| Test directory restructuring | 1,166 |

The test directory restructuring preserves all existing regression coverage without modifying application functionality.

These results represent the consolidated backend regression baseline, not the final fully integrated application.

## 10. Remaining Work

- Compare outstanding Person 1 foundation updates.
- Integrate the authoritative credential registry.
- Complete Person 5 two-stage policy integration.
- Implement cancellation lifecycle handling.
- Align original submission and signed evidence timestamp handling.
- Standardise the agreed sender decision duplicate reason code.
- Integrate outstanding Person 4 corroboration changes.
- Integrate authoritative proof persistence and retrieval.
- Complete historical policy acceptance verification.
- Integrate Midnight proof verification.
- Verify live Cardano registration and recovery.
- Complete automatic recovery scheduling and reconciliation.
- Complete cross-component end-to-end testing.
- Integrate the shared frontend.
- Complete final security validation and demonstration preparation.

## 11. Consolidation Guidelines

Merge updated components selectively rather than overwriting the existing integrated implementation.

Maintain shared interfaces, transaction ownership, authoritative evidence storage and post-commit receipt processing.

Avoid duplicate recovery persistence mechanisms.

Rerun the complete regression suite after each integration.

Do not distribute local databases, virtual environments, private keys, wallet credentials or environment secrets.

## 12. Phase 35 - P2 and P4 Integration

Completed: 28 November 2026

### Completed Integrations

- P2 lowercase UUID validation.
- P2 request, challenge and UUID regression tests.
- P4 caller-owned verification connection support.
- Authoritative persisted receipt identity verification.
- Integrated receipt verification adapters.
- Authenticated receipt verification API wiring.
- Independent verification result preservation.
- Shared read-only database verification snapshot.
- Persisted receipt identity aggregation using False > None > True.
- P4 durable recovery compatibility tests.
- Ed25519 signature key validation tests.
- Five additional authenticated receipt identity regression tests.

### Regression Results

- Previous baseline: 255 passed.
- Phase 35 baseline: 1,143 passed.
- Additional passing tests: 888.

Phase 34 durable recovery remains preserved without duplicate recovery persistence.

External Cardano responses were simulated during the additional authenticated receipt identity tests. Live blockchain verification remains outstanding.

## 13. Phase 36 - Person 1 Demo Controls Integration

Completed: 28 November 2026

### Completed Integrations

- Added Person 1's demo controls router.
- Registered demo authentication and demo controls using the same authentication service instance.
- Integrated demo identity retrieval.
- Integrated circle membership and device inventory retrieval.
- Integrated device compromise reporting.
- Integrated shared application clock retrieval.
- Integrated administrator-authorised demo time advancement.
- Preserved existing Phase 34 durable recovery and Phase 35 authoritative receipt verification.
- Preserved existing authentication, request, decision, outcome and receipt integration.

### Files Added

- `app/demo_controls.py`
- `tests/test_demo_controls.py`
- `tests/test_integrated_demo_controls.py`

### Files Modified

- `main.py` - selective demo controls router registration.

### Regression Results

- Previous baseline: 1,143 passed.
- Demo controls tests: 13 passed.
- Integrated application tests: 10 passed.
- Phase 36 baseline: 1,166 passed.
- Additional passing tests: 23.

The demo controls are intended for the controlled hackathon prototype. The integration tests do not bypass or invoke the unavailable Person 5 policy service.

## 14. GitHub Integration Workflow

Official repository:

https://github.com/CoinCeylon/DeepProof

### Branch Structure

- `main` - Stable, tested application.
- `
