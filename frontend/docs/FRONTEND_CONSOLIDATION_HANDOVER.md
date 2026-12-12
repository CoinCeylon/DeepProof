> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../../README.md#testing-and-validation) and [current limitations](../../README.md#security-audit-and-limitations).

# DeepProof - Frontend Consolidation Handover

## 1. Ownership and Scope

Consolidated by Person 2.
Includes frontend contributions from Persons 1, 2, 3, 4 and 5.

Branch: integration/final-frontend

This handover covers frontend consolidation only.
No backend source, API contracts, database schemas or
cryptographic implementations were modified.

## 2. Consolidated Features

- Shared application layout and navigation
- Public homepage and technical overview
- Account registration and authentication interfaces
- Account onboarding and device registration
- Circle creation, joining and membership management
- Device trust management
- Dashboard and request creation preview
- My Requests and Request Details
- Direct sender review and decision workflow
- Corroboration interfaces
- Verification outcome presentation
- Receipt listing and verification interfaces
- Profile and settings interfaces
- Shared styling and reusable components
- Development-only unified preview

## 3. Validation Results

- 43 identified automated test files executed
- 1692 recorded test passes across separate runs
- 140 final targeted regression tests passed
- 30 recorded browser checks passed
- TypeScript test compilation passed
- Production build passed
- Staged whitespace validation passed

The final 140 regression tests are included in the
previously recorded test coverage and are not additional
unique tests.

The complete suite was not rerun after the final changes.
Live backend end-to-end validation remains outstanding.

## 4. Running the Frontend

From the frontend directory:

npm install
npm run dev

Unified development preview:

http://localhost:5173/account-preview.html

Production application:

http://localhost:5173/

The development preview uses explicitly simulated data.
Preview success does not establish backend success.

## 5. Backend Integration Requirements

GAP-01: Eligible sender retrieval.
Confirm policy-authorised sender retrieval contract.

GAP-02: Request validation configuration.
Confirm supported request types, currencies and
recipient requirements.

GAP-03: Historical cancellation metadata.
Provide authorised historical cancellation information.

GAP-04: Corroboration opportunities.
Provide authorised eligible task retrieval.

GAP-05: Corroborator review.
Connect authorised review, credential validation,
Midnight proof generation, submission and reconciliation.

GAP-06: Receipt listing.
Provide authorised receipt history retrieval.

GAP-07: Receipt verification.
Connect existing POST /api/receipts/verify.
Confirm authorised stored receipt retrieval.

GAP-08: Completed sender Inbox history.
Current actionable challenge listing is insufficient.

GAP-09: Cancelled sender Inbox history.
Provide historical cancellation and response information.

GAP-10: Current circle policy.
Confirm authoritative policy settings retrieval.

GAP-11: Profile and password management.
Confirm supported account modification operations.

GAP-12: Credential status.
Connect existing credential status functionality.

GAP-13: Additional device registration.
Confirm existing-member registration and session rotation.

GAP-14: Invitation lifecycle.
Confirm supported invitation history and regeneration.

GAP-15: Production request creation.
Connect the request creation interface to the real
POST /api/requests workflow, including validation,
submission confirmation and uncertain-result handling.

These gaps require contract confirmation or frontend
adapter integration. They are not automatic requests
to modify the backend architecture.

## 6. Known Limitations

- Production request creation is currently unavailable.
- Production receipt verification is not connected.
- Production corroboration review is incomplete.
- Completed and cancelled Inbox history is unavailable.
- Current policy settings are not fabricated.
- Profile editing and password changes remain restricted.
- Some preview screens use local navigation state.
- Preview scenarios do not prove live security behaviour.
- Full frame-by-frame visual certification is outstanding.
- Person 5 ZIP handover inventory was not independently
  verified for complete file coverage.
- Complete final-revision regression execution is deferred.
- Vite reports a non-blocking chunk-size warning.

## 7. Integration Requirements

Use the existing authoritative backend contracts.
Preserve authentication and session isolation.
Preserve request binding and historical outcomes.
Do not substitute simulated cryptographic success.
Keep real accounts separate from development previews.
Validate authoritative expiry and eligibility.
Preserve duplicate-submission protections.
Test genuine Midnight and Cardano operations.
Verify all seven independent receipt verification checks.

## 8. Git Workflow

Submit this feature branch through a pull request
targeting develop.

Do not push directly to develop or main.
Complete team review before merging.
Complete live backend integration and validation
before final develop-to-main publication.

## 9. Handover Status

Frontend consolidation is ready for integration review.

This is not a declaration that the complete DeepProof
application is production-ready or fully compliant with
every wireframe requirement.
