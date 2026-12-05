
# DeepProof — Person 1 Foundation Signing Integration

Version: Step 98A
Last updated: 2026-11-26
Status: Implemented and locally regression-tested
Current regression baseline: 89 passing tests

## 1. Overview

This document describes the current authoritative device
signing contract provided by Person 1 for DeepProof.

The foundation includes:

- Shared SQLite database and transaction management.
- Seeded demonstration users and devices.
- Persistent simulated Ed25519 device keys.
- Device trust and compromise history.
- Authoritative circle membership services.
- Simulated backend authentication.
- Circle-specific device signing.
- Shared canonicalisation and signature verification.
- Integration adapters for acceptance services.

Step 98A introduces circle-specific membership validation
through the required circle_id argument.

The updated interface has been agreed by all five team
members.

The existing shared canonicalisation and signature
verification modules are retained. Only one authoritative
implementation of each shared module should be used
during consolidation.

## 2. Installation and Integration

### 2.1 Existing installations

For teammates using the previously shared consolidated
Person 1 Step 88 backend:

Update the following files:

- app/device_signing.py
- tests/test_device_signing.py
- SIGNING_INTEGRATION.md

Ensure the existing app/integration_adapters.py remains
available and exposes the updated signing function.

The next consolidated Person 1 backend package will
include integration_adapters.py alongside all other
required foundation dependencies.

Do not replace unrelated application files blindly.

Stop Uvicorn before replacing backend source files.

Back up existing source files and databases before
performing cross-component consolidation.

### 2.2 Required dependencies

The signing implementation requires:

- cryptography
- rfc8785==0.1.4

Install the canonicalisation dependency in the existing
activated Python virtual environment:

    python -m pip install rfc8785==0.1.4

The requirements-person1.txt file records the existing
Person 1 dependency baseline.

Retain a working environment where possible and
coordinate dependency changes during consolidation.

### 2.3 Shared modules

The following shared modules must remain available:

- shared/__init__.py
- shared/canonical.py
- shared/signatures.py

Do not introduce duplicate or incompatible canonicalisation
and signature verification implementations.

All components must preserve the agreed RFC 8785
canonicalisation and Ed25519 verification behaviour.

### 2.4 Fresh isolated demonstration database

For a fresh isolated demonstration database only:

    python -m app.device_registry
    python -m app.membership_service --admin alex --suspend yes

Existing seeded records and persistent device keys must
be preserved.

Do not regenerate existing device keys unnecessarily.

Never distribute populated databases, simulated private
keys, actual environment credentials or wallet secrets.

## 3. Authoritative Signing Contract

Import:

    from app.device_signing import sign_as_device

Current interface:

    sign_as_device(
        *,
        authenticated_user_id,
        device_id,
        circle_id,
        payload,
        connection=None
    ) -> str

### 3.1 Parameters

authenticated_user_id:
The authoritative authenticated user identifier obtained
from the backend authentication service.

device_id:
The authenticated signing device identifier.

circle_id:
The authoritative circle identifier associated with
the stored request.

This parameter is required.

The calling acceptance service must retrieve it from
the authoritative stored request context.

It must not be accepted independently from an
untrusted frontend value.

payload:
The agreed signed evidence payload constructed and
validated by the calling backend service.

connection:
An optional caller-owned SQLite connection.

When supplied during an acceptance workflow, this
connection must already be part of the active
BEGIN IMMEDIATE transaction.

### 3.2 Return value

The function returns a standard Base64-encoded
Ed25519 signature.

Private key material is never returned.

## 4. Signing Validation

The signing service performs the following checks:

1. Valid authenticated user identifier.
2. Valid circle identifier.
3. Payload device binding.
4. Authoritative device ownership.
5. Active membership in the supplied request circle.
6. Current device trust.
7. Availability of persistent simulated device keys.
8. Consistency between stored private and public keys.

