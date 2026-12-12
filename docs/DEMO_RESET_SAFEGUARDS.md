> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../README.md#testing-and-validation) and [current limitations](../README.md#security-audit-and-limitations).

# DeepProof Demo Reset Safeguards

## Purpose

The demo reset operation is intended for controlled,
offline demonstration database maintenance.

It must not run while application servers or unrelated
database writers are active.

## Concurrent reset coordination

The reset operation uses two coordination mechanisms:

1. A non-blocking process-local thread lock.
2. An exclusively created demo-reset.lock file.

The thread lock prevents overlapping reset operations
within the same Python process.

The lock file prevents cooperating reset processes
from resetting the same demonstration database
simultaneously.

Coordination is acquired before the clock protection
context and before database preparation begins.

## Lock lifecycle

The lock file is stored in the dedicated local
demonstration database directory.

It contains the process ID of the reset operation.

Successful resets and ordinary operation failures
release the coordination locks.

If a lock already exists, another reset is refused.

## Interrupted operation recovery

An unexpected process termination may leave a lock file.

Do not automatically remove an existing reset lock.

Before considering manual removal:

- Stop all backend processes and reset operations.
- Inspect the recorded process ID.
- Confirm that no reset operation remains active.
- Inspect the active database, prepared files and backups.
- Validate database integrity and foreign keys.
- Preserve existing backups.
- Remove the stale lock only after confirming that
  recovery is safe.

A process ID alone does not prove that an operation
is still active or has terminated.

## Existing protections retained

- Dedicated local demo database path validation.
- Explicit demonstration mode requirement.
- SQLite sidecar detection.
- Isolated database preparation.
- Original database backup.
- Existing signing key preservation by default.
- Replacement database integrity validation.
- Atomic file replacement.
- Demo clock restoration on tested operation failures.

## Regression coverage

- Concurrent thread reset refusal.
- Existing lock file preservation.
- Lock release following preparation failure.
- Independent Python process reset refusal.
- Successful sequential reset operations.

Verified results:

Reset regression: 34 passed.

Targeted integration regression: 182 passed.

## Limitations

This is cooperative reset coordination, not a global
database access lock.

Direct preparation calls, offline migrations and
unrelated database writers do not acquire this lock.

The offline maintenance requirement remains mandatory.

A failure during cleanup after successful database
replacement may require manual recovery.

The local demonstration directory must remain under
exclusive operator control.

Database backups may contain simulated signing keys
and must never be committed to Git or publicly shared.
