# DeepProof - Deployment Guide

## 1. Deployment architecture

The integrated application requires:

- Python FastAPI backend.
- React and TypeScript frontend.
- Cardano receipt service.
- Genuine Midnight proof runtime.
- Protected persistent database storage.

The verified local environment used Windows and WSL Ubuntu, Python 3.14.4 and Node.js 24.23.0.

Private configuration and runtime artifacts must be provisioned separately.

## 2. Backend installation

From the repository root in Linux or WSL:

    python -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python -m pip check

The requirements.txt file contains the declared direct dependencies.

The requirements-local.txt file records an earlier local dependency inventory and is not a complete replacement for requirements.txt.

Do not automatically upgrade or downgrade the agreed dependencies.

## 3. Frontend installation

From the repository root:

    cd frontend
    npm ci
    npm run typecheck:test
    npm test
    npm run build

Start the development frontend:

    npm run dev

Use the actual application entry point rather than isolated development preview HTML files.

Configure backend connectivity according to the frontend configuration and browser authentication requirements.

## 4. Cardano service installation

From the repository root:

    cd cardano
    npm ci
    npm run check

Provision the private environment configuration using cardano/.env.example as the variable-name reference.

| Variable | Purpose |
| --- | --- |
| BLOCKFROST_PROJECT_ID | Private Blockfrost credential |
| CARDANO_WALLET_MNEMONIC | Private preproduction wallet material |
| DEEPPROOF_CARDANO_SERVICE_TOKEN | Service authentication |
| DEEPPROOF_RECEIPT_DB_PATH | Persistent receipt database location |

Use a dedicated Cardano preproduction wallet.

The backend and Cardano service must use matching service authentication tokens.

After configuration and successful build:

    npm start

Never commit the populated environment file.

## 5. Midnight runtime provisioning

Provision the approved genuine Midnight runtime separately.

Required runtime material includes:

- Proof generation worker.
- Generated contract artifacts.
- Prover and verifier artifacts.
- Native verification executable.
- Protected witness key.
- Compatible Node.js runtime.
- Configured Midnight proof service.

The application validates pinned runtime artifacts.

Do not bypass runtime integrity checks or rename cryptographic context identifiers.

The witness key must remain private and access-restricted.

## 6. Required backend configuration

The deployment.py entry point requires the following environment variables:

| Variable | Requirement |
| --- | --- |
| DEEPPROOF_DB_PATH | Absolute database path |
| DEEPPROOF_MIDNIGHT_ROOT | Absolute existing runtime directory |
| DEEPPROOF_WITNESS_KEY_PATH | Absolute existing protected witness key file |
| DEEPPROOF_CARDANO_SERVICE_TOKEN | Matching private service authentication token |
| DEEPPROOF_ALLOWED_REQUEST_TYPES | Non-empty comma-separated request types |
| DEEPPROOF_SUPPORTED_CURRENCIES | Comma-separated currencies or explicitly empty |
| DEEPPROOF_RECIPIENT_REQUIRED_TYPES | Comma-separated request types or explicitly empty |

Configuration values must not contain leading or trailing whitespace.

Collection values must not contain duplicate entries or empty items.

The database parent directory must already exist.

The witness key must not be a symbolic link.

The configured database must match the active application database.

DEEPPROOF_DEMO_AUTH must not be set to 1.

Provision these settings securely in the backend process environment before startup.

The approved request types and currencies must match the intended application policy.

Additional browser authentication and service connection settings must follow the corresponding application configuration.

## 7. Backend startup

After completing secure configuration and runtime provisioning, run from the repository root:

    python deployment.py

The verified deployment entry point configures:

- Host: 127.0.0.1
- Port: 8000
- Workers: 1
- Access logging: disabled

Do not change the worker count without reviewing database concurrency and durable recovery behaviour.

## 8. Local service topology

The tested integration environment used:

| Component | Port |
| --- | --- |
| Frontend | 5173 |
| Backend | 8000 |
| Cardano receipt service | 3001 |
| Midnight proof service | 6300 |

Start and configure the required proof and Cardano services before exercising blockchain-connected workflows.

These are local integration ports, not instructions to expose private services publicly.

## 9. Database protection

Use separate persistent application and receipt databases.

Never run regression tests against live databases.

Preserve:

- Accepted signed evidence.
- Historical trust records.
- Authoritative timestamps.
- Policy decisions.
- Receipt identities and salts.
- Blockchain commitments and transaction hashes.
- Durable submission and recovery records.

Do not manually clear wallet ownership or uncertain submission records.

Interrupted operations may require authorised operator reconciliation.

## 10. Regression validation

Frontend:

    cd frontend
    npm run typecheck:test
    npm test
    npm run build

Cardano:

    cd cardano
    npm run check

Backend tests require an isolated environment, temporary database paths and the approved Midnight runtime where applicable.

Use native pytest temporary-directory naming.

Never inherit live database or wallet configuration into automated tests.

## 11. Functional deployment verification

After starting the configured services:

1. Verify runtime integrity and service connectivity.
2. Register an actual test account.
3. Complete membership and device approval.
4. Exercise direct sender verification.
5. Exercise genuine Midnight corroboration.
6. Verify Cardano preproduction receipt registration.
7. Download and independently verify the receipt.
8. Confirm historical evidence remains correctly distinguishable from current device trust.

Reachable ports alone do not establish functional readiness.

## 12. Security and deployment limitations

DeepProof is an integrated hackathon prototype.

The source repository intentionally excludes private wallet credentials, witness keys, service tokens, private runtime artifacts and live databases.

A repository checkout alone is insufficient for genuine blockchain-connected operation.

Independent clean-machine deployment has not been certified.

Known dependency vulnerability findings and the completed Python OSV audit are documented in [Final Security Audit](FINAL_SECURITY_AUDIT.md). The [Final Integration Status](FINAL_INTEGRATION_STATUS.md) defines the current release scope.

No dependency upgrades or downgrades were applied during final distribution preparation.
