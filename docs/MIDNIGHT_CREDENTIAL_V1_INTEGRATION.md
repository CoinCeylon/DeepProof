> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../README.md#testing-and-validation) and [current limitations](../README.md#security-audit-and-limitations).

# DeepProof - Midnight Credential V1 Integration

Owner: Person 1
Date: 2026-12-03

## 1. Purpose

The credential registry supports Midnight-compatible
credential commitments, issuance and atomic replacement.

Existing credential registry interfaces remain available
for backward compatibility.

## 2. Commitment specification

Commitment version: 1

Hash algorithm: SHA-256

Domain separator: DeepProof:credential:v1

The domain separator is encoded as UTF-8 and right-padded
with zero bytes to exactly 32 bytes.

Commitment input:

    domain32 || memberDigest32 || credentialDigest32 || secret32

Where:

- domain32: 32-byte padded domain separator.
- memberDigest32: SHA256(UTF8(canonical memberId)).
- credentialDigest32: SHA256(UTF8(canonical credentialId)).
- secret32: private 32-byte credential witness.

Total input length: 128 bytes.

Output: 64 lowercase hexadecimal characters without a 0x prefix.

Identifiers must match the authoritative registry values.
Identifier prefixes must not be removed or changed.

## 3. Commitment utilities

Module: app.credential_commitment

Available functions:

    generate_credential_secret() -> bytes

    calculate_credential_commitment(
        *,
        member_id,
        credential_id,
        secret,
    ) -> str

The secret generator uses cryptographically secure randomness.

Private witness material must not be logged or returned through
public API responses.

## 4. Credential issuance

Module: app.credential_registry

    issue_credential_v1(
        *,
        member_id,
        secret,
        expires_at,
        connection=None,
    )

The registry allocates the credential identity before
calculating its commitment.

The resulting commitment is bound to the exact credential ID
persisted by the registry.

The private witness must be supplied by trusted internal
provisioning code.

Only public credential metadata is returned.

Existing issue_credential() remains available.

## 5. Credential replacement

    replace_credential_v1(
        *,
        member_id,
        expected_credential_id,
        secret,
        expires_at,
        connection=None,
    )

Replacement allocates a new credential ID and calculates a
new commitment.

Trusted provisioning must supply a fresh private witness.

The original credential is revoked and the replacement is
created within the existing atomic lifecycle transaction.

If replacement fails, the original credential must remain
unchanged.

Historical credential records are preserved.

The expected credential ID prevents stale replacement
operations.

Existing replace_credential() remains available.

## 6. Public credential record

Fields:

- credentialId
- memberId
- credentialCommitment
- commitmentVersion
- credentialVersion
- status
- createdAt
- expiresAt
- revokedAt

No private witness is included in the public credential record.

## 7. Credential retrieval and historical verification

Existing interfaces remain available:

- get_member_credential
- get_credential_by_id
- get_member_credential_history
- get_member_credential_at
- is_credential_valid_at
- revoke_credential

Historical receipt verification must use the applicable
credential record and authoritative historical timestamp.

Current credential status must not incorrectly replace
historical validity checks.

## 8. Transaction ownership

The v1 functions support the existing optional connection
parameter for caller-owned transactions.

Successful insertion does not imply that a caller-owned
outer transaction has been committed.

Provisioning must coordinate witness management with final
transaction success or failure.

## 9. Security boundaries

These functions are trusted internal backend interfaces.

They are not public credential issuance endpoints.

A valid credential commitment does not independently prove:

- Current family circle membership.
- Current role or permission eligibility.
- Device trust.
- Request authorisation.
- Real-world identity or family relationships.

These checks remain the responsibility of the authoritative
registry, policy service and verification workflow.

Legacy opaque commitments are preserved for compatibility.

They must not automatically be treated as valid Midnight
commitments merely because their commitment version is 1.

## 10. Verified local test results

Credential commitment tests: 34 passed.
New issuance tests: 17 passed.
New replacement tests: 17 passed.
Original credential registry tests: 69 passed.

Combined credential regression: 137 passed.

Covered behaviours include commitment compatibility,
credential identity binding, duplicate issuance prevention,
membership restrictions, expiry validation, historical
validity, stale replacement rejection, atomic rollback and
legacy interface compatibility.

Full official backend regression is recorded separately.

## 11. Outstanding integration requirements

The following are not claimed as completed by this module:

- Secure private witness storage and retrieval.
- Coordinated witness provisioning and credential lifecycle.
- Fresh witness enforcement by the provisioning layer.
- Final request-context binding.
- Genuine Midnight proof generation and verification.
- Consolidated end-to-end acceptance testing.

The final witness management contract must be agreed with
the Midnight integration owners before operational use.

No private witness should be stored in the credential
registry, public receipts, Cardano metadata or application logs.

## 12. Integration ownership

Person 1:
Authoritative credential registry, lifecycle operations,
commitment construction and historical credential retrieval.

Persons 3 and 5:
Coordinate the genuine Midnight proof and private witness
integration contract.

Persons 2 and 4:
Consume the appropriate authoritative credential information
for request and historical receipt verification.

Other component responsibilities remain unchanged.
