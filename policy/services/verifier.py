# app/services/verifier.py
import hashlib
import json
import logging
from collections.abc import Mapping
from datetime import timezone

from ..models.policy_models import Reason
from ..models.proof import REJECTED, UNAVAILABLE, VERIFIED, issue_result

logger = logging.getLogger(__name__)


def context_digest(ctx) -> str:
    version = getattr(ctx, "context_version", 0)

    if version == 1:
        from ..midnight.context import context_digest as canonical_digest

        return canonical_digest(ctx.as_context())

    if type(version) is not int or version != 0:
        raise ValueError("Unsupported context version")

    # One SHA-256 over the agreed submission context. Works on a submission or a binding.
    # member_id and device_id are not included: the member is bound through the credential
    # commitment, and the device is checked off-chain.
    payload = json.dumps(
        [
            "deepproof/corroborate/v1",
            ctx.circle_id, ctx.action, ctx.request_id, ctx.request_hash,
            ctx.challenge_id, ctx.challenge_commitment,
            ctx.policy_version, ctx.response,
        ],
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class _Base:
    MODE = ""

    def __init__(self, now):
        self._now = now  # pass the same clock as PolicyDependencies.now

    def _result(self, status, submission, binding, reason=None, ref=None):
        at = self._now().astimezone(timezone.utc).replace(microsecond=0)
        return issue_result(status, reason, submission, binding, self.MODE, at, ref)


class SimulatedProofVerifier(_Base):
    MODE = "SIMULATED"

    def verify(self, submission, binding):
        digest = context_digest(binding)
        if submission.proof == f"SIMULATED:{digest}":
            ref = "sim_" + hashlib.sha256(submission.proof.encode()).hexdigest()[:32]
            return self._result(VERIFIED, submission, binding, ref=ref)
        if submission.proof.startswith("SIMULATED:"):
            return self._result(REJECTED, submission, binding, Reason.PROOF_WRONG_CONTEXT)
        return self._result(REJECTED, submission, binding, Reason.PROOF_INVALID)


class UnconfiguredVerifier(_Base):
    # Always fails closed. Used when real Midnight is selected but not connected yet.
    def __init__(self, mode, now):
        super().__init__(now)
        self.MODE = mode

    def verify(self, submission, binding):
        return self._result(UNAVAILABLE, submission, binding, "MIDNIGHT_NOT_CONFIGURED")


class MidnightProofVerifier(_Base):
    def __init__(self, *, mode, client, credential_lookup, now):
        if mode not in ("REAL_MIDNIGHT", "LOCAL_MIDNIGHT_PROTOTYPE"):
            raise ValueError("mode must be REAL_MIDNIGHT or LOCAL_MIDNIGHT_PROTOTYPE")
        super().__init__(now)
        self.MODE = mode
        self._client = client                      # talks to the Node service
        self._credential_lookup = credential_lookup  # member_id -> commitment hex or None

    def verify(self, submission, binding):
        digest = context_digest(binding)
        try:
            # Runs in a worker thread: the lookup must open its own DB connection.
            commitment = self._credential_lookup(binding.member_id)
        except Exception:
            logger.exception("Credential lookup failed")
            return self._result(UNAVAILABLE, submission, binding, "CREDENTIAL_LOOKUP_FAILED")
        if commitment is None:
            return self._result(REJECTED, submission, binding, "NO_ACTIVE_CREDENTIAL")

        try:
            reply = self._client.check(
                proof=submission.proof,
                context_digest=digest,
                credential_commitment=commitment,
            )
        except Exception:
            logger.exception("Midnight check failed")
            return self._result(UNAVAILABLE, submission, binding, "MIDNIGHT_UNREACHABLE")

        if not isinstance(reply, Mapping):
            return self._result(UNAVAILABLE, submission, binding, "MIDNIGHT_BAD_REPLY")
        status = reply.get("status")
        if status == "PENDING":
            return self._result(UNAVAILABLE, submission, binding, "MIDNIGHT_PENDING")
        if (
            reply.get("context_digest") != digest
            or reply.get("credential_commitment") != commitment
        ):
            return self._result(REJECTED, submission, binding, Reason.PROOF_WRONG_CONTEXT)
        tx = reply.get("tx_hash")
        if status == "CONFIRMED" and isinstance(tx, str) and tx.strip():
            return self._result(VERIFIED, submission, binding, ref=tx)
        return self._result(REJECTED, submission, binding, Reason.PROOF_INVALID)