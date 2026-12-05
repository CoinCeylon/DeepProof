# Runtime Distribution Status

## Repository contents

The consolidated DeepProof backend includes the policy
implementation, Midnight circuit source, proof-generation
worker, native verifier source and dependency lockfiles.

## Validated local runtime

A separate Linux runtime was constructed using the pinned
upstream ledger revision and locked Node.js dependencies.

The native verifier was rebuilt successfully.

The rebuilt runtime passed 104 genuine Midnight security
and integration tests. Following reviewed integrity-pin
updates, all six runtime integrity tests also passed.

The generated circuit artifacts were reused from the
previously validated local runtime.

## Distribution restrictions

Compiled circuit artifacts and native executables remain
excluded from Git publication pending redistribution review.

The repository source alone is not a ready-to-run Midnight
runtime distribution.

Independent circuit compilation, complete clean-machine
reproduction and redistribution approval remain outstanding.

An approved compatible runtime must be provisioned separately
before genuine Midnight deployment.

## Protected material

Never distribute private witnesses, witness encryption keys,
wallet credentials, access tokens or operational databases.

Do not bypass runtime integrity verification.

Production promotion is not authorized.
