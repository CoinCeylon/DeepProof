> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../README.md#testing-and-validation) and [current limitations](../README.md#security-audit-and-limitations).

# DeepProof - Final Backend Validation

## 1. Overview

DeepProof is a trusted-circle request verification platform
that combines authenticated accounts, trusted devices,
family-circle membership, signed decisions, corroboration,
policy evaluation and verifiable receipts.

The consolidated backend is organised by functional
responsibility rather than individual contributor ownership.

## 2. Backend Organisation

| Component | Responsibility |
| --- | --- |
| `api/` | API interfaces and HTTP integration |
| `app/` | Application services, identity and shared integration |
| `request_management/` | Request and challenge lifecycle |
| `decisions/` | Signed decision processing and acceptance |
| `policy/` | Eligibility, policy evaluation and Midnight integration |
| `cardano/` | Cardano receipt service |
| `shared/` | Shared backend contracts and utilities |
| `tests/` | Backend regression and integration tests |
| `docs/` | Technical documentation |

The deployment entry point is `deployment.py`.
The consolidated application factory is provided by `main.py`.

## 3. Regression Validation

The following results were recorded during final backend
integration and release preparation.

| Validation suite | Passed |
| --- | ---: |
| Windows backend regression | 7,727 |
| Restored eligibility regression | 58 |
| Genuine Midnight Linux regression | 104 |
| Cardano TypeScript regression | 26 |
| Total regression cases across selected runs | 7,915 |

The restored eligibility tests were executed separately.
These totals describe successful cases across the selected
runs, not a single combined test execution or a verified
count of unique tests.

An additional 23 standalone deployment configuration
security checks passed.

## 4. Deployment Smoke Verification

The actual deployment application factory was executed
under Linux using an independently built Midnight runtime,
a temporary database and a newly generated witness key.

| Verification | Result |
| --- | --- |
| Runtime integrity | Passed |
| Witness key initialization | Passed |
| Witness key directory permissions | 0700 |
| Witness key file permissions | 0600 |
| Application factory | Passed |
| Application startup | Passed |
| Health endpoint | HTTP 200 |
| OpenAPI endpoint | HTTP 200 |
| Registered OpenAPI paths | 36 |
| Backend API paths | 35 |
| Backend API method/path combinations | 38 |
| Database tables | 37 |
| Database integrity | Passed |
| Foreign key violations | 0 |
| Application shutdown | Passed |
| Temporary resource cleanup | Passed |

The smoke test used FastAPI TestClient.
It did not constitute a public production server deployment.

## 5. API Functional Coverage

The deployment OpenAPI schema confirmed registration
of the following functional domains:

- Account authentication and identity.
- Device registration and trust management.
- Circle and membership management.
- Request and challenge lifecycle.
- Signed decision processing.
- Corroboration and early corroboration.
- Receipt verification.
- Midnight credential status and proof generation.

Route discovery confirms API registration.
Endpoint behaviour is evaluated separately through
the regression and integration suites.

## 6. Security Validation

Completed validation includes:

- Authentication and authorization regression.
- Device trust and historical membership checks.
- Request and challenge binding.
- Signed decision and corroboration verification.
- Credential expiry, revocation and replacement.
- Genuine Midnight proof generation and verification.
- Modified proof and runtime integrity rejection.
- Cross-circle access denial.
- Transaction rollback and database integrity.
- Receipt integration and verification.
- Fail-closed deployment configuration checks.

Deployment smoke tests used isolated temporary resources
and synthetic Cardano authentication configuration.

The Python network guard restricted Python socket access.
It was not an operating-system-level network sandbox for
external subprocesses.

## 7. Installation and Runtime Requirements

Use the root `requirements.txt` as the authoritative
Python dependency installation source.

The additional dependency inventories are historical
environment records and are not complete substitutes
for the consolidated requirements file.

The genuine Midnight runtime requires Linux-compatible
witness key permissions, approved circuit artifacts,
Node dependencies, the native verifier and the configured
local proof server.

Refer to the runtime documentation in
`policy/midnight/runtime/` for provisioning and integrity
requirements.

The Cardano service supports its own dependency
installation, type checking, build and test workflow
through `cardano/package.json`.

## 8. Repository Integrity

Release preparation verified:

- Professional functional package organisation.
- Python syntax validation across 395 source files.
- Exact staged Git blob verification.
- Preservation of the pinned Midnight worker hash.
- Zero remaining Git whitespace findings.
- Preservation of the original integration workspace.

Two EOF-only formatting corrections were applied after
the selected regression runs. Python AST equivalence
was verified for both files. A complete regression suite
was not repeated solely for those formatting changes.

## 9. Known Limitations and Outstanding Work

- Live Cardano transaction verification remains outstanding.
- RF17 permanent transaction failure and wallet availability
  handling remains outstanding.
- Midnight validation uses genuine off-chain proof generation
  and native verification, not a deployed Midnight contract
  or on-chain Midnight transaction.
- Existing generated circuit artifacts were reused and
  integrity-checked. Independent circuit compilation was
  not completed.
- Generated runtime artifact redistribution remains subject
  to approval.
- Local deployment smoke verification is not full production
  deployment certification.
- Non-blocking dependency deprecation warnings were observed
  during testing.
- Publication scanning is not a guarantee that all possible
  sensitive information has been identified.

## 10. Validation Status

The consolidated backend has completed the recorded local
regression, runtime integrity, deployment configuration
and application startup checks.

The remaining release activities include remote branch
compatibility verification, repository publication review
and the agreed pull request workflow.

Validation results recorded on 5 December 2026.
