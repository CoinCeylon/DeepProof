import base64
from dataclasses import replace
from datetime import timedelta

import pytest

from app import database, credential_registry, clock

from policy.midnight.policy_verifier import NativePolicyVerifier
from policy.midnight.context import context_digest
from policy.midnight.proof_engine import VERIFIER_KEY_SHA256
from policy.services import eligibility_service as el
from policy.repositories import policy_repository as repo

from .fakes import CIRCLE, T0, mid
from .test_genuine_witness_proof import environment
from .test_proof_persistance import (
    SUB,
    _stage1,
    _stage2,
    _save,
    _count,
    require_received_at,
)


class RegistryBridge:
    """Test-only bridge to the separate foundation database."""

    def get_member_credential(self, member_id, connection=None):
        return credential_registry.get_member_credential(member_id)

    def is_credential_valid_at(
        self, credential_id, checked_at, connection=None
    ):
        return credential_registry.is_credential_valid_at(
            credential_id, checked_at
        )


@pytest.fixture
def aligned_clock(monkeypatch):
    from app import seed

    fixed_time = T0 + timedelta(minutes=5)

    def fixed_now():
        return fixed_time

    monkeypatch.setattr(clock, "_demo_offset_seconds", 0)
    monkeypatch.setattr(clock, "real_now", fixed_now)
    monkeypatch.setattr(clock, "now", fixed_now)
    monkeypatch.setattr(seed, "now", fixed_now)


@pytest.fixture
def genuine(env, aligned_clock, environment):
    store, credential, context, engine = environment

    env.clock.t = T0 + timedelta(minutes=6)

    adapter = NativePolicyVerifier(
        engine=engine,
        now=env.clock,
        credential_registry=RegistryBridge(),
    )

    env.deps.verifier = adapter
    env.deps.allowed_verification_modes = frozenset({
        "REAL_MIDNIGHT"
    })
    env.deps.verifier_timeout_seconds = 20.0

    el.configure(env.deps)

    return env, store, credential, engine


def generate_for_policy(genuine, monkeypatch):
    env, store, credential, engine = genuine

    captured = []

    def capture(submission, binding):
        captured.append(binding)
        raise RuntimeError("Test context capture")

    with monkeypatch.context() as patch:
        patch.setattr(env.deps.verifier, "verify", capture)

        candidate = replace(
            env.proof,
            proof=base64.b64encode(b"capture").decode("ascii"),
        )

        preliminary = _stage1(env, proof=candidate)

    assert len(captured) == 1, (
        f"Verifier not reached: {preliminary!r}"
    )

    binding = captured[0]

    assert binding.context_version == 1
    assert binding.member_id == credential["memberId"]

    with database.transaction() as conn:
        secret = store.load(conn, credential)

    generated = engine.generate(
        context=binding.as_context(),
        credential=credential,
        secret=secret,
    )

    env.proof = replace(
        env.proof,
        proof=generated["proof"],
    )

    return generated, binding


@pytest.fixture
def ready(genuine, monkeypatch):
    generated, binding = generate_for_policy(
        genuine, monkeypatch
    )

    return genuine[0], generated, binding


def accept(env, conn, stage2):
    assert stage2.eligible

    return el.record_accepted_policy_decision(
        connection=conn,
        result=stage2,
        received_at=require_received_at(stage2),
        accepted_at=env.clock(),
    )


def test_genuine_two_stage_acceptance(ready):
    env, generated, binding = ready

    stage1 = _stage1(env)

    assert stage1.eligible
    assert stage1.verification_mode == "REAL_MIDNIGHT"
    assert stage1.proof_ref == generated["proofRef"]
    assert stage1.proof_digest == generated["proofDigest"]

    stored = _save(env, stage1)

    assert stored.context_binding == binding
    assert stored.context_digest == context_digest(
        binding.as_context()
    )
    assert stored.verifier_key_sha256 == VERIFIER_KEY_SHA256

    assert _count(env, "policy_decisions") == 0

    with env.transaction() as conn:
        stage2 = _stage2(env, conn, stage1)
        decision = accept(env, conn, stage2)

    assert decision.proof_ref == stored.proof_ref
    assert decision.proof_digest == stored.proof_digest

    assert repo.get_proof_by_submission_id(SUB) == stored

    assert (
        repo.get_accepted_policy_decision_by_submission_id(SUB)
        == decision
    )

    assert _count(env, "stored_proofs") == 1
    assert _count(env, "policy_decisions") == 1


