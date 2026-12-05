# Midnight proof types and the verifier interface.
#
# P25: callers never pass in a verification result they built themselves. They pass a
# MidnightProofSubmission, the service calls the verifier, and the verifier returns a
# ProofVerificationResult tied to the exact authoritative context (ProofContextBinding)
# and the exact proof (proof_digest).
#
# A ProofVerificationResult can only be made through issue_result(), which is meant for
# verifier implementations only. Python can't really stop misuse, so reviewing anything
# that imports issue_result is part of the control.
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, Protocol


VERIFIED = "VERIFIED"
REJECTED = "REJECTED"
UNAVAILABLE = "UNAVAILABLE"


def _is_sha256_hex(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


_ISSUER = object()


def proof_digest(proof: str) -> str:
    # SHA-256 of the submitted proof string, encoded as UTF-8.
    #
    # Keep the proof string exactly as it was received. Don't parse, normalise, reformat or
    # re-serialise it before hashing.
    #
    # The verifier and the policy service both use this same function, so they get the same
    # digest for the same submitted proof.
    if not isinstance(proof, str) or not proof.strip():
        raise ValueError("proof must be a non-empty string")

    return hashlib.sha256(proof.encode("utf-8")).hexdigest()


def bound_proof_digest(proof: str, binding) -> str:
    """Select the digest format from the authoritative binding."""
    if binding.context_version == 1:
        from ..midnight.context import decoded_proof_digest

        return decoded_proof_digest(proof)

    if binding.context_version == 0:
        return proof_digest(proof)

    raise ValueError("Unsupported proof context version")


@dataclass(frozen=True)
class MidnightProofSubmission:
    proof: str
    circle_id: str
    action: str
    request_id: str
    request_hash: str
    challenge_id: str
    challenge_commitment: str
    policy_version: int
    response: str

    def __post_init__(self) -> None:
        # The proof is opaque, so don't parse it, normalise it or limit its encoding here.
        # Body size limits belong in the API layer.
        if not isinstance(self.proof, str) or not self.proof.strip():
            raise ValueError("proof must be a non-empty string")

        for name in (
            "circle_id",
            "action",
            "request_id",
            "request_hash",
            "challenge_id",
            "challenge_commitment",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")

        if self.action != "CORROBORATE":
            raise ValueError(
                "Midnight proofs are only supported for CORROBORATE"
            )

        allowed_responses = {
            "SUPPORTS_REQUEST",
            "RAISES_CONCERN",
        }

        if (
            not isinstance(self.response, str)
            or self.response not in allowed_responses
        ):
            raise ValueError(
                f"Unsupported corroboration response: {self.response!r}"
            )

        if not _is_sha256_hex(self.request_hash):
            raise ValueError(
                "request_hash must be a 64-character lowercase SHA-256 hex digest"
            )

        if not _is_sha256_hex(self.challenge_commitment):
            raise ValueError(
                "challenge_commitment must be a 64-character lowercase SHA-256 hex digest"
            )

        if type(self.policy_version) is not int or self.policy_version <= 0:
            raise ValueError("policy_version must be a positive integer")


@dataclass(frozen=True)
class ProofContextBinding:
    # Built by the eligibility service from authoritative records, never by the caller.
    #
    # It describes the full context we expect for a proof submission, including the exact
    # corroboration response.
    #
    # The real Midnight verifier has to check every field that is actually encoded or
    # cryptographically bound in the circuit proof against the matching expected value here.
    #
    # Fields that aren't encoded in the Midnight circuit are still covered by the policy
    # service's own off-chain checks. Don't treat them as cryptographically verified just
    # because they show up in this object.
    circle_id: str
    action: str
    request_id: str
    request_hash: str
    member_id: str
    device_id: str
    challenge_id: str
    challenge_commitment: str
    policy_version: int
    response: str

    # Versioned authoritative context. Legacy test bindings
    # retain version zero until native verification is wired.
    context_version: int = 0
    requester_id: Optional[str] = None
    expected_sender_id: Optional[str] = None
    expires_at: Optional[str] = None
    credential_id: Optional[str] = None
    credential_commitment: Optional[str] = None
    commitment_version: Optional[int] = None
    credential_version: Optional[int] = None

    def __post_init__(self) -> None:
        if type(self.context_version) is not int:
            raise ValueError("Invalid context version")

        fields = (
            self.requester_id,
            self.expected_sender_id,
            self.expires_at,
            self.credential_id,
            self.credential_commitment,
            self.commitment_version,
            self.credential_version,
        )

        if self.context_version == 0:
            if any(value is not None for value in fields):
                raise ValueError("Unexpected legacy context fields")
        elif self.context_version == 1:
            from ..midnight.context import canonical_context

            canonical_context(self.as_context())

            if not _is_sha256_hex(self.credential_commitment):
                raise ValueError("Invalid credential commitment")
        else:
            raise ValueError("Unsupported context version")

        for name in (
            "circle_id",
            "action",
            "request_id",
            "request_hash",
            "member_id",
            "device_id",
            "challenge_id",
            "challenge_commitment",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")

        if not _is_sha256_hex(self.request_hash):
            raise ValueError(
                "request_hash must be a 64-character lowercase SHA-256 hex digest"
            )
        if not _is_sha256_hex(self.challenge_commitment):
            raise ValueError(
                "challenge_commitment must be a 64-character lowercase SHA-256 hex digest"
            )

        allowed_actions = {"CORROBORATE"}
        if self.action not in allowed_actions:
            raise ValueError(f"Unsupported proof action: {self.action}")

        allowed_responses = {
            "SUPPORTS_REQUEST",
            "RAISES_CONCERN",
        }

        if (
            not isinstance(self.response, str)
            or self.response not in allowed_responses
        ):
            raise ValueError(
                f"Unsupported corroboration response: {self.response!r}"
            )

        if type(self.policy_version) is not int or self.policy_version <= 0:
            raise ValueError("policy_version must be a positive integer")



    def as_context(self) -> dict:
        if self.context_version != 1:
            raise ValueError("Versioned proof context required")

        return {
            "circleId": self.circle_id,
            "requestId": self.request_id,
            "requestHash": self.request_hash,
            "requesterId": self.requester_id,
            "expectedSenderId": self.expected_sender_id,
            "corroboratorId": self.member_id,
            "deviceId": self.device_id,
            "action": self.action,
            "decision": "CORROBORATED",
            "response": self.response,
            "challengeId": self.challenge_id,
            "challengeCommitment": self.challenge_commitment,
            "policyVersion": self.policy_version,
            "expiresAt": self.expires_at,
            "credentialId": self.credential_id,
            "commitmentVersion": self.commitment_version,
            "credentialVersion": self.credential_version,
        }


def _validate_submission_binding(
    submission: MidnightProofSubmission,
    binding: ProofContextBinding,
) -> None:
    # Every context field in the submission has to match the authoritative context.
    if not isinstance(submission, MidnightProofSubmission):
        raise TypeError("submission must be a MidnightProofSubmission")

    if not isinstance(binding, ProofContextBinding):
        raise TypeError("binding must be a ProofContextBinding")

    submitted_context = {
        "circle_id": submission.circle_id,
        "action": submission.action,
        "request_id": submission.request_id,
        "request_hash": submission.request_hash,
        "challenge_id": submission.challenge_id,
        "challenge_commitment": submission.challenge_commitment,
        "policy_version": submission.policy_version,
        "response": submission.response,
    }

    for name, value in submitted_context.items():
        if value != getattr(binding, name):
            raise ValueError(
                f"proof submission does not match binding: {name}"
            )


@dataclass(frozen=True)
class ProofVerificationResult:
    status: str
    reason_code: Optional[str]
    proof_ref: Optional[str]
    verification_mode: str
    context_binding: ProofContextBinding
    proof_digest: str
    verified_at: datetime
    _token: object = None

    def __post_init__(self) -> None:
        if self._token is not _ISSUER:
            raise TypeError("ProofVerificationResult can only be created by a verifier")

        if not isinstance(self.status, str) or self.status not in (VERIFIED, REJECTED, UNAVAILABLE):
            raise ValueError(f"invalid verification status: {self.status!r}")

        # Rules per status:
        #   VERIFIED:    proof_ref required, reason_code must be None
        #   REJECTED:    reason_code required
        #   UNAVAILABLE: reason_code required
        if self.status == VERIFIED:
            if not isinstance(self.proof_ref, str) or not self.proof_ref.strip():
                raise ValueError("VERIFIED results require a non-empty proof_ref")
            if self.reason_code is not None:
                raise ValueError("VERIFIED results must not contain a reason_code")
        elif self.status in (REJECTED, UNAVAILABLE):
            if not isinstance(self.reason_code, str) or not self.reason_code.strip():
                raise ValueError(f"{self.status} results require a reason_code")

        if not isinstance(self.verification_mode, str) or not self.verification_mode.strip():
            raise ValueError("verification_mode must be a non-empty string")

        if not isinstance(self.context_binding, ProofContextBinding):
            raise TypeError("context_binding must be a ProofContextBinding")

        if (
            not isinstance(self.proof_digest, str)
            or len(self.proof_digest) != 64
            or any(char not in "0123456789abcdef" for char in self.proof_digest)
        ):
            raise ValueError("proof_digest must be a lowercase SHA-256 hex digest")

        if not isinstance(self.verified_at, datetime):
            raise TypeError("verified_at must be a datetime")

        if self.verified_at.tzinfo is None or self.verified_at.utcoffset() is None:
            raise ValueError("verified_at must be timezone-aware")

        offset = self.verified_at.utcoffset()

        if offset is None or offset != timedelta(0):
            raise ValueError("verified_at must be in UTC")

        if self.verified_at.microsecond != 0:
            raise ValueError("verified_at must have second precision")

        if self.reason_code is not None and (
            not isinstance(self.reason_code, str) or not self.reason_code.strip()
        ):
            raise ValueError("reason_code must be a non-empty string or None")

        if self.proof_ref is not None and (
            not isinstance(self.proof_ref, str) or not self.proof_ref.strip()
        ):
            raise ValueError("proof_ref must be a non-empty string or None")

    @property
    def policy_version(self) -> int:
        return self.context_binding.policy_version

def issue_result(
    status: str,
    reason_code: Optional[str],
    submission: MidnightProofSubmission,
    binding: ProofContextBinding,
    verification_mode: str,
    verified_at: datetime,
    proof_ref: Optional[str] = None,
) -> ProofVerificationResult:
    # Builds a verification result, for use by a configured verifier implementation.
    #
    # Call it only once the verifier has finished its own attempt. Never issue VERIFIED just
    # because the submission metadata matches the expected context. VERIFIED needs a
    # successful cryptographic check of the proof, plus every circuit-encoded context field
    # checked against the binding that was passed in.
    #
    # - REJECTED: the proof was checked and found invalid or wrongly bound.
    # - UNAVAILABLE: the attempt couldn't be completed (a technical failure).
    #
    # This only creates the result object. It does no Midnight verification itself.
    _validate_submission_binding(submission, binding)

    return ProofVerificationResult(
        status=status,
        reason_code=reason_code,
        proof_ref=proof_ref,
        verification_mode=verification_mode,
        context_binding=binding,
        proof_digest=bound_proof_digest(submission.proof, binding),
        verified_at=verified_at,
        _token=_ISSUER,
    )


def validate_verification_result(
    result: ProofVerificationResult,
    submission: MidnightProofSubmission,
    binding: ProofContextBinding,
) -> None:
    # Check that the verifier's result belongs to the exact submitted proof and the
    # authoritative context. This only checks the result is consistent. It does not verify
    # anything cryptographically.
    if not isinstance(result, ProofVerificationResult):
        raise TypeError("Verifier returned an invalid result type")

    _validate_submission_binding(submission, binding)

    if result.context_binding != binding:
        raise ValueError(
            "Verifier result has an unexpected context binding"
        )

    if result.proof_digest != bound_proof_digest(submission.proof, binding):
        raise ValueError(
            "Verifier result is bound to a different proof"
        )

    if result.policy_version != binding.policy_version:
        raise ValueError(
            "Verifier result has an unexpected policy version"
        )


class ProofVerifier(Protocol):
    # Interface for independent Midnight proof verification.
    #
    # Implementations must:
    # - verify the proof with the real Midnight mechanism, on their own
    # - check the circuit-encoded context against the binding they were given
    # - return VERIFIED only after a successful cryptographic check
    # - return REJECTED if the proof fails verification or the context check
    # - return UNAVAILABLE for technical failures that block verification, with a stable
    #   reason_code (not an exception message)
    # - never count missing verification, timeouts or errors as success
    #
    # The caller also sets an outside timeout. A timeout is handled by the policy service,
    # not by what this method returns.

    def verify(
        self, submission: MidnightProofSubmission, binding: ProofContextBinding
    ) -> ProofVerificationResult: ...