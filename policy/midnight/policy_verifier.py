"""Native Midnight verifier implementing the policy verifier interface."""

from datetime import timezone

from policy.models.proof import (
    VERIFIED,
    REJECTED,
    UNAVAILABLE,
    issue_result,
    bound_proof_digest,
    _validate_submission_binding,
)

from policy.midnight.proof_engine import ProofEngineError


class NativePolicyVerifier:
    context_version = 1

    def __init__(self, *, engine, now, credential_registry=None):
        self.engine = engine
        self.now = now
        self.credential_registry = credential_registry

    def bind_credential(self, *, binding, checked_at, connection):
        from dataclasses import replace
        from policy.midnight.native_verifier import NativeMidnightVerifier

        if self.credential_registry is None:
            raise ValueError("Credential registry unavailable")

        if connection is None or not connection.in_transaction:
            raise ValueError("Active transaction required")

        adapter = NativeMidnightVerifier(
            engine=self.engine,
            credential_registry=self.credential_registry,
        )

        credential = adapter.load_credential(
            member_id=binding.member_id,
            checked_at=checked_at,
            connection=connection,
        )

        return replace(
            binding,
            credential_id=credential["credentialId"],
            credential_commitment=credential["credentialCommitment"],
            commitment_version=credential["commitmentVersion"],
            credential_version=credential["credentialVersion"],
        )

    def verify(self, submission, binding):
        if binding.context_version != 1:
            raise ValueError(
                "Native verification requires context version one"
            )

        _validate_submission_binding(submission, binding)

        # Reject malformed or noncanonical proof encodings.
        bound_proof_digest(submission.proof, binding)

        status = UNAVAILABLE
        reason = "VERIFIER_UNAVAILABLE"
        reference = None

        try:
            reference = self.engine.verify(
                context=binding.as_context(),
                commitment=binding.credential_commitment,
                proof=submission.proof,
            )

            status = VERIFIED
            reason = None

        except ProofEngineError as exc:
            if str(exc) == "Proof rejected":
                status = REJECTED
                reason = "PROOF_INVALID"

        verified_at = self.now()

        if (
            verified_at.tzinfo is None
            or verified_at.utcoffset() is None
        ):
            raise ValueError("Authoritative clock must be timezone-aware")

        return issue_result(
            status=status,
            reason_code=reason,
            submission=submission,
            binding=binding,
            verification_mode="REAL_MIDNIGHT",
            verified_at=verified_at.astimezone(
                timezone.utc
            ).replace(microsecond=0),
            proof_ref=reference,
        )
