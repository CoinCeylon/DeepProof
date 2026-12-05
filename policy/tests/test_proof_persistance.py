import dataclasses
import sqlite3
import threading
from datetime import timedelta
from typing import cast

import pytest

import policy.services.eligibility_service as el
from policy.models.proof import VERIFIED, issue_result
from policy.models.policy_models import Action, Reason
from policy.repositories import policy_repository as repo
from policy.services.eligibility_service import (
    check_eligibility,
    record_accepted_policy_decision,
    record_verified_proof,
    save_proof_record,
)

from .fakes import CIRCLE, T0, mid

def require_received_at(result):
    received_at = result.received_at
    assert received_at is not None
    return received_at


def require_verification(result):
    verification = result.verification
    assert verification is not None
    return verification

SUB = "sub_00000000-0000-4000-8000-0000000000a1"
SUB2 = "sub_00000000-0000-4000-8000-0000000000a2"


def _stage1(env, sub=SUB, proof=None, response="SUPPORTS_REQUEST", user="dilini"):
    env.clock.t = T0 + timedelta(minutes=6)
    return check_eligibility(
        CIRCLE, mid(user), Action.CORROBORATE,
        request_id="req_1", device_id=f"device_{user}",
        proof=proof or env.proof, response=response,
        submission_id=sub, received_at=env.clock(),
    )


def _stage2(env, conn, s1, proof=None, response=None, user="dilini"):
    return check_eligibility(
        CIRCLE,
        mid(user),
        Action.CORROBORATE,
        request_id="req_1",
        device_id=f"device_{user}",
        proof=proof or env.proof,
        verified_proof=require_verification(s1),
        require_preverified_proof=True,
        received_at=require_received_at(s1),
        submission_id=s1.submission_id,
        response=response or s1.response,
        connection=conn,
    )


def _save(env, s1, proof=None, verification=None, **kw):
    if verification is None:
        verification = require_verification(s1)

    return save_proof_record(
        submission_id=s1.submission_id,
        received_at=require_received_at(s1),
        proof=proof or env.proof,
        verification=verification,
        **kw,
    )


def _reissue(env, s1, proof_ref=None, later_seconds=0):
    """A service-issued VERIFIED result, as if the verifier ran again."""
    v = require_verification(s1)

    context_binding = v.context_binding
    verification_mode = v.verification_mode
    verified_at = v.verified_at

    assert context_binding is not None
    assert verification_mode is not None
    assert verified_at is not None

    new = issue_result(
        VERIFIED,
        None,
        env.proof,
        context_binding,
        verification_mode,
        verified_at + timedelta(seconds=later_seconds),
        proof_ref or v.proof_ref,
    )
    el._remember_verification(new)
    return new


def _count(env, table):
    c = env.get_connection()
    try:
        return c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        c.close()


# ---------- save_proof_record ----------
def test_save_returns_complete_record(env):
    s1 = _stage1(env)
    rec = _save(env, s1)
    assert rec.submission_id == SUB
    assert rec.proof_ref == s1.proof_ref
    assert rec.proof_digest == s1.proof_digest
    assert rec.verification_mode == "TEST_FAKE"
    assert rec.proof == env.proof.proof
    assert rec.context_binding.member_id == mid("dilini")
    assert rec.context_binding.response == "SUPPORTS_REQUEST"


def test_alias_is_the_same_function():
    assert record_verified_proof is save_proof_record


def test_both_lookups_return_the_same_record(env):
    rec = _save(env, _stage1(env))
    assert repo.get_proof_by_submission_id(SUB) == rec
    assert repo.get_proof_by_ref(rec.proof_ref) == rec


def test_missing_proof_returns_none_not_error(env):
    assert repo.get_proof_by_submission_id(SUB) is None
    assert repo.get_proof_by_ref("nope") is None


def test_saving_is_idempotent(env):
    s1 = _stage1(env)
    assert _save(env, s1) == _save(env, s1)
    assert _count(env, "stored_proofs") == 1


def test_reverify_with_same_ref_keeps_original_record(env):
    s1 = _stage1(env)
    first = _save(env, s1)
    second = _save(env, s1, verification=_reissue(env, s1, later_seconds=1))
    assert second == first
    assert second.verified_at == first.verified_at
    assert _count(env, "stored_proofs") == 1


