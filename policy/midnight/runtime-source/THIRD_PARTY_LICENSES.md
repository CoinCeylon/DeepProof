# Third-Party Licensing and Attribution

## Distribution status

This source-only package has been published in the DeepProof repository. The operational runtime and installed dependencies are not bundled.

DeepProof uses Apache License 2.0.

The Midnight contributor has approved publication of their
contributed implementation under Apache-2.0, subject to
applicable third-party rights and attribution requirements.

The source publication package, its root npm lockfile
metadata and the native verifier Cargo package metadata
declare Apache-2.0. Third-party dependency licence
declarations remain unchanged.

The implementation was developed with AI assistance.
This does not establish independent authorship of every
individual line or eliminate third-party rights.

No existing copyright or attribution notice has intentionally
been removed.

## Midnight Ledger

Official upstream repository:

https://github.com/midnightntwrk/midnight-ledger.git

Release tag: ledger-9.1.0.2

Pinned commit:

055e413da8dca271a8a636544ea85f705936351d

Workspace licence: Apache-2.0.

Direct native dependencies:

- midnight-transient-crypto 3.1.0
- midnight-serialize 1.2.1

The upstream Ledger source is not bundled.

The upstream licence text is preserved in:

licenses/MIDNIGHT-LEDGER-LICENSE.txt

Applicable upstream copyright, SPDX and NOTICE requirements
must be preserved when obtaining, modifying or redistributing
the relevant components.

## Midnight JavaScript dependencies

Previously inspected direct dependency metadata declared
Apache-2.0 for:

- @midnight-ntwrk/compact-runtime 0.21.0
- @midnight-ntwrk/midnight-js-contracts 5.0.1
- @midnight-ntwrk/midnight-js-http-client-proof-provider 5.0.1

The proof-generation worker also imports
@midnight-ntwrk/midnight-js-types through the existing
dependency tree.

Dependencies are obtained using the existing package lockfile.

Installed dependencies are not redistributed.

### Transitive GPL dependency declarations

The published npm lockfile records the following dependencies:

| Dependency | Version | Declared licence |
| --- | --- | --- |
| @subsquid/scale-codec | 4.0.1 | GPL-3.0-or-later |
| @subsquid/util-internal-hex | 1.2.3 | GPL-3.0-or-later |
| @subsquid/util-internal-json | 1.2.5 | GPL-3.0-or-later |

These are third-party dependency declarations, not a change
to the licence of the contributed DeepProof implementation.

The source-only distribution does not bundle these installed
dependencies. Any future distribution of combined dependency
bundles or compiled artifacts requires separate review of
applicable GPL obligations and other third-party terms.

Other transitive dependencies may require additional licence
verification.

This document is not an exhaustive dependency licence
inventory or approval to redistribute dependency bundles.

## Generated Compact artifacts

Recorded compiler version: 0.36.1.

Recorded compiler revision:

7fa3a117c5e7efe9d2c51da04263e5f0b3509144

Recorded language version: 0.28.0.

Recorded runtime version: 0.21.0.

Generated contract files, prover artifacts, verifier artifacts
and externally obtained cryptographic parameters are excluded
pending redistribution review.

Independent source-to-artifact reproduction remains unverified.

## Proof server

Validated image:

midnightntwrk/proof-server:9.0.2

Verified registry digest:

sha256:787ef99db4b4706eb14d94ad389ca45f1c09bcdf740afecb01899bfbda63dc64

The Docker image is obtained separately and is not bundled.

## Excluded private material

Private witness secrets, witness encryption keys, signing keys,
wallet credentials, service tokens and live databases must
never be published.

## Remaining review

Contributor approval for the Apache-2.0 source licence
has been obtained.

Applicable third-party copyright and attribution requirements
remain in effect.

The original runtime upstream attribution document is retained
in licenses/UPSTREAM.md.

Both the verified upstream licence text and the original
runtime licence copy are retained:

- licenses/MIDNIGHT-LEDGER-LICENSE.txt
- licenses/MIDNIGHT-LEDGER-LICENSE

Additional runtime artifacts require separate provenance
and redistribution verification.

The original implementation source bytes are preserved.
Licensing is documented separately rather than changing
the checksum-pinned proof-generation worker.
