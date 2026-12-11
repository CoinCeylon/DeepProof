> **Release reference:** See the final integration status and deployment guide in the root docs directory. Earlier status statements may have been superseded.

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

    npm run build

## Start

    npm start

The service listens on:

    http://127.0.0.1:3001

The health endpoint is:

    GET /health

Service requests require the configured authentication token
through the Authorization Bearer header.

## Validation status

The consolidated backend candidate has passed:

- Locked npm dependency installation.
- Full TypeScript type checking.
- Receipt service compilation.
- All 26 wallet availability regression tests.

Run the complete local TypeScript validation with:

    npm run check

Individual checks:

    npm run typecheck
    npm run build
    npm test

These checks do not submit blockchain transactions.

## Integration status

Live Cardano Preprod verification remains a separate
deployment verification step.

RF17 remains open pending confirmation of permanent
transaction failure and wallet availability handling.
Existing fail-closed protections must be preserved.

Production promotion is not authorized.