def test_different_proof_ref_for_same_submission_is_rejected(env):
    s1 = _stage1(env)
    first = _save(env, s1)
    with pytest.raises(sqlite3.IntegrityError):
        _save(env, s1, verification=_reissue(env, s1, proof_ref="ref_other"))
    assert repo.get_proof_by_submission_id(SUB) == first


def test_submission_id_cannot_be_reused_by_another_member(env):
    _save(env, _stage1(env, SUB, user="dilini"))
    with pytest.raises(sqlite3.IntegrityError):
        _save(env, _stage1(env, SUB, user="kamal"))


def test_proof_ref_cannot_be_shared_between_submissions(env):
    a = _stage1(env, SUB)
    _save(env, a)
    b = _stage1(env, SUB2)
    with pytest.raises(sqlite3.IntegrityError):
        _save(env, b, verification=_reissue(env, b, proof_ref=a.proof_ref))


def test_verification_not_issued_by_service_is_rejected(env):
    s1 = _stage1(env)
    v = require_verification(s1)

    forged = issue_result(
        VERIFIED,
        None,
        env.proof,
        v.context_binding,
        v.verification_mode,
        v.verified_at,
        "ref_forged",
    )

    with pytest.raises(ValueError, match="not issued"):
        _save(env, s1, verification=forged)


def test_rejected_result_cannot_be_stored(env):
    env.verifier.mode = "REJECTED"
    s1 = _stage1(env)
    assert not s1.eligible
    with pytest.raises(ValueError, match="VERIFIED"):
        _save(env, s1)


def test_disallowed_verifier_mode_cannot_be_stored(env):
    s1 = _stage1(env)
    env.deps.allowed_verification_modes = frozenset({"REAL_MIDNIGHT"})
    with pytest.raises(ValueError, match="not allowed"):
        _save(env, s1)


def test_verification_for_a_different_proof_is_rejected(env):
    s1 = _stage1(env)
    other = dataclasses.replace(env.proof, proof="another-proof")
    with pytest.raises(ValueError):
        _save(env, s1, proof=other)


@pytest.mark.parametrize("bad", ["", "sub_1", None])
def test_invalid_submission_id_is_rejected(env, bad):
    s1 = _stage1(env)

    with pytest.raises(ValueError):
        save_proof_record(
            submission_id=cast(str, bad),
            received_at=require_received_at(s1),
            proof=env.proof,
            verification=require_verification(s1),
        )


def test_concurrent_saves_create_one_record(env):
    s1 = _stage1(env)
    out, errors, barrier = [], [], threading.Barrier(2)

    def worker():
        try:
            barrier.wait()
            out.append(_save(env, s1))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    assert out[0] == out[1]
    assert _count(env, "stored_proofs") == 1


# ---------- durability and connection ownership ----------
def test_saved_proof_survives_rolled_back_acceptance(env):
    s1 = _stage1(env)
    _save(env, s1)
    with pytest.raises(RuntimeError):
        with env.transaction() as conn:
            _stage2(env, conn, s1)
            raise RuntimeError("evidence save failed")
    assert repo.get_proof_by_submission_id(SUB) is not None
    assert _count(env, "policy_decisions") == 0


def test_save_on_callers_connection_is_not_committed_by_us(env):
    s1 = _stage1(env)
    with pytest.raises(RuntimeError):
        with env.transaction() as conn:
            _save(env, s1, connection=conn)
            raise RuntimeError("rollback")
    assert repo.get_proof_by_submission_id(SUB) is None


def test_saving_a_proof_creates_no_decision(env):
    _save(env, _stage1(env))
    assert _count(env, "policy_decisions") == 0


def test_stored_proofs_are_immutable(env):
    _save(env, _stage1(env))
    c = env.get_connection()
    try:
        with pytest.raises(sqlite3.DatabaseError):
            c.execute("UPDATE stored_proofs SET proof = 'x'")
        with pytest.raises(sqlite3.DatabaseError):
            c.execute("DELETE FROM stored_proofs")
    finally:
        c.close()


