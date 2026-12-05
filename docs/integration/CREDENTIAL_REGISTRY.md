# DeepProof - Credential Registry Integration

Owner: Person 1

## 1. Implementation scope

The authoritative credential registry is implemented in:

    app/credential_registry.py

Database initialization is integrated into:

    app/database.py

The registry manages public credential commitments, issuance,
replacement, revocation and historical validity.

It does not generate credential secrets, derive cryptographic
commitments or verify genuine Midnight proofs.

No raw credential secrets are stored by this module.

## 2. Database model

Table: member_credentials

Columns:

- credential_id
- member_id
- credential_commitment
- commitment_version
- credential_version
- status
- created_at
- expires_at
- revoked_at

member_id references the canonical circle_members.member_id.

Each member can have multiple historical credentials but only
one record with ACTIVE lifecycle status.

Original credential identity, commitment, version and issuance
fields are immutable.

Revoked records cannot be modified or deleted through ordinary
database operations.

## 3. Authoritative retrieval interfaces

Import from app.credential_registry.

    get_member_credential(member_id, connection=None)

Returns the latest issued credential, including expired or
revoked credentials, or None when no record exists.

    get_credential_by_id(credential_id, connection=None)

Returns the exact credential record or None.

    get_member_credential_history(member_id, connection=None)

Returns all credential records in issuance order.

Detects incomplete or inconsistent version history.

    get_member_credential_at(
        member_id,
        checked_at,
        connection=None
    )

Returns the credential valid at the supplied timestamp,
or None when no credential was valid.

    is_credential_valid_at(
        credential_id,
        checked_at,
        connection=None
    )

Returns a boolean representing credential lifecycle validity.

An unknown credential returns False.

Technical database failures propagate rather than being
silently converted into missing records.

## 4. Returned credential model

Retrieval functions return dictionaries containing:

    credentialId: str
    memberId: str
    credentialCommitment: str
    commitmentVersion: int
    credentialVersion: int
    status: str
    createdAt: str
    expiresAt: str
    revokedAt: str | None

Credential IDs use cred_ followed by a UUID.

Status values are ACTIVE and REVOKED.

Credential versions increase independently for each member.

Commitment version identifies the commitment scheme and encoding,
not the credential issuance sequence.

The commitment is currently an opaque string. Final canonical
encoding and supported scheme validation are pending Person 5
coordination.

## 5. Internal lifecycle interfaces

    issue_credential(
        *,
        member_id,
        credential_commitment,
        commitment_version,
        expires_at,
        connection=None
    )

    replace_credential(
        *,
        member_id,
        expected_credential_id,
        credential_commitment,
        commitment_version,
        expires_at,
        connection=None
    )

    revoke_credential(
        *,
        credential_id,
        connection=None
    )

These functions return credential record dictionaries.

They are internal operations, not public provisioning endpoints.

Issuance and replacement require an active canonical member.

Replacement atomically revokes the previous record and creates
a new record with a new credential ID and issuance version.

The expected credential ID protects against stale replacement.

Previous commitment/version pairs cannot be reused for the
same member.

Repeated revocation returns the original revoked record.

Expired ACTIVE records can be replaced.

## 6. Historical validity

A credential is valid when:

    createdAt <= checked_at < expiresAt

If revoked, checked_at must also be strictly before revokedAt.

A later revocation does not invalidate an earlier valid use.

Timestamp inputs must be timezone-aware datetime objects.

Persisted timestamps use canonical UTC second precision.

Same-second replacement and revocation are currently rejected
to avoid ambiguous historical ordering.

Future timestamp validity calculations are currently permitted.

Policy acceptance must use authoritative server timestamps,
not arbitrary client-provided timestamps.

Credential validity alone does not establish active membership,
role eligibility, device trust or proof validity.

## 7. Transaction ownership

All lifecycle and retrieval functions accept an optional
caller-owned SQLite connection.

Without a supplied connection, the registry manages its own
connection and applicable transaction.

A supplied connection must have an active transaction for
credential mutations.

Mutations use a local savepoint to prevent partial lifecycle
changes if an operation fails.

The registry does not commit, roll back or close the caller's
outer transaction.

Policy and workflow services should use the same authoritative
connection when performing transactional revalidation.

## 8. Exceptions

CredentialRegistryError:
    Base registry exception.

CredentialConflictError:
    Conflicting lifecycle operation or membership state.

CredentialHistoryUnavailable:
    Invalid or inconsistent persisted credential history.

UnknownCredentialError:
    Requested credential does not exist for a mutation.

ValueError:
    Invalid input or timestamp.

SQLite and other technical dependency failures propagate.

Exact-ID and latest-record retrieval validate the member's
persisted issuance history before returning credential records.

Credential lifecycle validity checks also use this validated
history through exact-ID retrieval.

Incomplete or inconsistent issuance history raises
CredentialHistoryUnavailable.

## 9. Person 5 integration requirements

Stage 1 and Stage 2 policy checks should bind and revalidate
the applicable authoritative credential identity, member,
commitment and versions.

The exact final proof-context binding remains subject to the
agreed Compact circuit contract.

The registry does not replace membership, device trust,
request context or policy eligibility checks.

Pending joint decisions:

- Commitment algorithm and domain separation.
- Canonical commitment encoding and byte length.
- Supported commitment scheme versions.
- Secure credential provisioning and recovery.
- Python and Compact compatibility vectors.
- Same-second lifecycle transition semantics.
- Future timestamp lookup restrictions.
- Durable proof provenance and historical recovery.

## 10. Testing

Credential-specific regression:

    python -m pytest tests/test_credential_registry.py -q

Observed result:

    63 passed in 3.76s

Full regression on the credential development branch:

    python -m pytest -q --tb=short

Observed result:

    1257 passed, 1 warning in 37.73s

Both commands returned exit code 0.

The warning is the existing Starlette/HTTPX deprecation warning.

Tests use isolated databases and simulated public commitments.

Coverage includes lifecycle operations, historical validity,
concurrency, membership eligibility, dependency failures,
rollback, immutable history and database integrity.

## 11. Outstanding consolidated integration

- Genuine Midnight commitment compatibility.
- Authorized credential provisioning.
- Cross-component policy acceptance testing.
- Populated credential reset and backup tests.
- Existing database migration compatibility.
- Complete historical proof and receipt verification.

The current registry is an independently tested foundation
component, not a complete production credential service.

No changes were intentionally introduced to existing signing,
authentication, device trust or shared clock interfaces.
