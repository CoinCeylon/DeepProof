# DeepProof

DeepProof is a trusted-circle request verification system that combines authenticated sender decisions, trusted-device evidence, privacy-preserving corroboration and independently verifiable receipts.

## Core functionality

- Account registration, authentication and profile management.
- Authenticated password changes and session invalidation.
- Trusted-circle creation and invitation-based onboarding.
- Separate membership and device approval.
- Additional-device registration and device compromise reporting.
- Request creation and eligible-sender selection.
- Direct sender confirmation and rejection.
- Corroboration using genuine Midnight proofs.
- Policy-controlled timing, expiry and cancellation.
- Durable finalisation and receipt registration recovery.
- Receipt retrieval, download and independent verification.
- Cardano preproduction commitment registration and verification.
- Historical trust verification independent of current device trust.

## Verification outcomes

| Backend outcome | User-facing outcome |
| --- | --- |
| DIRECTLY_AUTHORISED | Directly Authorised |
| REJECTED | Rejected |
| CORROBORATED_NOT_AUTHORISED | Not Directly Authorised |
| UNVERIFIED | Unverified |

Corroboration provides supporting evidence, not direct sender authorisation.

## Architecture

The React and TypeScript frontend communicates with the Python backend through authenticated APIs.

The backend owns account identity, membership, device trust, request lifecycle, eligibility, policy decisions and final outcomes.

Midnight supports privacy-preserving corroboration. Cardano preproduction provides independently verifiable receipt commitments without publishing complete private receipts.

## Repository structure

    DeepProof/
    |-- api/                  API integration
    |-- app/                  Account and identity services
    |-- cardano/              Cardano receipt service
    |-- decisions/            Decisions and recovery
    |-- docs/                 Technical documentation
    |-- frontend/             React application
    |-- policy/               Policy and Midnight integration
    |-- request_management/   Request and receipt services
    |-- shared/               Shared backend utilities
    |-- tests/                Backend regression tests
    |-- clock.py
    |-- deployment.py
    |-- main.py
    |-- recover_receipts.py
    |-- legacy_receipt_fixtures.py
    |-- requirements.txt
    |-- requirements-local.txt
    |-- pytest.ini
    |-- .gitignore
    |-- .gitattributes
    |-- README.md

## Technology stack

- Python and FastAPI
- React, TypeScript and Vite
- SQLite
- Midnight proof generation and verification
- Cardano preproduction network
- Mesh SDK and Blockfrost
- Node.js and Express
- pytest, Vitest and React Testing Library

## Validation

| Validation | Recorded result |
| --- | --- |
| Backend regression | 8,881 passed across combined runs |
| React regression | 2,755 passed |
| Frontend TypeScript checks | Passed |
| Frontend production build | Passed |
| Cardano unit tests | 26 passed |
| Cardano TypeScript and build | Passed |
| Midnight runtime integrity | Passed |

## Installation and operation

Component-specific instructions are available in:

- [Frontend](frontend/README.md)
- [Cardano service](cardano/README.md)

Private runtime artifacts, wallet credentials, service tokens, witness keys and live databases are intentionally excluded.

A repository checkout requires additional secure provisioning before the genuine blockchain-connected system can operate.

## Security and limitations

DeepProof is an integrated hackathon prototype, not an independently audited production financial authorisation service.

The actual-account application is the final demonstration scope. Historical development previews are not the production verification workflow.

Dependency versions remain at the agreed integration baseline. Known vulnerability findings and incomplete security checks are not represented as resolved.

Never commit real wallet credentials, private keys, witness keys, service tokens, account credentials or live databases.

Historical integration handovers are retained for engineering traceability.

## Final release documentation

- [Final integration status](docs/FINAL_INTEGRATION_STATUS.md)
- [Deployment guide](docs/DEPLOYMENT_GUIDE.md)
- [Technical documentation index](docs/INDEX.md)
