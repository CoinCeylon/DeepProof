# Final Security and Dependency Audit

## Scope

This document records the security and dependency checks
performed for the DeepProof UniHack 2026 integrated prototype.

The findings reflect the audits conducted on 11 December 2026.
They do not constitute a penetration test, a comprehensive
security certification or a production-readiness guarantee.

## Dependency audit results

| Component | Findings |
| --- | --- |
| Python environment | 30 packages queried through OSV; no known findings returned |
| Frontend development dependencies | 1 low-severity finding |
| Frontend production dependencies | 0 reported findings |
| Cardano dependencies | 8 moderate and 3 high findings |
| Critical findings in the audited dependencies | 0 reported |

The frontend finding concerns minimatch 11.0.9.

The Cardano audit identified findings involving the Mesh SDK
dependency tree, including the following high-severity
dependency findings:

- @fastify/busboy 2.1.1
- ip-address 9.0.5
- undici 5.29.0

Audit counts can include inherited dependency findings and
should not be interpreted as distinct exploitable application
vulnerabilities.

The Python audit also confirmed successful pip dependency
consistency checks and matching pinned requirements.

## Dependency preservation decision

The team retained the validated dependency versions and
lockfiles for the hackathon prototype.

An isolated remediation trial reduced the frontend audit
count from one to zero and the Cardano count from eleven
to nine. The trial changes were not incorporated into
the final system.

Further remediation may require compatibility-sensitive
changes to the Cardano SDK dependency tree.

No forced dependency upgrade was applied to the final system.

Before a production deployment, the outstanding findings
must be investigated, remediated where applicable and
subjected to regression and integration testing.

## Private configuration and credentials

The original 893-file application distribution was verified
against its SHA-256 manifest.

A local comparison checked 44 credential-like test locations
and 886 text files against the known private Cardano
configuration values. No matches were detected.

This comparison did not establish the absence of every
possible secret or independently verify personal password
non-reuse.

Actual wallet credentials, service authentication secrets,
private runtime configuration and live databases are not
intended for inclusion in the public submission.

Private operational values must be provisioned locally
through the documented configuration process.

## Cryptographic and receipt integrity

The validated actual-account integration uses genuine
Midnight proof verification and Cardano preprod registration.

The final live receipt audit confirmed:

- 10 confirmed Cardano receipts.
- 10 unique transaction hashes.
- 10 completed application recovery records.
- No unresolved Cardano submission intents.

Historical trust is evaluated separately from current trust.

Receipt registration failures do not reverse an already
persisted authoritative verification outcome.

## Deployment limitations

DeepProof is a validated hackathon prototype.

Clean-machine deployment, unrestricted public production
exposure and exhaustive visual wireframe compliance have
not been independently certified.

The private Midnight runtime and Cardano configuration
must be provisioned separately.

## Licence

The Apache 2.0 licence is retained from the original
licence contribution in pull request #16.

Third-party components remain subject to their applicable
licences, copyright notices and attribution requirements.

## Supporting documentation

- [Final integration status](FINAL_INTEGRATION_STATUS.md)
- [Deployment guide](DEPLOYMENT_GUIDE.md)
- [Documentation index](INDEX.md)
