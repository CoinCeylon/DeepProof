# Cardano Service - Third-Party Licensing

## DeepProof implementation

The original contributed DeepProof Cardano service implementation
is licensed under Apache-2.0, as documented in the repository's
[root LICENSE](../LICENSE).

The Cardano contributor approved alignment of the original
contributed implementation with the repository's Apache 2.0
licensing. This does not relicense third-party software or remove
applicable upstream copyright and attribution requirements.

The package.json licence and the root package-lock.json licence
declare Apache-2.0.

## Direct dependencies

The following declarations are recorded in the pinned npm lockfile.

| Dependency | Locked version | Declared licence |
| --- | --- | --- |
| @meshsdk/core | 1.9.1 | Apache-2.0 |
| cors | 2.8.6 | MIT |
| dotenv | 18.0.10 | BSD-2-Clause |
| express | 5.3.0 | MIT |
| json-canonicalize | 3.0.1 | MIT |
| @types/cors | 2.8.19 | MIT |
| @types/express | 5.0.6 | MIT |
| @types/node | 26.6.6 | MIT |
| tsx | 4.23.15 | MIT |
| typescript | 7.0.2 | Apache-2.0 |

## Transitive dependency review

The lockfile inventory contains 333 dependency entries, including
platform-specific and optional packages. These entries are not
necessarily 333 distinct packages installed on a particular system.

The following declarations require additional attention when
evaluating redistribution obligations.

| Dependency | Locked version | Declared licence |
| --- | --- | --- |
| @cardano-ogmios/client | 6.9.0 | MPL-2.0 |
| @cardano-ogmios/schema | 6.9.0 | MPL-2.0 |
| webextension-polyfill | 0.8.0 | MPL-2.0 |
| fraction.js | 4.0.1 | MIT OR GPL-2.0 |
| dom-walk | 0.1.2 | Not recorded in lockfile |
| i | 0.3.7 | Not recorded in lockfile |

MPL-2.0 dependencies retain their own licence and applicable
file-level obligations.

The fraction.js declaration offers an MIT or GPL-2.0 licensing
alternative. Any redistribution relying on the MIT alternative
must satisfy its applicable terms.

Missing lockfile licence declarations do not establish that a
package is unlicensed or free of copyright restrictions. The
corresponding upstream licence texts require separate verification.

## Distribution scope

The Git repository publishes the Cardano implementation source
and dependency manifests. Installed npm dependencies, compiled
service output, operational wallet credentials and private receipt
databases are not bundled in the Cardano source directory.

All third-party dependency licence declarations remain unchanged.
Dependency versions, resolved package references and integrity
hashes remain unchanged.

The lockfile inventory is a metadata-level review, not a complete
legal determination of every upstream licence or attribution
requirement.

Before distributing installed dependencies, combined bundles or
compiled artifacts, verify the applicable upstream licence texts,
copyright notices, attribution requirements and redistribution
conditions.

This document supplements, but does not replace, applicable
third-party licence texts or notices.
