from datetime import datetime, timezone

import pytest

from policy.models.policy_models import Reason
from policy.models.proof import (
    REJECTED, UNAVAILABLE, VERIFIED, MidnightProofSubmission, ProofContextBinding,
)
from policy.services.verifier import (
    MidnightProofVerifier, SimulatedProofVerifier, UnconfiguredVerifier,
    context_digest,
)

HASH, COMMIT = "ab" * 32, "cd" * 32


def now():
    return datetime(2026, 11, 24, 12, 0, 0, 500000, tzinfo=timezone.utc)


def make(proof="p", response="SUPPORTS_REQUEST", member="m1", device="d1"):
    submission = MidnightProofSubmission(
        proof=proof,
        circle_id="c",
        action="CORROBORATE",
        request_id="r",
        request_hash=HASH,
        challenge_id="ch",
        challenge_commitment=COMMIT,
        policy_version=1,
        response=response,
    )

    binding = ProofContextBinding(
        member_id=member,
        device_id=device,
        circle_id="c",
        action="CORROBORATE",
        request_id="r",
        request_hash=HASH,
        challenge_id="ch",
        challenge_commitment=COMMIT,
        policy_version=1,
        response=response,
    )

    return submission, binding


class Client:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, []

    def check(self, *, proof, context_digest, credential_commitment):
        self.calls.append((proof, context_digest, credential_commitment))
        if self.error:
            raise self.error
        return self.reply(context_digest, credential_commitment) if callable(self.reply) else self.reply


def midnight(client, commitment="cc" * 32, lookup=None, mode="REAL_MIDNIGHT"):
    return MidnightProofVerifier(
        mode=mode, client=client, now=now,
        credential_lookup=lookup or (lambda member_id: commitment))


def confirmed(digest, commitment):
    return {"status": "CONFIRMED", "context_digest": digest,
            "credential_commitment": commitment, "tx_hash": "tx_123"}


# ---------- context digest ----------
def test_digest_ignores_member_and_device_but_not_response():
    _, a = make(member="m1", device="d1")
    _, b = make(member="m2", device="d2")
    sub, _ = make()
    assert context_digest(a) == context_digest(b) == context_digest(sub)
    _, c = make(response="RAISES_CONCERN")
    assert context_digest(a) != context_digest(c)


# ---------- simulated ----------
def test_simulated_verifier():
    v = SimulatedProofVerifier(now)
    sub, b = make()
    good, _ = make(proof=f"SIMULATED:{context_digest(b)}")
    r = v.verify(good, b)
    assert r.status == VERIFIED and r.verification_mode == "SIMULATED"
    assert r.proof_ref is not None
    assert r.proof_ref.startswith("sim_")
    assert r.verified_at is not None
    assert r.verified_at.microsecond == 0

    wrong, _ = make(proof="SIMULATED:deadbeef")
    r = v.verify(wrong, b)
    assert r.status == REJECTED and r.reason_code == Reason.PROOF_WRONG_CONTEXT
    r = v.verify(sub, b)
    assert r.reason_code == Reason.PROOF_INVALID


def test_unconfigured_verifier_always_fails_closed():
    sub, b = make(proof=f"SIMULATED:{context_digest(make()[1])}")
    r = UnconfiguredVerifier("REAL_MIDNIGHT", now).verify(sub, b)
    assert r.status == UNAVAILABLE and r.verification_mode == "REAL_MIDNIGHT"
    assert r.reason_code == "MIDNIGHT_NOT_CONFIGURED"


# ---------- Midnight ----------
def test_only_midnight_modes_are_accepted():
    with pytest.raises(ValueError):
        MidnightProofVerifier(mode="SIMULATED", client=Client(),
                              credential_lookup=lambda m: "x", now=now)


def test_confirmed_proof_is_verified_with_tx_as_reference():
    sub, b = make()
    client = Client(confirmed)
    r = midnight(client).verify(sub, b)
    assert r.status == VERIFIED and r.proof_ref == "tx_123"
    assert r.verification_mode == "REAL_MIDNIGHT"
    assert client.calls[0][1] == context_digest(b)
    assert client.calls[0][2] == "cc" * 32  # the registry's commitment


def test_lookup_uses_the_authoritative_member_id():
    seen = []
    sub, b = make(member="member_9")
    midnight(Client(confirmed), lookup=lambda m: seen.append(m) or "cc" * 32).verify(sub, b)
    assert seen == ["member_9"]


@pytest.mark.parametrize("make_verifier,status,reason", [
    (lambda: midnight(Client(confirmed), lookup=lambda m: None), REJECTED, "NO_ACTIVE_CREDENTIAL"),
    (lambda: midnight(Client(confirmed), lookup=lambda m: 1 / 0), UNAVAILABLE, "CREDENTIAL_LOOKUP_FAILED"),
    (lambda: midnight(Client(error=RuntimeError("down"))), UNAVAILABLE, "MIDNIGHT_UNREACHABLE"),
    (lambda: midnight(Client("not a mapping")), UNAVAILABLE, "MIDNIGHT_BAD_REPLY"),
    (lambda: midnight(Client({"status": "PENDING"})), UNAVAILABLE, "MIDNIGHT_PENDING"),
    (lambda: midnight(Client(lambda d, c: {**confirmed(d, c), "context_digest": "0" * 64})), REJECTED, Reason.PROOF_WRONG_CONTEXT),
    (lambda: midnight(Client(lambda d, c: {**confirmed(d, c), "credential_commitment": "ee" * 32})), REJECTED, Reason.PROOF_WRONG_CONTEXT),
    (lambda: midnight(Client(lambda d, c: {**confirmed(d, c), "status": "FAILED"})), REJECTED, Reason.PROOF_INVALID),
    (lambda: midnight(Client(lambda d, c: {**confirmed(d, c), "tx_hash": ""})), REJECTED, Reason.PROOF_INVALID),
])
def test_midnight_outcomes(make_verifier, status, reason):
    sub, b = make()
    r = make_verifier().verify(sub, b)
    assert r.status == status and r.reason_code == reason