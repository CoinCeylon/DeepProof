# DeepProof - Person 4 Final Backend Handover

## Delivery status

Person 4 independent backend implementation and validation
are ready for shared integration review.

Final commit:
`8c7221c29a1c32e58eb60d9513326a141034fa33`

Branch:
`feature/person4-final-compatibility`

Production activation remains disabled.

## Package usage

- `backend-reference/` contains the committed repository
  reference, excluding prohibited sensitive/runtime files.
- `final-compatibility-overlay/` contains the exact 18 files
  changed by the final Person 4 compatibility commit.
- `documentation/` contains the updated test results and
  handover instructions.
- `evidence/` contains selected validation summaries and
  fingerprints.
- `PACKAGE_MANIFEST.json` records archived file identities.

The backend reference includes shared baseline modules.
It is NOT a replacement for other members' latest work.

The compatibility overlay assumes the parent baseline
`195556e6f82563b6e93abc2719ecc24077596069`.

Do not apply the overlay blindly to a different baseline.
Compare module ownership, dependencies and shared contracts.

## Person 4 responsibilities

- Corroboration acceptance and atomic evidence persistence.
- Historical evidence retrieval and retry validation.
- Receipt construction and verification.
- Cardano registration, confirmation and recovery.
- Durable submission identity and idempotency.
- Preservation of accepted evidence and receipt identities.

## Shared integration responsibilities

### Person 1 - Identity and foundation

Integrate authoritative session/device identity, protected
signing, credential history, membership and trust references.
Confirm migration ordering and historical credential semantics.

### Person 2 - Request and challenge lifecycle

Integrate the authoritative HTTP submission context,
request/challenge lifecycle, cancellation, timing and
idempotency transport contract.

Preserve original submission identity and timestamps.
Use the agreed lifecycle and cancellation transaction boundary.

### Person 3 - Decisions and finalisation

Preserve authoritative finalisation records and caller-owned
transaction boundaries. Receipt triggering occurs after
finalisation commit.

Receipt failures must not invalidate committed finalisation.

### Person 5 - Policy and Midnight

Integrate genuine Midnight proof verification and durable
proof retrieval with the nine-field proof submission contract.

Preserve response binding, policy version, proof context,
credential references and verifier provenance.

Do not reconstruct process-local verification provenance
after restart without an authorized verification mechanism.

### Shared integration owner

Resolve consolidated startup, dependency wiring, HTTP router
activation, authoritative migration ordering, configuration
and complete end-to-end regression validation.

Do not replace other members' final source with older
reference files from this package.

## Preservation requirements

Do not regenerate accepted submission identities, evidence
identities, receipt IDs, salts, commitments or transaction
hashes during integration or migration.

Do not overwrite existing receipt databases.

Preserve SQLite WAL/SHM files where applicable and use
consistent backups before migration.

Do not resubmit ambiguous or previously attempted Cardano
transactions automatically.

## Runtime and configuration

Use the repository dependency manifests and the existing
Person 4 handover document for runtime configuration.

Supply environment variables through private configuration.

Wallet mnemonic, Blockfrost credentials, service tokens,
personal databases and installed dependencies are not
distributed in this package.

## Remaining validation boundaries

- Authoritative shared identity and lifecycle integration.
- Genuine Midnight end-to-end verification.
- Consolidated migration and startup.
- Shared HTTP transport and idempotency activation.
- Consolidated backend and frontend end-to-end testing.
- Historical 39-group count not independently reconciled.
- Original RF17 write exit status unresolved despite all
  behavioural assertions and successful restart validation.
- Automatic abandoned wallet ownership release is not
  implemented; do not bypass durable ownership safeguards.

Person 4 frontend integration remains a separate workstream.

## Activation

Do not enable production acceptance or mainnet operation
merely because independent Person 4 tests passed.

No GitHub push or merge was performed by package creation.

## Final independent validation addendum

FINAL INDEPENDENT VALIDATION ADDENDUM
Checkpoint: 3C25C-D.2
Source commit: 8c7221c29a1c32e58eb60d9513326a141034fa33

This addendum supersedes earlier statements that fresh dependency
installation, independent startup or RF17 native exit validation
remain outstanding.

COMPLETED VALIDATION

- RF17 permanent failure write: 24/24 assertions, native exit 0.
- RF17 restart: 6/6 assertions, native exit 0.
- Fresh Python virtual environment and requirements installation: PASS.
- Python dependency consistency (pip check): PASS.
- Fresh Cardano npm ci: PASS, 284 packages installed.
- TypeScript no-emit compilation and service compilation: PASS.
- Python application isolation/startup tests: 9/9, native exit 0.
- Python database initialization and external connection refusal: PASS.
- Cardano application-level isolation preflight: 7/7 PASS.
- Actual compiled Cardano service startup: PASS.
- Authenticated health endpoint: HTTP 200.
- Unauthenticated health endpoint: HTTP 401.
- Cardano network: preprod.
- Fresh Cardano SQLite integrity and foreign key checks: PASS.
- Receipt, submission intent, wallet owner and resolution rows: 0.
- Temporary Cardano service stopped after validation.
- Original source, ZIP and previous evidence preserved.
- No additional blockchain transaction authorized or submitted.

VALIDATION SCOPE AND LIMITATIONS

The Python startup tests use the actual delivered application through
ASGI TestClient. They do not establish consolidated production startup.

The Cardano startup check uses the actual compiled service with a
temporary loopback listener and application-level isolation guards.
These safeguards are not an operating-system sandbox.

The initial Python and Cardano startup failures were caused by the
temporary validation guards. The guards were corrected without
changing the delivered application source.

RF17 was repeated with synthetic transaction data in a fresh isolated
database. Both native exit codes were captured successfully. This
replaces the practical validation gap but does not reconstruct the
missing historical write-process exit code.

The historical count of 39 Cardano regression groups is not
independently reconciled. The original 16-script registry and verified
individual results remain the supported evidence. No additional test
count is inferred from the historical 39-group statement.

Python dependency installation was validated using the delivered
requirements manifest. The observed installed versions are included
as evidence, not as a newly imposed dependency lock.

Python deprecation and pytest import-rewrite warnings were observed.
They did not prevent the successful startup validation.

The genuine preprod registration, blockchain confirmation and
application reconciliation evidence remain preserved from the
previous authorized execution.

Shared integration dependencies, genuine Midnight runtime wiring,
authoritative session and historical credential integration, shared
migration and consolidated end-to-end validation remain subject to
the team integration process.

Production activation remains DISABLED.
No GitHub push or pull request was performed.