# ---------- accepted decision <-> stored proof ----------
def test_decision_requires_the_proof_to_be_saved_first(env):
    s1 = _stage1(env)
    with env.transaction() as conn:
        s2 = _stage2(env, conn, s1)
        with pytest.raises(ValueError, match="save_proof_record"):
            record_accepted_policy_decision(
                connection=conn, result=s2,
                received_at=require_received_at(s2), accepted_at=env.clock())
    assert _count(env, "policy_decisions") == 0


def test_decision_rejects_a_stored_proof_that_does_not_match(env):
    s1 = _stage1(env)
    _save(env, s1, verification=_reissue(env, s1, proof_ref="ref_different"))
    with env.transaction() as conn:
        s2 = _stage2(env, conn, s1)
        with pytest.raises(ValueError, match="does not match"):
            record_accepted_policy_decision(
                connection=conn, result=s2,
                received_at=require_received_at(s2), accepted_at=env.clock())


def test_decision_links_to_stored_proof_and_is_retrievable(env):
    s1 = _stage1(env)
    stored = _save(env, s1)
    with env.transaction() as conn:
        s2 = _stage2(env, conn, s1)
        rec = record_accepted_policy_decision(
            connection=conn, result=s2,
            received_at=require_received_at(s2), accepted_at=env.clock())

    assert rec.proof_ref == stored.proof_ref
    assert rec.proof_digest == stored.proof_digest
    assert rec.submission_id == SUB
    assert rec.response == "SUPPORTS_REQUEST"
    assert repo.get_accepted_policy_decision_by_submission_id(SUB) == rec
    assert rec.proof_ref is not None

    proof_record = repo.get_proof_by_ref(rec.proof_ref)

    assert proof_record is not None
    assert proof_record.submission_id == SUB


def test_retry_after_acceptance_creates_nothing_new(env):
    s1 = _stage1(env)
    _save(env, s1)
    with env.transaction() as conn:
        s2 = _stage2(env, conn, s1)
        rec = record_accepted_policy_decision(
            connection=conn, result=s2,
            received_at=require_received_at(s2), accepted_at=env.clock())
    _save(env, s1)  # retry re-saves the same proof
    assert _count(env, "stored_proofs") == 1
    assert _count(env, "policy_decisions") == 1
    assert repo.get_accepted_policy_decision_by_submission_id(SUB) == rec


def test_raises_concern_is_stored_and_bound(env):
    proof = dataclasses.replace(env.proof, response="RAISES_CONCERN")
    s1 = _stage1(env, proof=proof, response="RAISES_CONCERN")
    assert s1.eligible
    stored = _save(env, s1, proof=proof)
    assert stored.context_binding.response == "RAISES_CONCERN"
    with env.transaction() as conn:
        s2 = _stage2(env, conn, s1, proof=proof, response="RAISES_CONCERN")
        rec = record_accepted_policy_decision(
            connection=conn, result=s2,
            received_at=require_received_at(s2), accepted_at=env.clock())
    assert rec.response == "RAISES_CONCERN"


def test_stage_two_cannot_change_the_response(env):
    s1 = _stage1(env)  # SUPPORTS_REQUEST
    swapped = dataclasses.replace(env.proof, response="RAISES_CONCERN")
    with env.transaction() as conn:
        s2 = _stage2(env, conn, s1, proof=swapped, response="RAISES_CONCERN")
    assert not s2.eligible
    assert s2.reason_code == Reason.PROOF_WRONG_CONTEXT


# ---------- get_accepted_policy_decision_by_submission_id ----------
def test_accepted_lookup_missing_and_invalid(env):
    assert repo.get_accepted_policy_decision_by_submission_id(SUB) is None
    with pytest.raises(ValueError):
        repo.get_accepted_policy_decision_by_submission_id("bad")


def test_lookups_leave_callers_connection_open(env):
    c = env.get_connection()
    try:
        assert repo.get_accepted_policy_decision_by_submission_id(SUB, c) is None
        assert repo.get_proof_by_submission_id(SUB, c) is None
        assert repo.get_proof_by_ref("x", c) is None
        c.execute("SELECT 1")  # still usable
    finally:
        c.close()


def test_database_failure_is_not_reported_as_missing(env):
    c = env.get_connection()
    c.close()
    with pytest.raises(sqlite3.ProgrammingError):
        repo.get_proof_by_submission_id(SUB, c)
    with pytest.raises(sqlite3.ProgrammingError):
        repo.get_accepted_policy_decision_by_submission_id(SUB, c)