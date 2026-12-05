"""Versioned native Midnight proof verification."""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime

from policy.midnight.authoritative_context import build_context
from policy.midnight.context import (
    context_digest,
    decoded_proof_digest,
    public_inputs,
)
from policy.midnight.proof_engine import (
    ProofEngine,
    VERIFIER_KEY_SHA256,
)


@dataclass(frozen=True, slots=True)
class VerifiedProofMetadata:
    credential_id: str
    credential_commitment: str
    commitment_version: int
    credential_version: int
    context_version: int
    context_digest: str
    proof_digest: str
    proof_ref: str
    verifier_key_sha256: str


class NativeMidnightVerifier:
    def __init__(self, *, engine, credential_registry):
        self.engine = engine
        self.registry = credential_registry

    def load_credential(
        self, *, member_id, checked_at, connection
    ):
        if not isinstance(checked_at, datetime):
            raise ValueError("Invalid credential check time")

        if (
            checked_at.tzinfo is None
            or checked_at.utcoffset() is None
        ):
            raise ValueError("Timezone required")

        credential = self.registry.get_member_credential(
            member_id,
            connection=connection,
        )

        if credential is None:
            raise ValueError("No credential")

        if credential["memberId"] != member_id:
            raise ValueError("Credential owner mismatch")

        if credential["status"] != "ACTIVE":
            raise ValueError("Inactive credential")

        if credential["commitmentVersion"] != 1:
            raise ValueError("Unsupported commitment version")

        if not self.registry.is_credential_valid_at(
            credential["credentialId"],
            checked_at,
            connection=connection,
        ):
            raise ValueError("Credential not valid")

        return credential

    def verify(
        self, *, request, member, device_id,
        credential, response, proof
    ):
        context = build_context(
            request=request,
            member=member,
            device_id=device_id,
            credential=credential,
            response=response,
        )

        reference = self.engine.verify(
            context=context,
            commitment=credential["credentialCommitment"],
            proof=proof,
        )

        return VerifiedProofMetadata(
            credential_id=credential["credentialId"],
            credential_commitment=credential["credentialCommitment"],
            commitment_version=credential["commitmentVersion"],
            credential_version=credential["credentialVersion"],
            context_version=1,
            context_digest=context_digest(context),
            proof_digest=decoded_proof_digest(proof),
            proof_ref=reference,
            verifier_key_sha256=VERIFIER_KEY_SHA256,
        )

    def revalidate(
        self, *, metadata, request, member,
        device_id, response, proof,
        checked_at, connection
    ):
        if connection is None or not connection.in_transaction:
            raise ValueError("Active acceptance transaction required")

        credential = self.load_credential(
            member_id=member["memberId"],
            checked_at=checked_at,
            connection=connection,
        )

        if (
            metadata.credential_id != credential["credentialId"]
            or metadata.credential_commitment
                != credential["credentialCommitment"]
            or metadata.commitment_version
                != credential["commitmentVersion"]
            or metadata.credential_version
                != credential["credentialVersion"]
        ):
            raise ValueError("Credential changed")

        context = build_context(
            request=request,
            member=member,
            device_id=device_id,
            credential=credential,
            response=response,
        )

        if (
            metadata.context_version != 1
            or metadata.context_digest != context_digest(context)
            or metadata.proof_digest != decoded_proof_digest(proof)
            or metadata.verifier_key_sha256 != VERIFIER_KEY_SHA256
        ):
            raise ValueError("Proof binding changed")

        expected_ref = hashlib.sha256(
            b"DeepProof:midnight-proof-ref:v1\x00"
            + bytes.fromhex(VERIFIER_KEY_SHA256)
            + b"".join(
                public_inputs(
                    context,
                    credential["credentialCommitment"],
                )
            )
            + bytes.fromhex(decoded_proof_digest(proof))
        ).hexdigest()

        if not hmac.compare_digest(
            metadata.proof_ref,
            expected_ref,
        ):
            raise ValueError("Proof reference changed")

        return credential
