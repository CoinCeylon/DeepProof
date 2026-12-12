# DeepProof Midnight Runtime Source

This directory contains the source implementation and pinned
dependency manifests for Midnight corroboration.

It is separate from the provisioned operational runtime.

## Contents

- Compact corroboration circuit.
- JavaScript proof-generation worker.
- Rust native proof verifier.
- Pinned npm and Cargo dependency manifests.
- Project and upstream licence references.

## Runtime requirements

The source files alone do not constitute a complete executable
Midnight runtime.

The validated implementation additionally requires compatible
generated contract files, circuit artifacts, prover and verifier
artifacts, installed dependencies and the Midnight proof server.

The expected generated artifact directory is:

    generated/person5-context-v1/

This context identifier must not be renamed.

The native verifier requires the matching verifier artifact
at compilation time.

Generated artifacts are excluded pending redistribution review.

## Pinned upstream Ledger dependency

The native Cargo manifest expects the Ledger checkout at:

    verification-research/midnight-ledger-9.0.2/

Official upstream:

https://github.com/midnightntwrk/midnight-ledger.git

Use tag ledger-9.1.0.2 and verify revision:

055e413da8dca271a8a636544ea85f705936351d

The directory name is retained for compatibility with the
existing Cargo manifest.

## Recorded validation

An isolated dependency installation and native verifier
build succeeded using the pinned upstream revision.

The original and rebuilt verifiers passed 20 selected test
cases across 40 executable invocations.

These included genuine-proof verification and rejection of
invalid bindings and malformed proof inputs.

The existing proof server was reused for proof generation.

The rebuilt executable has a different SHA-256 checksum
from the existing backend integrity pin.

Do not substitute a rebuilt executable without reviewed
secure provisioning and compatible integrity pins.

Never bypass artifact integrity checks.

## Limitations

Independent Compact recompilation and complete clean-machine
application installation have not been certified.

The selected verification tests do not establish exhaustive
binary equivalence.

The contributed source publication package declares
Apache-2.0 with contributor approval.

Third-party licences remain applicable. Original upstream
licence and attribution files are retained under licenses/.

Implementation source bytes remain unchanged to preserve
the validated source checksums.

Consult the main DeepProof README for application configuration,
deployment guidance and recorded validation results.

See THIRD_PARTY_LICENSES.md for licensing information.
