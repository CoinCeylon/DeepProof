> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../../README.md#testing-and-validation) and [current limitations](../../README.md#security-audit-and-limitations).

# DeepProof Foundation Demo Reset

Owner: Person 1

## Purpose

Restore the seeded local demonstration environment for
repeatable demonstrations and integration testing.

This is a simulated development tool, not a production
database administration tool.

## Requirements

- Run commands from the official repository root.
- Activate the existing Python virtual environment.
- Stop all backend processes before resetting.
- Use the dedicated local demonstration database.
- Never store real wallet keys or production secrets
  in demonstration storage.

## Windows PowerShell setup

```powershell
.\.venv\Scripts\Activate.ps1
New-Item -ItemType Directory -Force local-test-data
$env:DEEPPROOF_DB_PATH = Join-Path (Get-Location).Path "local-test-data\demo.db"
$env:DEEPPROOF_DEMO_AUTH = "1"
```

## Reset command

```powershell
python -m app.demo_reset --confirm
```

The reset prepares and validates a fresh database before
replacing the active demonstration database.

Existing databases are backed up automatically.
Simulated Ed25519 signing keys are preserved by default.

To intentionally regenerate simulated signing keys:

```powershell
python -m app.demo_reset --confirm --new-keys
```

Regenerating keys changes device public keys and may
affect verification of previously exported evidence.

## Seeded environment

- Four demonstration users.
- Five registered devices.
- Four active circle memberships.
- Five simulated signing-key pairs.
- Initial device trust and membership history.
- Alex as demonstration administrator.

Workflow tables are replaced with freshly initialised tables.

## Safety restrictions

Explicit demonstration mode and confirmation are required.

Database paths outside the dedicated demonstration
destination are refused.

Redirected demonstration directories and databases
are refused.

SQLite WAL, SHM and journal sidecar files cause refusal.

These checks do not guarantee detection of every running
backend process or filesystem race.

All backend processes must be stopped manually before reset.

Do not execute reset inside a live acceptance transaction
or production application worker.

## Git and local storage

The local-test-data directory is excluded from Git.

Database files, backups and local preview files must
not be committed.

Git exclusion does not prevent cloud synchronisation.

Keep real credentials outside demonstration storage.

## Demonstration controls

- Administrator-controlled clock advancement: 1, 5 or 10 minutes.
- Owner-only device compromise reporting.
- Simulated user and device selection.
- Circle and device management.
- Mum tablet compromise shortcut.
- Offline reset instructions.

The browser reset control provides instructions only.
It does not directly rewind the running backend clock.

The independent frontend requires shared application integration.

## Testing

```powershell
python -m pytest tests/test_demo_reset.py tests/test_demo_controls.py tests/test_integrated_demo_controls.py -q
```

Full consolidated regression:

```powershell
python -m pytest -q
```

## Outstanding integration requirements

- Authoritative credential registry integration.
- Policy and credential provisioning during reset.
- Populated policy, proof and accepted evidence reset tests.
- Safe direct browser clock reset coordination.
- Concurrent process reset safeguards.
- Shared frontend migration.
- External Cardano receipt storage coordination.

Resetting local SQLite storage does not remove existing
blockchain commitments.

Review the final integrated reset when the remaining
team components are connected.


## Additional Integration Safeguards

### Credential registry

- Fresh demonstration databases contain no previous credentials.
- Original credential commitments, versions and lifecycle
  records remain available in the database backup.
- Historical credential validity can be checked against
  the original backup.
- Fresh credential issuance starts a new lifecycle.

### Signature verification

- Original signatures remain cryptographically valid
  after subsequent device compromise.
- New signing from compromised devices is refused.
- Preserving signing keys retains cryptographic compatibility.
- Regenerating signing keys invalidates old signatures
  against the replacement public keys.
- Original backup keys and trust history remain available
  for historical verification.

### Clock failure protection

The original simulated clock offset is restored when
database preparation, key preservation or database
activation fails before successful replacement.

Successful reset clears the simulated clock offset.

### Verification

Additional regression coverage includes:

- Three credential reset tests.
- Two actual signature verification tests.
- Five clock failure protection tests.
- Six credential history consistency tests.

### Remaining limitations

Reset remains strictly offline and is not database migration.
Concurrent backend processes are not supported during reset.

Preserved signing keys do not establish continuity of
historical authorization across demonstration resets.

Populated policy, receipt and fully integrated accepted
evidence reset coverage remains outstanding.
