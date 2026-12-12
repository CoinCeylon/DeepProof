> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../../README.md#testing-and-validation) and [current limitations](../../README.md#security-audit-and-limitations).

# Person 4 - Final Backend Handover

## Status

Independent Person 4 backend implementation and validation
are complete.

The final repository regression passed all 2,583 collected
Python tests. Two additional isolated concurrent acceptance
tests passed separately. Cardano wallet availability tests
passed 26/26 and TypeScript compilation passed.

See PERSON4_TEST_RESULTS.txt for validation scope and counts.

## Delivered responsibilities

- Corroboration acceptance and transactional revalidation.
- Durable verified-proof preparation and historical retry.
- Atomic accepted policy decision and evidence persistence.
- Original submission identity and timestamp preservation.
- Session-bound acceptance and durable idempotency.
- Historical credential and signature validation.
- Strict HTTP acceptance and error-response contracts.
- Receipt construction, persistence and retrieval.
- Cardano registration, verification and recovery boundaries.
- Wallet availability and permanent-failure handling.

## Acceptance and persistence guarantees

Proof verification and durable proof preparation precede
the acceptance write transaction.

Acceptance revalidates the relevant lifecycle, membership,
device, policy and duplicate-member conditions.

Accepted policy decisions and evidence are persisted
atomically using the caller-owned transaction.

Historical retries preserve the original accepted identity,
timestamp, proof reference, policy decision and signed
evidence.

Different-key concurrent submissions by the same member
cannot both become accepted corroborations.

An unaccepted durable proof is not an accepted policy
decision or accepted evidence record.

## Shared integration requirements

The following requirements remain subject to consolidated
integration. Independent validation does not remove these
release prerequisites.

| ID | Requirement | Remaining integration boundary |
|---|---|---|
| R01 | Session boundary | Authoritative shared session provider and middleware |
| R02 | HTTP acceptance contract | Shared router and final response/error mapping |
| R03 | Durable idempotency | Shared transport, key contract and migration wiring |
| R04 | Historical binding | Production signing and authoritative historical keys |
| R05 | Missing source dependency | Obtain authoritative missing credential commitment dependency |
| R06 | Genuine Midnight verification | Integrate the existing Person 5 implementation |
| R07 | Proof runtime | Configure the genuine verifier runtime and dependencies |
| R08 | Genuine proof validation | Validate the integrated proof path end to end |
| R09 | Receipt recovery | Validate actual shared runtime and recovery orchestration |
| R10 | Foundation | Integrate authoritative Person 1 foundation interfaces |
| R11 | Historical references | Authoritative lifecycle events and key-history integration |
| R12 | Migration | Shared migration ordering and historical database preservation |
| R13 | Activation | Keep production activation disabled until release gates pass |

R06-R08 describe one shared genuine Midnight integration
boundary, not three missing Person 4 implementations.

R05 is an unresolved source dependency, not evidence that
Person 5 has not implemented its assigned functionality.

## Person 2 integration

Preserve the original HTTP receipt timestamp throughout
submission processing, verification, acceptance and retry.

The shared HTTP boundary must align the provisional
100000-byte body limit, 87384-character proof limit and
65536-byte decoded proof limit with the agreed contracts.

The final shared router must adapt the Person 4 acceptance
result and error contract without inventing successful
responses after failed or uncertain acceptance.

The proposed HTTP idempotency transport must be coordinated
with Person 2 and the consolidation owner.

## Person 3 integration

Finalisation remains authoritative and immutable.

Receipt processing occurs after finalisation commit.
Receipt failures must not roll back a committed finalisation.

Preserve the existing finalisation identity and outcome
when retrying or recovering receipt registration.

## Person 5 integration

Use the authoritative nine-field proof submission contract,
including the corroboration response.

Preserve proof identity, digest, context binding, original
timestamps, credential metadata and verification metadata.

Do not substitute controlled test verification for genuine
Midnight verification.

## Migration and historical preservation

Do not delete or recreate historical evidence, proof,
policy-decision or receipt records.

Preserve receipt identifiers, salts, commitments and
transaction hashes.

Apply shared schema migrations in dependency order using
the authoritative migration process.

Do not include local databases, WAL/SHM files, credentials,
private keys, wallet mnemonics or environment secrets in
the repository handover.

## Release limitations

Independent offline validation is complete.

Genuine Midnight verification, live Cardano operation and
consolidated end-to-end operation are not established by
these offline tests.

The original RF17 write-process exit status and historical
39-group Cardano inventory remain documented evidence
limitations.

Production activation remains disabled.

## Frontend

Person 4 frontend implementation follows this backend
handover and must reuse the shared frontend foundation,
authentication, API conventions and navigation.
