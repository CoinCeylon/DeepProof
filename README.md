# DeepProof

DeepProof is a trusted-circle request verification system designed
to help users assess suspicious requests through authenticated
sender decisions, trusted corroboration and policy enforcement.

## Backend architecture

| Directory | Responsibility |
|---|---|
| api/ | Unified application API |
| app/ | Authentication, identity, database and integration services |
| request_management/ | Request and challenge lifecycle |
| decisions/ | Signed decisions, outcomes and finalisation |
| policy/ | Policy enforcement and Midnight proof verification |
| cardano/ | Blockchain receipt registration and verification |
| shared/ | Shared contracts and utilities |
| tests/ | Consolidated backend regression tests |
| docs/ | Technical documentation |

## Application entry points

- main.py: Application factories.
- deployment.py: Consolidated deployment entry point.
- recover_receipts.py: Durable receipt recovery entry point.

## Security architecture

The backend combines authenticated account sessions, trusted device
signatures, versioned policy evaluation, historical evidence
preservation and durable receipt processing.

Midnight provides zero-knowledge proof generation and verification.
Cardano Preprod provides receipt commitment registration.

Receipt contents and private witness material must not be published
to the blockchain.

## Installation

Use Python 3.14 and install the shared backend dependencies:

    python -m pip install -r requirements.txt

Install and validate the Cardano service separately:

    cd cardano
    npm ci
    npm run check

Return to the repository root before running Python tests.

The Cardano service requires its own Node.js dependencies and
protected environment configuration.

Genuine Midnight operation requires the compatible Linux runtime,
compiled circuit artifacts, native verifier, proof server and a
protected witness encryption key.

See policy/midnight/runtime/README.md and
policy/midnight/runtime/DISTRIBUTION_STATUS.md.

Complete clean-machine runtime reproduction must be verified
before claiming independently reproducible deployment.

## Documentation

- [Documentation index](docs/INDEX.md)
- [Policy integration](policy/INTEGRATION_HANDOVER.md)
- [Policy security and limitations](policy/SECURITY_AND_LIMITATIONS.md)
- [Cardano service](cardano/README.md)

## Security precautions

Never commit real environment files, private keys, witness keys,
wallet mnemonics, access tokens or operational databases.

## Testing

The repository includes application, policy, cryptographic,
database, lifecycle and integration tests.

Tests requiring genuine Midnight infrastructure must be executed
in a compatible configured environment.

Legacy tests are retained separately for historical reference.

## Project status

The consolidated backend has undergone integration and deployment
verification. Repository restructuring requires renewed regression
and deployment verification before final delivery.
