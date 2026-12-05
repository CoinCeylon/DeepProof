# DeepProof Midnight Runtime

## Purpose

Genuine off-chain Midnight proof generation and independent
native cryptographic verification for DeepProof corroboration.

No Midnight wallet, NIGHT, DUST, contract deployment or
on-chain Midnight transaction is required by this implementation.

Cardano receipt registration is a separate component.

## Supported environment

The packaged executable was tested under Linux/WSL.
Native Windows and macOS executables are not supplied.

See VERSIONS.txt for the tested dependency versions.

## Installation

The repository contains runtime source, not a complete ready-to-run runtime package.

After obtaining an approved compatible runtime and its compiled circuit artifacts, install locked dependencies:

    npm ci --no-audit --no-fund

If an approved runtime package supplies SHA256SUMS, verify its manifest before use:

    sha256sum -c SHA256SUMS

The application independently enforces pinned worker, native executable and verifier-key integrity checks.

Install the Python dependencies from
policy/requirements-tested.txt in the shared backend environment.

## Proof server

Run the pinned Midnight proof server locally:

    docker run -d \
      --name deepproof-midnight-proof-server \
      -p 127.0.0.1:6300:6300 \
      midnightntwrk/proof-server@sha256:787ef99db4b4706eb14d94ad389ca45f1c09bcdf740afecb01899bfbda63dc64

If the container already exists, inspect and start it instead
of creating another container.

Health check:

    curl http://127.0.0.1:6300/health

Do not enable verbose proof-server logging.
Do not expose the proof server publicly.

## Runtime paths

Worker:
experiments/generate-corroboration-proof.mjs

Native verifier:
native-verifier/target/release/deepproof_verify

Set DEEPPROOF_MIDNIGHT_ROOT to the absolute runtime directory.

## Witness protection

Credential witnesses are encrypted using AES-256-GCM.
The witness encryption key must remain outside the repository.

Use a protected directory with permissions 0700 and a key
file with permissions 0600.

First-time key creation is an explicit administrative operation.
Never regenerate a missing key for an existing witness database.

Never publish keys, witnesses, proof preimages, session tokens
or application databases.

## Verification

The native verifier receives four lowercase SHA-256 hex inputs:

1. Membership identity digest
2. Credential identity digest
3. Credential commitment
4. Authoritative context digest

The serialized proof is supplied through standard input.

Successful verification returns VERIFIED with exit code 0.
Invalid proofs return exit code 2.
Internal verification failures return exit code 3.

No private credential witness is required for verification.

## Native source rebuild

The Rust source and Cargo.lock are included.

The pinned Midnight ledger source must be placed at:

verification-research/midnight-ledger-9.0.2

Required revision:
055e413da8dca271a8a636544ea85f705936351d

Build from native-verifier using:

    cargo build --locked --release --bin deepproof_verify

A Linux native verifier rebuild from the pinned ledger revision was completed and validated on 5 December 2026.

The rebuilt verifier passed the 104-test genuine Midnight security and integration regression. Its validated integrity pin is recorded in VERSIONS.txt and the proof engine.

The generated circuit artifacts were reused from the previously validated local runtime. Independent circuit recompilation and complete clean-machine reproducibility remain unverified.

Rebuilt binaries must undergo security regression testing
and reviewed integrity-pin updates before deployment.

Do not bypass executable or verifier-key integrity checks.

## Integration limitations

This runtime implements genuine off-chain cryptographic proofs.
It does not claim Midnight on-chain settlement.

The shared application must enforce authoritative authentication,
membership, device trust, request lifecycle, policy eligibility,
credential validity and transactional evidence acceptance.

Standalone runtime tests do not replace consolidated application
integration tests.
