> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../README.md#testing-and-validation) and [current limitations](../README.md#security-audit-and-limitations).

# DeepProof Person 5 Backend Integration

## Runtime initialization

Import:

    from policy.services.midnight_runtime import (
        initialize_midnight_runtime,
    )

Required keyword arguments:

- worker_path
- verifier_path
- witness_key_path
- memberships
- devices
- requests
- request_contexts
- finalisations
- now
- get_connection
- transaction

The runtime returns:

- provisioning
- credential_status
- proof_generation

Use the shared application database and clock.

The request_contexts adapter must provide the authoritative
get_request_context(request_id, connection=None) interface.

## Person 1 integration

Credential provisioning must be an internal operation.

    runtime.provisioning.provision(
        connection=connection,
        member_id=member_id,
        expires_at=expires_at,
    )

Credential replacement:

    runtime.provisioning.replace(
        connection=connection,
        member_id=member_id,
        expected_credential_id=credential_id,
        expires_at=expires_at,
    )

Both operations require an active caller-owned transaction.

Membership IDs and user IDs must remain distinct.

Credential provisioning failure must not be interpreted
as failure of direct sender authorization.

Final onboarding hooks and circle-specific device trust
must be jointly integrated with Person 1.

## Person 2 application mounting

    from policy.api.midnight_router import (
        create_midnight_router,
    )

    from policy.api.body_limit import (
        MidnightBodyLimitMiddleware,
    )

    app.add_middleware(
        MidnightBodyLimitMiddleware,
        max_bytes=4096,
    )

    app.include_router(
        create_midnight_router(
            runtime=runtime,
            authenticate=authentication.authenticate,
            memberships=memberships,
            devices=devices,
            get_connection=get_connection,
            now=now,
        )
    )

Use the same authentication service as the shared backend.
Do not instantiate a separate authentication system.

The middleware limits the proof generation request body.
The corroboration submission endpoint requires its own
appropriate proof-aware request size limit.

## Proposed frontend API contract

GET /api/midnight/credentials/{circle_id}/status

Requires an authenticated session.

Response fields:

- memberId
- status
- ready
- credentialId
- credentialVersion
- commitmentVersion
- expiresAt

Implemented status values:

- NOT_PROVISIONED
- INELIGIBLE
- READY
- EXPIRED
- REVOKED
- FAILED

PROVISIONING is not currently a persisted backend status.

POST /api/midnight/requests/{request_id}/proof

Request body:

    {"response": "SUPPORTS_REQUEST"}

Alternative response:

    {"response": "RAISES_CONCERN"}

Response fields:

- proof
- circle_id
- action
- request_id
- request_hash
- challenge_id
- challenge_commitment
- policy_version
- response

The proof is canonical Base64.

The frontend must not alter the returned proof or its context.

Generation alone does not accept corroboration, record a
policy decision, finalize a request or register a receipt.

The generated submission must be forwarded through the
authoritative corroboration acceptance workflow.

Endpoint naming and submission mapping require team approval.

## Person 3 and Person 4 integration

Stage 1 independently verifies the submitted proof against
the authoritative request, member, device and credential.

Persist the verified proof before Stage 2 acceptance.

Stage 2 must run inside the caller-owned acceptance transaction.

Recheck current policy eligibility, credential validity,
request lifecycle, duplicate acceptance and proof binding.

Persist the policy decision and accepted evidence atomically.

Historical proof records must remain immutable.

Stored proof records include versioned context binding,
credential identity and commitment, credential versions,
decoded proof digest, context digest and verifier-key identity.

A stored proof record is not a reusable live verification result.

After restart, reverify the stored proof outside the acceptance
write transaction before attempting a new acceptance.

Already accepted historical decisions must not be rewritten.

## Verification mode

REAL_MIDNIGHT is the genuine native verification mode.

Simulated verification is not an automatic fallback.

No frontend component should label a simulated proof as genuine.

## Runtime setup

See midnight/runtime/README.md and VERSIONS.txt.

See SECURITY_AND_LIMITATIONS.md before distribution.