If circleId is present in the payload, it must match
the supplied authoritative circle_id.

The existing agreed signed evidence schema does not
require the addition of a new circleId field.

Membership validation is performed against the
supplied authoritative request circle.

The signing service no longer uses the hardcoded
seeded circle identifier for membership validation.

The backend caller remains responsible for validating:

- Authenticated session identity and device.
- Request integrity and context consistency.
- Challenge binding and challenge state.
- Permitted action and policy eligibility.
- Applicable deadlines.
- signedAt and other evidence timestamps.

The signing service is backend-only.

It must not be exposed as a generic public signing
endpoint.

## 5. Cryptographic Behaviour

The following behaviour is preserved:

- RFC 8785 canonicalisation.
- Canonical UTF-8 payload representation.
- Ed25519 digital signing.
- Standard Base64 signature encoding.
- Persistent device keys.
- Existing signed evidence structures.
- Shared signature verification.

No change to the canonical request schema or signed
evidence schema is introduced by Step 98A.

## 6. Transaction Ownership

During sender decision or corroboration acceptance,
the caller must supply its active SQLite transaction
connection.

The signing service reuses that connection for device
ownership, membership, trust and key retrieval checks.

It does not independently:

- Commit the caller's transaction.
- Roll back the caller's transaction.
- Close the caller's connection.

When no connection is supplied, the signing service
uses its own database transaction context.

Integrated acceptance workflows must use the shared
caller-owned transaction.

External Midnight verification must remain outside
the SQLite write transaction.

Successful policy acceptance and accepted evidence
must be persisted atomically by the responsible
acceptance services.

Cardano registration must occur only after successful
finalisation and database commit.

## 7. Error Handling

PermissionError:

Indicates refused authenticated identity, device
ownership, active circle membership or device trust.

ValueError:

Indicates invalid identifiers, payload device binding,
conflicting payload circle information or an inactive
caller-supplied transaction.

SigningUnavailable:

Indicates unavailable or inconsistent simulated
device key material.

Database, applicable trust-history and canonicalisation
failures must not be silently suppressed.

Calling services must map failures to the agreed
application error contracts.

A failed signing operation must not be treated as
successful acceptance.

## 8. Integration Adapters

Import:

    from app.integration_adapters import (
        IdentityServiceAdapter,
        MembershipServiceAdapter
    )

IdentityServiceAdapter exposes the authoritative:

- get_device_public_key
- is_device_trusted_at
- is_device_trusted_now
- sign_as_device

MembershipServiceAdapter exposes:

- get_membership
- get_device

The signing adapter directly references the signing
service and therefore exposes the required circle_id
parameter introduced in Step 98A.

The adapter must be included in the next consolidated
Person 1 backend package.

Person 3 should pass the appropriate adapter instances
to its application service configuration.

The shared authentication integration should use:

    app.demo_auth.create_person3_authentication()

The same authentication instance must be used by
the relevant application services and demo session
router.

Do not create independent authentication instances
that maintain inconsistent session state.

The previously established demo authentication router
must be registered only once.

## 9. Team Integration Responsibilities

### Person 1 — Foundation

Responsible for:

- Authoritative signing implementation.
- Device ownership and trust services.
- Circle membership validation.
- Shared transaction compatibility.
- Signing regression tests.
- Foundation integration documentation.

Step 98A implementation and local regression testing
are completed.

### Person 2 — Request and Challenge

The existing authoritative request schema already
contains circleId.

The existing retrieval interface remains:

    get_request(request_id, connection=None)

No changes to the request or challenge schemas or
retrieval interfaces are required for Step 98A.

Person 2 has confirmed compatibility with the
updated signing service.

### Person 3 — Sender Decision and Finalisation

Retrieve circleId from the authoritative stored
request after validating request integrity and
context consistency.

Pass that value as circle_id to sign_as_device()
using the same active SQLite transaction.

