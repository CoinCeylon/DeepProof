# DeepProof Cardano Service

## Overview

The Cardano service provides DeepProof receipt registration,
commitment generation, blockchain verification, persistent
receipt storage and transaction recovery.

It communicates with the Python backend through an
authenticated local HTTP interface.

## Requirements

- Node.js
- npm
- Blockfrost project credentials
- A configured Cardano wallet
- Shared backend-to-Cardano authentication token

## Installation

From the repository root:

    cd cardano
    npm ci

## Configuration

Use .env.example as the configuration reference.

Required environment variables:

- BLOCKFROST_PROJECT_ID
- CARDANO_WALLET_MNEMONIC
- DEEPPROOF_CARDANO_SERVICE_TOKEN

Optional environment variable:

- DEEPPROOF_RECEIPT_DB_PATH

The authentication token must contain 32-256 URL-safe
characters and must match the token configured in the
Python backend.

Ensure these variables are available to the service process
before starting it.

Never commit actual credentials, wallet mnemonics,
authentication tokens or local receipt databases.

## Build

    npx tsc -p tsconfig.block4C.json

## Start

    node dist/cardano-server.js

The service listens on:

    http://127.0.0.1:3001

The health endpoint is:

    GET /health

Service requests require the configured authentication token
through the Authorization Bearer header.

## Validation status

The Person 4 independent backend candidate completed:

- 1967 Python regression tests
- 39 transaction and recovery assertion groups
- TypeScript compilation validation

These results apply to the accepted independent candidate,
not the final merged team repository.

The default npm test script is not a configured test suite.

## Integration status

Full teammate integration and end-to-end validation remain
pending.

RF17 remains open for permanent transaction failure and
wallet availability handling. Existing fail-closed
protections must be preserved.

Production promotion is not authorized.
