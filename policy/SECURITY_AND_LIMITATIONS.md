> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../README.md#testing-and-validation) and [current limitations](../README.md#security-audit-and-limitations).

# Person 5 Security and Distribution Notes

## Verified implementation

- Genuine off-chain Midnight proof generation.
- Independent native cryptographic verification.
- Request-bound version 1 proof context.
- AES-256-GCM encrypted credential witnesses.
- Authoritative membership and policy checks.
- Credential expiry, revocation and replacement checks.
- Two-stage acceptance and durable proof storage.
- Caller-owned transaction handling.
- Historical proof preservation.
- Authenticated credential status and proof generation.
- Request-body size protection.

## Dependency audit

The tested Node dependency tree reports eight moderate
vulnerabilities associated with a transitive @effect/platform
cookie attribute injection advisory:

GHSA-chp3-j5qr-2vfr

The worker uses a local HTTP proof provider and does not
intentionally construct application authentication cookies.

This does not establish that the vulnerability is unreachable.

Do not apply npm audit fix --force without compatibility
review. The proposed fix downgrades the Midnight provider
from 5.0.1 to 4.0.4.

Public deployment requires further dependency security review.

## Licensing

The Node dependency inventory includes MIT, Apache-2.0,
GPL-3.0-or-later, ISC, BSD and 0BSD packages.

Some Midnight packages have missing license metadata.

The native verifier links upstream Midnight Rust dependencies.

Redistribution of compiled binaries and generated artifacts
requires review of the applicable upstream license terms.

Do not interpret successful tests as redistribution approval.

## Runtime limitations

The supplied native executable targets Linux x86-64.
A clean native source rebuild remains unverified.

The implementation uses genuine off-chain Midnight proofs.
It does not perform Midnight on-chain settlement.

The proof server must remain local and must not use verbose
logging that could disclose private proof preimages.

## Shared application integration

The final application must supply:

- Authoritative authenticated user and device identities.
- Circle-specific membership and device trust.
- Authoritative request and challenge lifecycle.
- Shared database connections and transactions.
- Final onboarding and credential provisioning hooks.
- Person 4 evidence acceptance and receipt integration.
- API middleware registration.

Standalone integration tests use real foundation services
with controlled request and finalisation dependencies.

Full consolidated application testing remains mandatory.

## Witness key protection

Never publish encryption keys, credential secrets, witnesses,
proof preimages, session tokens or application databases.

Missing existing encryption keys must not be regenerated
automatically.

The prototype does not implement production-grade external
key management, automated key rotation or disaster recovery.