Update the signing protocol, acceptance workflow
and affected regression tests.

The updated cross-component integration remains
subject to Person 3's regression testing.

### Person 4 — Corroboration and Receipts

Retrieve circleId from the authoritative request
context used for corroboration eligibility.

Pass that value as circle_id to sign_as_device()
using the same active SQLite transaction.

Update corroboration signing calls and affected
regression tests.

The updated cross-component integration remains
subject to Person 4's regression testing.

### Person 5 — Policy and Midnight

Use the same authoritative request circle context
when evaluating membership and policy eligibility.

Preserve authoritative policy decision persistence,
eligibility auditing and atomic acceptance
requirements agreed by the team.

Full policy integration remains subject to
cross-component testing.

## 10. Regression Testing

### Current verified local baseline

Step 98A — 2026-11-26:

89 backend regression tests passed in Person 1's
local development environment.

Six additional circle-specific signing tests were
introduced.

Additional coverage includes:

- Unknown circle rejection.
- Empty circle identifier rejection.
- Missing required circle argument rejection.
- Conflicting payload circle rejection.
- Existing circle without active membership rejection.
- Signing against another eligible circle and refusal
  when the corresponding membership becomes inactive.

### Historical milestones

These are historical results, not current release
acceptance requirements:

- Step 82: 54 passing local tests.
- Step 88: 70 passing local tests.
- Step 95: 83 passing local tests.
- Step 98A: 89 passing local tests.

An earlier reconstructed Step 88 candidate environment
reported a skipped signing module because rfc8785 was
unavailable in that environment.

That historical environment limitation is not the
current local regression baseline.

### Reproducing the current tests

From the backend directory in the activated
virtual environment:

    python -m pytest tests/test_device_signing.py -q

Run the complete regression suite:

    python -m pytest -q

Use isolated test databases rather than a populated
demonstration database.

The current Person 1 baseline is 89 passing tests.

Signing tests must not be skipped due to missing
canonicalisation dependencies.

Additional integrated components may increase the
total regression test count.

Local Person 1 regression success does not establish
that full cross-component integration is complete.

## 11. Phase 1 Security and Demonstration Limitations

The current implementation is intended for the
controlled Phase 1 demonstration.

- Demo authentication sessions are process-local.
- The demonstration clock is process-local.
- Use a single backend worker for the demonstration.
- Simulated identity selection must not be exposed
  as public production authentication.
- Simulated Ed25519 private keys are local backend
  database data.
- Simulated signing does not establish possession
  of a real physical device.
- Current device trust must not substitute for
  original historical acceptance validity.

The circle-specific signing service supports membership
validation against the supplied request circle.

Phase 1 authentication remains restricted to the
seeded demonstration context.

This update does not implement unrestricted multi-circle
authentication or the complete Phase 2 membership
administration lifecycle.

The automated Cardano wallet remains separate from
the Ed25519 device signing infrastructure.

No actual wallet credentials are included in the
Person 1 source package.

## 12. Migration Requirements

Step 98A requires:

- No database schema migration.
- No existing device key regeneration.
- No canonical request schema changes.
- No signed evidence schema changes.
- No frontend changes.

Existing signing consumers must supply the required
authoritative circle_id parameter.

## 13. Current Integration Status

| Component | Status |
|---|---|
| Team agreement on signing contract | Completed |
| Circle-specific signing implementation | Completed |
| Local regression testing | 89 passed |
| Person 2 compatibility review | Confirmed |
| Person 3 updated signing integration | Pending |
| Person 4 updated signing integration | Pending |
| Person 5 policy integration | Pending |
| Full cross-component integration | Pending |
| Next consolidated foundation package | Pending |

This document supersedes earlier Step 88 signing
contract descriptions.

The current authoritative signing interface is:

    sign_as_device(
        *,
        authenticated_user_id,
        device_id,
        circle_id,
        payload,
        connection=None
    ) -> str