def test_genuine_tampered_proof_rejected(ready):
    env, _, _ = ready

    raw = bytearray(
        base64.b64decode(env.proof.proof, validate=True)
    )

    raw[-1] ^= 1

    changed = replace(
        env.proof,
        proof=base64.b64encode(raw).decode("ascii"),
    )

    result = _stage1(env, proof=changed)

    assert not result.eligible
    assert _count(env, "stored_proofs") == 0
    assert _count(env, "policy_decisions") == 0


def test_genuine_response_mismatch_rejected(ready):
    env, _, _ = ready

    changed = replace(
        env.proof,
        response="RAISES_CONCERN",
    )

    result = _stage1(
        env,
        proof=changed,
        response="RAISES_CONCERN",
    )

    assert not result.eligible
    assert _count(env, "policy_decisions") == 0


def test_genuine_acceptance_rollback(ready):
    env, _, _ = ready

    stage1 = _stage1(env)
    assert stage1.eligible

    stored = _save(env, stage1)

    with pytest.raises(RuntimeError, match="rollback"):
        with env.transaction() as conn:
            stage2 = _stage2(env, conn, stage1)
            accept(env, conn, stage2)

            raise RuntimeError("rollback")

    assert repo.get_proof_by_submission_id(SUB) == stored
    assert _count(env, "policy_decisions") == 0


def test_genuine_reverification_preserves_record(ready):
    env, _, _ = ready

    first = _stage1(env)
    assert first.eligible

    stored = _save(env, first)

    second = _stage1(env)
    assert second.eligible

    assert second.verification is not first.verification
    assert second.proof_ref == first.proof_ref

    assert _save(env, second) == stored

    with env.transaction() as conn:
        stage2 = _stage2(env, conn, second)
        accept(env, conn, stage2)

    assert _count(env, "stored_proofs") == 1
    assert _count(env, "policy_decisions") == 1


def test_genuine_recovery_after_service_reconfiguration(ready):
    env, _, _ = ready

    first = _stage1(env)
    assert first.eligible

    stored = _save(env, first)

    el.configure(env.deps)

    recovered = repo.get_proof_by_submission_id(SUB)
    assert recovered == stored

    recovered_submission = replace(
        env.proof,
        proof=recovered.proof,
    )

    fresh = _stage1(env, proof=recovered_submission)

    assert fresh.eligible
    assert fresh.verification is not first.verification
    assert fresh.proof_ref == stored.proof_ref
    assert fresh.proof_digest == stored.proof_digest

    assert _save(
        env, fresh, proof=recovered_submission
    ) == stored

    with env.transaction() as conn:
        stage2 = _stage2(
            env, conn, fresh,
            proof=recovered_submission,
        )
        accept(env, conn, stage2)

    assert _count(env, "stored_proofs") == 1
    assert _count(env, "policy_decisions") == 1


def test_genuine_expired_credential_blocks_acceptance(
    ready, monkeypatch
):
    env, _, _ = ready

    first = _stage1(env)
    assert first.eligible

    stored = _save(env, first)

    monkeypatch.setattr(
        env.deps.verifier.credential_registry,
        "is_credential_valid_at",
        lambda *args, **kwargs: False,
    )

    with env.transaction() as conn:
        stage2 = _stage2(env, conn, first)

        assert not stage2.eligible

    assert repo.get_proof_by_submission_id(SUB) == stored
    assert _count(env, "policy_decisions") == 0
