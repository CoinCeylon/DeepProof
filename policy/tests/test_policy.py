import dataclasses
import sqlite3
import uuid
from datetime import timedelta

import pytest
from typing import Any
import policy.services.eligibility_service as el
from policy.services.eligibility_service import (
    audit_preliminary_evaluations,
    audit_refusal,
    check_eligibility,
    get_policy_decision,
    get_request_policy_decisions,
    get_request_policy_snapshot,
    list_eligible_senders,
    record_accepted_policy_decision,
    record_policy_refusal,
)
from policy.models.policy_models import Action, MembershipStatus, MemberRecord, Permission, Reason, Role
from policy.services.policy_config_service import PolicyConfigError, default_policy, validate_policy
from policy.models.proof import ProofVerificationResult, issue_result
from policy.repositories.policy_repository import PolicyVersionExists, init_policy_tables, save_policy_snapshot

from .fakes import CIRCLE, T0, UTC, make_request, mid, store_proof


def corroborate(env, user="dilini", device=None, **kw):
    kw.setdefault("received_at", env.clock())
    kw.setdefault("response", "SUPPORTS_REQUEST")
    kw.setdefault(
        "submission_id",
        f"sub_{uuid.uuid4()}",
    )

    return check_eligibility(
        CIRCLE,
        mid(user),
        Action.CORROBORATE,
        request_id="req_1",
        device_id=device or f"device_{user}",
        proof=kw.pop("proof", env.proof),
        **kw,
    )


def at(env, minutes, seconds=0):
    env.clock.t = T0 + timedelta(minutes=minutes, seconds=seconds)

def require_received_at(result):
    received_at = result.received_at
    assert received_at is not None
    return received_at

def count(env, table):
    c = env.get_connection()
    try:
        return c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        c.close()


# ---------- evaluation does not persist ----------
def test_check_eligibility_never_writes(env):
    at(env, 6)
    corroborate(env)
    corroborate(env, user="alex")
    assert count(env, "policy_decisions") == 0 and count(env, "policy_refusals") == 0


# membership, role, separation
def test_pt1_designated_member_eligible_after_unlock(env):
    at(env, 6)
    r = corroborate(env)
    assert r.eligible and r.reason_code == Reason.ELIGIBLE_CORROBORATOR and r.proof_status == "VERIFIED"
    assert r.proof_digest and r.request_hash and r.member_id == mid("dilini")


@pytest.mark.parametrize("status", [MembershipStatus.INVITED, MembershipStatus.PENDING_APPROVAL,
                                    MembershipStatus.SUSPENDED, MembershipStatus.REMOVED])
def test_pt2_non_active_refused(env, status):
    at(env, 6)
    env.members.replace(mid("dilini"), status=status)
    assert corroborate(env).reason_code == Reason.MEMBER_NOT_ACTIVE


def test_pt3_non_member_and_wrong_circle(env):
    at(env, 6)
    missing_member = check_eligibility(
        CIRCLE,
        "member_x",
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_dilini",
        proof=env.proof,
        response="SUPPORTS_REQUEST",
        submission_id=f"sub_{uuid.uuid4()}",
        received_at=env.clock(),
    )
    assert missing_member.reason_code == Reason.NOT_A_MEMBER
    env.members.records["member_other_eve"] = MemberRecord(
        "member_other_eve",
        "other_circle",
        "dilini",
        "ACTIVE",
        frozenset({Role.CORROBORATOR}),
        frozenset({Permission.CORROBORATE_REQUEST}),
    )
    r = check_eligibility(
        CIRCLE,
        "member_other_eve",
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_dilini",
        proof=env.proof,
        response="SUPPORTS_REQUEST",
        submission_id=f"sub_{uuid.uuid4()}",
        received_at=env.clock(),
    )
    assert r.reason_code == Reason.WRONG_CIRCLE


def test_pt4_needs_both_role_and_permission(env):
    at(env, 6)
    env.members.replace(mid("dilini"), permissions=frozenset())
    assert corroborate(env).reason_code == Reason.MISSING_CORROBORATION_PERMISSION


def test_pt5_requester_and_sender_excluded_by_user_id(env):
    at(env, 6)
    assert corroborate(env, user="alex").reason_code == Reason.IS_REQUESTER
    assert corroborate(env, user="mum").reason_code == Reason.IS_EXPECTED_SENDER


def test_pt18_duplicate_membership_refused(env):
    at(env, 6)
    env.requests.contexts["req_1"] = make_request(accepted_corroborator_ids=frozenset({mid("dilini")}))
    assert corroborate(env).reason_code == Reason.DUPLICATE_MEMBER


def test_sender_decision_blocks_corroboration(env):
    at(env, 6)
    env.requests.contexts["req_1"] = make_request(
        request_status="confirmed",
        challenge_state="used",
        sender_decision_accepted=True,
    )
    assert corroborate(env).reason_code == Reason.DECISION_ALREADY_ACCEPTED


# timing
def test_locked_before_five_minutes(env):
    at(env, 4, 59)
    assert corroborate(env).reason_code == Reason.CORROBORATION_LOCKED


def test_pt16_exactly_five_minutes_open_and_pt15_ten_expired(env):
    at(env, 5)
    assert corroborate(env).eligible
    at(env, 10)
    assert corroborate(env).reason_code == Reason.REQUEST_EXPIRED


def test_pt28_early_corroboration(env):
    at(env, 2)
    env.requests.contexts["req_1"] = make_request(early_corroboration_requested_at=T0 + timedelta(minutes=1))
    assert corroborate(env).eligible
    at(env, 10)
    assert corroborate(env).reason_code == Reason.REQUEST_EXPIRED


def test_early_request_made_in_the_future_does_not_unlock(env):
    at(env, 2)
    env.requests.contexts["req_1"] = make_request(early_corroboration_requested_at=T0 + timedelta(minutes=3))
    assert corroborate(env).reason_code == Reason.CORROBORATION_LOCKED


# devices
def test_pt17_untrusted_device_and_other_members_device(env):
    at(env, 6)
    env.devices.trusted["device_dilini"] = False
    assert corroborate(env).reason_code == Reason.DEVICE_NOT_TRUSTED
    env.devices.trusted["device_dilini"] = True
    assert corroborate(env, device="device_kamal").reason_code == Reason.DEVICE_NOT_TRUSTED


# proof handling, fail closed
def test_pt8_rejected_and_wrong_context(env):
    at(env, 6)
    env.verifier.mode = "REJECTED"
    r = corroborate(env)
    assert not r.eligible and r.reason_code == Reason.PROOF_INVALID and r.proof_status == "REJECTED"
    env.verifier.mode = "WRONG_CONTEXT"
    assert corroborate(env).reason_code == Reason.PROOF_WRONG_CONTEXT


@pytest.mark.parametrize("mode", ["UNAVAILABLE", "RAISE"])
def test_pt10_unavailable_fails_closed(env, mode):
    at(env, 6)
    env.verifier.mode = mode
    r = corroborate(env)
    assert not r.eligible and r.reason_code == Reason.VERIFIER_UNAVAILABLE and r.proof_status == "UNAVAILABLE"
    assert "try again" in r.user_message


def test_verifier_timeout_fails_closed(env):
    at(env, 6)
    env.verifier.delay = 0.4
    env.deps.verifier_timeout_seconds = 0.05
    r = corroborate(env)
    assert not r.eligible and r.reason_code == Reason.VERIFIER_UNAVAILABLE


def test_missing_proof_and_metadata_mismatch_do_not_call_verifier(env):
    at(env, 6)
    r = check_eligibility(
        CIRCLE,
        mid("dilini"),
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_dilini",
        response="SUPPORTS_REQUEST",
        submission_id=f"sub_{uuid.uuid4()}",
        received_at=env.clock(),
    )
    assert r.reason_code == Reason.PROOF_REQUIRED
    bad = dataclasses.replace(env.proof, request_hash="ff" * 32)
    r = corroborate(env, proof=bad)
    assert r.reason_code == Reason.PROOF_WRONG_CONTEXT
    assert r.proof_status is None
    assert env.verifier.calls == 0


def test_only_real_midnight_mode_is_accepted_by_default(env):
    at(env, 6)
    env.deps.allowed_verification_modes = frozenset({"REAL_MIDNIGHT"})  # normal configuration
    r = corroborate(env)
    assert not r.eligible and r.reason_code == Reason.VERIFIER_UNAVAILABLE and r.verification_mode == "TEST_FAKE"


def test_p25_callers_cannot_build_a_verifier_result(env):
    with pytest.raises(TypeError):
        ProofVerificationResult(
            status="VERIFIED",
            reason_code=None,
            proof_ref=None,
            verification_mode="REAL_MIDNIGHT",
            context_binding=None,  # type: ignore[arg-type]
            proof_digest="d",
            verified_at=T0,
        )


# two-stage verification
def stage1(env, user="dilini"):
    return corroborate(env, user=user)



def stage2(env, conn, s1, user="dilini", proof=None, device=None):
    return check_eligibility(
        CIRCLE,
        mid(user),
        Action.CORROBORATE,
        request_id="req_1",
        device_id=device or f"device_{user}",
        proof=proof or env.proof,
        verified_proof=s1.verification,
        received_at=require_received_at(s1),
        submission_id=s1.submission_id,
        response=s1.response,
        connection=conn,
    )


def test_two_stage_reuses_result_without_calling_verifier_again(env):
    at(env, 6)
    s1 = stage1(env)
    assert s1.eligible and s1.verification is not None and env.verifier.calls == 1
    with env.transaction() as conn:
        s2 = stage2(env, conn, s1)
        assert s2.eligible and s2.reason_code == Reason.ELIGIBLE_CORROBORATOR
    assert env.verifier.calls == 1


def test_stage_two_result_not_reusable_for_another_member_device_or_proof(env):
    at(env, 6)
    s1 = stage1(env)
    with env.transaction() as conn:
        assert stage2(env, conn, s1, user="kamal").reason_code == Reason.PROOF_WRONG_CONTEXT
        assert stage2(env, conn, s1, proof=dataclasses.replace(env.proof, proof="other")).reason_code == Reason.PROOF_WRONG_CONTEXT
    env.members.replace(mid("kamal"), user_id="kamal")
    # same member, different device
    env.devices.owner["device_dilini2"] = "dilini"
    env.devices.trusted["device_dilini2"] = True
    with env.transaction() as conn:
        assert stage2(env, conn, s1, device="device_dilini2").reason_code == Reason.PROOF_WRONG_CONTEXT


def test_stage_two_result_must_be_fresh(env):
    at(env, 6)
    s1 = stage1(env)
    env.clock.t += timedelta(seconds=121)
    with env.transaction() as conn:
        assert stage2(env, conn, s1).reason_code == Reason.PROOF_STALE


def test_stage_two_revalidates_every_mutable_condition(env):
    at(env, 6)
    s1 = stage1(env)
    with env.transaction() as conn:
        env.devices.trusted["device_dilini"] = False
        assert stage2(env, conn, s1).reason_code == Reason.DEVICE_NOT_TRUSTED
        env.devices.trusted["device_dilini"] = True
        env.members.replace(mid("dilini"), status=MembershipStatus.REMOVED)
        assert stage2(env, conn, s1).reason_code == Reason.MEMBER_NOT_ACTIVE
        env.members.replace(mid("dilini"), status=MembershipStatus.ACTIVE)
        env.requests.contexts["req_1"] = make_request(request_status="confirmed",
        challenge_state="used", sender_decision_accepted=True)
        assert stage2(env, conn, s1).reason_code == Reason.DECISION_ALREADY_ACCEPTED
        env.requests.contexts["req_1"] = make_request(accepted_corroborator_ids=frozenset({mid("dilini")}))
        assert stage2(env, conn, s1).reason_code == Reason.DUPLICATE_MEMBER
        env.requests.contexts["req_1"] = make_request()
        at(env, 10)
        assert stage2(env, conn, s1).reason_code == Reason.REQUEST_EXPIRED


# helpers: accept, direct sender, cancel
def accept(env, conn, user="dilini", s1=None, accepted_at=None):
    if s1 is None:
        s1 = stage1(env, user=user)

    received_at = require_received_at(s1)

    # The original proof must be saved before it is accepted (idempotent per submission).
    store_proof(env, s1, conn)

    r = check_eligibility(
        CIRCLE,
        mid(user),
        Action.CORROBORATE,
        request_id="req_1",
        device_id=f"device_{user}",
        proof=env.proof,
        verified_proof=s1.verification,
        received_at=received_at,
        submission_id=s1.submission_id,
        response=s1.response,
        connection=conn,
    )

    rec = record_accepted_policy_decision(
        connection=conn,
        result=r,
        received_at=received_at,
        accepted_at=accepted_at or env.clock(),
    )

    return r, rec


def direct_sender_response(
    env,
    user="mum",
    device=None,
    connection=None,
):
    return check_eligibility(
        CIRCLE,
        mid(user),
        Action.DIRECT_SENDER_RESPONSE,
        request_id="req_1",
        device_id=device or f"device_{user}",
        decision="CONFIRMED",
        submission_id=f"sub_{uuid.uuid4()}",
        received_at=env.clock(),
        connection=connection,
    )


def cancel_request(env, user="alex", device=None, connection=None):
    return check_eligibility(
        CIRCLE,
        mid(user),
        Action.CANCEL_REQUEST,
        request_id="req_1",
        device_id=device or f"device_{user}",
        received_at=env.clock(),
        submission_id=f"sub_{uuid.uuid4()}",
        connection=connection,
    )


# direct sender: no proof
def test_direct_sender_needs_no_proof(env):
    at(env, 3)

    r = direct_sender_response(env)
    assert (
        r.eligible
        and r.proof_status is None
        and r.verification_mode is None
        and env.verifier.calls == 0
    )

    wrong = direct_sender_response(env, user="dilini")
    assert wrong.reason_code == Reason.NOT_EXPECTED_SENDER

    env.devices.trusted["device_mum"] = False
    assert direct_sender_response(env).reason_code == Reason.DEVICE_NOT_TRUSTED

    env.devices.trusted["device_mum"] = True
    at(env, 10)
    assert direct_sender_response(env).reason_code == Reason.REQUEST_EXPIRED

# sender selection
def test_select_expected_sender(env):
    ok = check_eligibility(CIRCLE, mid("mum"), Action.SELECT_EXPECTED_SENDER, requester_id="alex")
    assert ok.eligible and ok.reason_code == Reason.ELIGIBLE_SENDER
    assert check_eligibility(CIRCLE, mid("alex"), Action.SELECT_EXPECTED_SENDER, requester_id="alex").reason_code == Reason.IS_REQUESTER
    env.devices.trusted["device_mum"] = False
    assert check_eligibility(CIRCLE, mid("mum"), Action.SELECT_EXPECTED_SENDER, requester_id="alex").reason_code == Reason.NO_TRUSTED_DEVICE
    env.devices.trusted["device_mum"] = True
    env.members.replace(mid("mum"), status=MembershipStatus.SUSPENDED)
    assert check_eligibility(CIRCLE, mid("mum"), Action.SELECT_EXPECTED_SENDER, requester_id="alex").reason_code == Reason.MEMBER_NOT_ACTIVE


def test_selection_policy_version_check_and_sender_list(env):
    assert check_eligibility(CIRCLE, mid("mum"), Action.SELECT_EXPECTED_SENDER, requester_id="alex",
                             expected_policy_version=1).eligible
    assert check_eligibility(CIRCLE, mid("mum"), Action.SELECT_EXPECTED_SENDER, requester_id="alex",
                             expected_policy_version=2).reason_code == Reason.POLICY_VERSION_CHANGED
    assert sorted(list_eligible_senders(CIRCLE, "alex")) == sorted(
    ("mum", "dilini", "kamal")
    )

    assert count(env, "policy_decisions") == 0
    assert count(env, "policy_refusals") == 0


# dependency failures
def test_unreadable_dependency_is_a_refusal_not_a_crash_or_success(env):
    at(env, 6)
    env.members.fail = True
    r = corroborate(env)
    assert not r.eligible and r.reason_code == Reason.DEPENDENCY_UNAVAILABLE


def test_database_errors_propagate(env):
    at(env, 6)

    def boom(*a, **k):
        raise sqlite3.OperationalError("database is locked")
    env.members.get_member_by_id = boom
    with pytest.raises(sqlite3.OperationalError):
        corroborate(env)


def test_connection_is_passed_to_every_lookup(env):
    at(env, 6)
    with env.transaction() as conn:
        check_eligibility(
            CIRCLE,
            mid("dilini"),
            Action.CORROBORATE,
            request_id="req_1",
            device_id="device_dilini",
            proof=env.proof,
            response="SUPPORTS_REQUEST",
            submission_id=f"sub_{uuid.uuid4()}",
            received_at=env.clock(),
            connection=conn,
        )
        assert env.members.last_connection is conn
        assert env.devices.last_connection is conn
        assert env.requests.last_connection is conn


def test_accepted_decision_is_complete_and_inserted_in_callers_transaction(env):
    at(env, 6)
    s1 = stage1(env)

    at(env, 6, 1)

    with env.transaction() as conn:
        r, rec = accept(
            env,
            conn,
            s1=s1,
            accepted_at=env.clock(),
        )
    saved = get_policy_decision(rec.policy_decision_id)
    assert saved is not None
    assert saved == rec
    assert saved.eligible
    assert (saved.request_id, saved.circle_id, saved.member_id, saved.device_id, saved.action) == \
        ("req_1", CIRCLE, mid("dilini"), "device_dilini", "CORROBORATE")
    assert saved.policy_version == 1 and saved.reason_code == Reason.ELIGIBLE_CORROBORATOR
    assert saved.proof_status == "VERIFIED" and saved.verification_mode == "TEST_FAKE" and saved.proof_digest
    assert saved.evaluated_at and saved.received_at and saved.accepted_at > saved.received_at
    assert saved.request_hash
    assert [d.policy_decision_id for d in get_request_policy_decisions("req_1")] == [rec.policy_decision_id]


def test_rollback_removes_the_accepted_decision(env):
    at(env, 6)
    s1 = stage1(env)
    with pytest.raises(RuntimeError):
        with env.transaction() as conn:
            accept(env, conn, s1=s1)
            raise RuntimeError("evidence save failed")

    assert count(env, "policy_decisions") == 0


def test_only_eligible_non_selection_results_can_be_recorded(env):
    at(env, 6)
    refused = corroborate(env, user="alex")
    sel = check_eligibility(
        CIRCLE,
        mid("mum"),
        Action.SELECT_EXPECTED_SENDER,
        requester_id="alex",
    )
    with env.transaction() as conn:
        with pytest.raises(ValueError):
            record_accepted_policy_decision(
                connection=conn,
                result=refused,
                received_at=require_received_at(refused),
                accepted_at=env.clock(),
            )
        with pytest.raises(ValueError):
            record_accepted_policy_decision(
                connection=conn,
                result=sel,
                received_at=env.clock(),
                accepted_at=env.clock(),
            )
        ok = corroborate(env)
        with pytest.raises(ValueError):
            record_accepted_policy_decision(
                connection=conn,
                result=ok,
                received_at=require_received_at(ok),
                accepted_at=require_received_at(ok) - timedelta(seconds=1),
            )


def test_database_blocks_a_second_accepted_decision_for_the_same_member(env):
    at(env, 6)
    s1 = stage1(env)

    with env.transaction() as conn:
        accept(env, conn, s1=s1)

    with pytest.raises(sqlite3.IntegrityError):
        with env.transaction() as conn:
            accept(env, conn, s1=s1)


def test_direct_sender_decision_records_with_no_proof_fields(env):
    at(env, 3)

    with env.transaction() as conn:
        r = direct_sender_response(env, connection=conn)

        rec = record_accepted_policy_decision(
            connection=conn,
            result=r,
            received_at=require_received_at(r),
            accepted_at=env.clock(),
        )

    assert rec.proof_status is None
    assert rec.verification_mode is None
    assert rec.reason_code == Reason.ELIGIBLE_SENDER


def test_history_survives_later_revocation_and_policy_change(env):
    at(env, 6)
    with env.transaction() as conn:
        _, rec = accept(env, conn)
    env.devices.trusted["device_dilini"] = False
    env.members.replace(mid("dilini"), status=MembershipStatus.REMOVED)
    v2 = default_policy(CIRCLE, 2)
    with env.transaction() as conn:
        save_policy_snapshot(conn, v2, T0)
    saved = get_policy_decision(rec.policy_decision_id)
    snapshot = get_request_policy_snapshot("req_1")

    assert saved is not None
    assert snapshot is not None

    assert saved.eligible
    assert snapshot.required_count == 2
    assert snapshot.policy_version == 1


# refusal audit survives a rolled-back acceptance
def test_refusal_audit_is_kept_after_rollback(env):
    at(env, 6)
    env.devices.trusted["device_dilini"] = False

    with pytest.raises(RuntimeError):
        with env.transaction() as conn:
            r = check_eligibility(
                CIRCLE,
                mid("dilini"),
                Action.CORROBORATE,
                request_id="req_1",
                device_id="device_dilini",
                proof=env.proof,
                response="SUPPORTS_REQUEST",
                submission_id=f"sub_{uuid.uuid4()}",
                received_at=env.clock(),
                connection=conn,
            )
            raise RuntimeError("acceptance aborted")

    audit_refusal(r)

    assert count(env, "policy_refusals") == 1
    assert count(env, "policy_decisions") == 0

    eligible = check_eligibility(
        CIRCLE,
        mid("mum"),
        Action.SELECT_EXPECTED_SENDER,
        requester_id="alex",
    )

    with pytest.raises(ValueError):
        audit_refusal(eligible)


# immutability, versions, config
def test_tables_are_immutable(env):
    at(env, 6)
    with env.transaction() as conn:
        accept(env, conn)
    c = env.get_connection()
    for sql in ("UPDATE policy_snapshots SET policy_json='{}'", "DELETE FROM policy_snapshots",
                "UPDATE policy_decisions SET reason_code='X'", "DELETE FROM policy_decisions"):
        with pytest.raises(sqlite3.DatabaseError):
            c.execute(sql)
    c.close()


def test_snapshot_versions_must_increment_by_one(env):
    with pytest.raises(ValueError):
        with env.transaction() as conn:
            save_policy_snapshot(conn, default_policy(CIRCLE, 3), T0)
    with pytest.raises(ValueError):
        with env.transaction() as conn:
            save_policy_snapshot(conn, default_policy(CIRCLE, 1), T0)


def test_policy_validation_and_read_only_settings():
    bad = default_policy(CIRCLE)
    bad["corroboration"]["required_count"] = 0
    bad["timing"]["corroboration_unlock_minutes"] = 10
    bad["proof"]["verification_mode"] = "TEST_FAKE"
    with pytest.raises(PolicyConfigError) as exc:
        validate_policy(bad)
    assert "REAL_MIDNIGHT" in str(exc.value)
    from policy.services.policy_config_service import Policy
    p = Policy.from_settings(default_policy(CIRCLE))
    p.settings["corroboration"]["required_count"] = 99
    assert p.required_count == 2

# Hardening tests
import threading
import time
from datetime import datetime

from policy.services.eligibility_service import get_policy_audit, get_request_policy_refusals
from policy.models.policy_models import DependencyUnavailable, InconsistentRecord, RequestContext
from policy.models.proof import MidnightProofSubmission
from policy.repositories.policy_repository import fetch_policy_audit, insert_policy_decision

from .fakes import COMMIT, HASH


# RequestContext timestamp validation
def _ctx(**kw):
    base: dict[str, Any] = dict(
        request_id="r",
        circle_id=CIRCLE,
        requester_id="alex",
        expected_sender_id="mum",
        request_hash=HASH,
        policy_version=1,
        challenge_id="c",
        challenge_commitment=COMMIT,
        created_at=T0,
        expires_at=T0 + timedelta(minutes=10),
        request_status="delivered",
        challenge_state="issued",
    )
    base.update(kw)
    return RequestContext(**base)


@pytest.mark.parametrize("bad", [
    dict(created_at=datetime(2026, 11, 24, 12, 0)),
    dict(expires_at=datetime(2026, 11, 24, 12, 10)),
    dict(expires_at=T0),
    dict(expires_at=T0 - timedelta(minutes=1)),
    dict(early_corroboration_requested_at=datetime(2026, 11, 24, 12, 1)),
    dict(policy_version=0),
    dict(policy_version=True),
    dict(request_hash=""),
    dict(created_at="2026-11-24T12:00:00Z"),
])
def test_request_context_rejects_bad_values(bad):
    with pytest.raises(InconsistentRecord):
        _ctx(**bad)


def test_valid_request_context_is_accepted():
    assert _ctx().expires_at > _ctx().created_at


def test_inconsistent_stored_request_fails_closed(env):
    at(env, 6)

    def bad_lookup(request_id, connection=None):
        return object()
    env.requests.get_request = bad_lookup
    r = corroborate(env)
    assert not r.eligible and r.reason_code == Reason.DEPENDENCY_UNAVAILABLE


# proof submission validation
@pytest.mark.parametrize("bad", [
    dict(proof=""), dict(proof="   "), dict(proof=None), dict(proof=b"bytes"), dict(proof=123),
    dict(circle_id=""), dict(action=None),
    dict(request_id=""), dict(request_hash=5), dict(challenge_id="  "), dict(challenge_commitment=[]),
    dict(policy_version=0), dict(policy_version="1"), dict(policy_version=True),
])
def test_proof_submission_rejects_bad_input(bad):
    base: dict[str, Any] = dict(
    proof="p",
    circle_id=CIRCLE,
    action="CORROBORATE",
    request_id="req_1",
    request_hash=HASH,
    challenge_id="ch_1",
    challenge_commitment=COMMIT,
    policy_version=1,
    response="SUPPORTS_REQUEST",
)
    base.update(bad)
    with pytest.raises(ValueError):
        MidnightProofSubmission(**base)


@pytest.mark.parametrize("proof", [
    "AAECAwQFBgc=",                      # base64
    "0xdeadbeef",                        # hex
    '{"pi_a": ["1", "2"], "n": 3}',      # JSON
    "proof-\u00e9\u4e2d\u6587",          # unicode
    "x" * 2_000_000,                     # large: format and size are not restricted here
    " leading and trailing spaces ",
])
def test_valid_proof_formats_are_not_rejected(proof):
    submission = MidnightProofSubmission(
    proof=proof,
    circle_id=CIRCLE,
    action="CORROBORATE",
    request_id="req_1",
    request_hash=HASH,
    challenge_id="ch_1",
    challenge_commitment=COMMIT,
    policy_version=1,
    response="SUPPORTS_REQUEST",
)

    assert submission.proof == proof


# verifier concurrency cap
def test_stuck_verifier_cannot_pile_up_threads(env):
    at(env, 6)
    env.deps.max_concurrent_verifications = 1
    el.configure(env.deps)
    env.verifier.delay = 0.5
    env.deps.verifier_timeout_seconds = 0.05
    first = corroborate(env)
    assert first.reason_code == Reason.VERIFIER_UNAVAILABLE and env.verifier.calls == 1
    second = corroborate(env)  # the slow call still holds the only slot
    assert second.reason_code == Reason.VERIFIER_UNAVAILABLE and env.verifier.calls == 1
    time.sleep(0.7)             # the slow call finishes and frees its slot
    env.verifier.delay = 0.0
    env.deps.verifier_timeout_seconds = 1.0
    assert corroborate(env).eligible and env.verifier.calls == 2


# list_eligible_senders must not hide failures
def test_sender_list_never_looks_complete_when_a_dependency_failed(env):
    def down(user_id, connection=None):
        raise DependencyUnavailable("device service down")
    env.devices.get_user_devices = down
    with pytest.raises(DependencyUnavailable):
        list_eligible_senders(CIRCLE, "alex")


# result authenticity seal
def test_hand_built_or_edited_results_cannot_be_persisted(env):
    at(env, 6)
    stage_one = stage1(env)
    refused = corroborate(env, user="alex")

    with env.transaction() as conn:
        real = stage2(env, conn, stage_one)
        forged = dataclasses.replace(real, _seal="")
        edited = dataclasses.replace(
            refused,
            eligible=True,
            reason_code=Reason.ELIGIBLE_CORROBORATOR,
            proof_status="VERIFIED",
            proof_digest="d" * 64,
        )
        swapped = dataclasses.replace(real, member_id=mid("kamal"))

        from policy.models.policy_models import EligibilityResult

        handmade = EligibilityResult(
            eligible=True,
            reason_code=Reason.ELIGIBLE_CORROBORATOR,
            policy_version=1,
            action=Action.CORROBORATE,
            request_id="req_1",
            circle_id=CIRCLE,
            member_id=mid("dilini"),
            device_id="device_dilini",
            proof_status="VERIFIED",
            proof_digest="f" * 64,
            evaluated_at=real.evaluated_at,
            received_at=require_received_at(real),
            submission_id=real.submission_id,
        )

        for bad in (forged, edited, swapped, handmade):
            with pytest.raises(ValueError, match="not issued"):
                record_accepted_policy_decision(
                    connection=conn,
                    result=bad,
                    received_at=require_received_at(bad),
                    accepted_at=env.clock(),
                )

        store_proof(env, stage_one, conn)
        record_accepted_policy_decision(
            connection=conn,
            result=real,
            received_at=require_received_at(real),
            accepted_at=env.clock(),
        )


# repository validates before SQL
def _good_record(env):
    at(env, 6)
    s1 = stage1(env)
    with env.transaction() as conn:
        store_proof(env, s1, conn)
        r = stage2(env, conn, s1)
        return record_accepted_policy_decision(
            connection=conn,
            result=r,
            received_at=require_received_at(r),
            accepted_at=env.clock(),
        )


def test_repository_rejects_invalid_decisions_before_sql(env):
    good = _good_record(env)

    fresh = dataclasses.replace(
        good,
        policy_decision_id="decision_new",
        member_id="member_x",
    )

    naive = datetime(2026, 11, 24, 12, 6)

    def unchecked_replace(record, **changes):
        # Create a modified record without running dataclass validation
        clone = object.__new__(type(record))

        for field in dataclasses.fields(record):
            object.__setattr__(
                clone,
                field.name,
                changes.get(
                    field.name,
                    getattr(record, field.name),
                ),
            )

        return clone

    cases = [
        unchecked_replace(fresh, eligible=False),
        unchecked_replace(
            fresh,
            action=Action.SELECT_EXPECTED_SENDER,
        ),
        unchecked_replace(fresh, policy_version=0),
        unchecked_replace(fresh, accepted_at=naive),
        unchecked_replace(fresh, received_at=naive),
        unchecked_replace(fresh, proof_status=None),
        unchecked_replace(
            fresh,
            action=Action.DIRECT_SENDER_RESPONSE,
        ),
        unchecked_replace(
            fresh,
            accepted_at=require_received_at(good) - timedelta(seconds=1),
        ),
        unchecked_replace(fresh, request_id=""),
    ]

    connection = env.get_connection()
    executed_sql = []
    connection.set_trace_callback(executed_sql.append)

    try:
        for bad in cases:
            executed_sql.clear()

            with pytest.raises((ValueError, TypeError)):
                insert_policy_decision(connection, bad)

            assert executed_sql == [], (
                "Repository executed SQL before rejecting an invalid decision"
            )
    finally:
        connection.set_trace_callback(None)


# refusal retrieval and policy audit
def test_refusals_can_be_retrieved(env):
    at(env, 1)
    r = corroborate(env)  # locked
    audit_refusal(r)
    rows = get_request_policy_refusals("req_1")
    assert len(rows) == 1 and rows[0].reason_code == Reason.CORROBORATION_LOCKED
    assert rows[0].member_id == mid("dilini") and rows[0].policy_version == 1


def test_policy_changes_are_audited_and_immutable(env):
    v2 = default_policy(CIRCLE, 2)
    with env.transaction() as conn:
        save_policy_snapshot(conn, v2, T0 + timedelta(hours=1), changed_by=mid("alex"))
    audit = get_policy_audit(CIRCLE)
    assert [a.new_policy_version for a in audit] == [1, 2]
    assert audit[0].changed_by == "system" and audit[0].previous_policy_version is None
    assert audit[1].changed_by == mid("alex") and audit[1].previous_policy_version == 1
    previous_settings = audit[1].previous_settings
    new_settings = audit[1].new_settings

    assert previous_settings is not None
    assert new_settings is not None

    assert previous_settings["corroboration"]["required_count"] == 2
    assert new_settings["corroboration"]["required_count"] == 2
    c = env.get_connection()
    with pytest.raises(sqlite3.DatabaseError):
        c.execute("UPDATE policy_audit SET changed_by='x'")
    with pytest.raises(sqlite3.DatabaseError):
        c.execute("DELETE FROM policy_audit")
    c.close()


def test_failed_policy_save_leaves_no_audit_row(env):
    with pytest.raises(ValueError):
        with env.transaction() as conn:
            save_policy_snapshot(conn, default_policy(CIRCLE, 5), T0)
    assert len(get_policy_audit(CIRCLE)) == 1


# concurrency: exactly one acceptance wins
def test_two_simultaneous_acceptances_only_one_succeeds(env):
    at(env, 6)
    results, barrier = [], threading.Barrier(2)

    def attempt():
        try:
            stage_one_result = stage1(env)
            barrier.wait()
            with env.transaction() as conn:
                store_proof(env, stage_one_result, conn)
                r = stage2(env, conn, stage_one_result)
                record_accepted_policy_decision(
                    connection=conn,
                    result=r,
                    received_at=require_received_at(r),
                    accepted_at=env.clock(),
                )
            results.append("accepted")
        except sqlite3.IntegrityError:
            results.append("blocked")
    threads = [threading.Thread(target=attempt) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == ["accepted", "blocked"]
    assert count(env, "policy_decisions") == 1

# cancellation eligibility
def test_requester_can_be_eligible_to_cancel_delivered_request(env):
    at(env, 3)

    result = cancel_request(env)

    assert result.eligible
    assert result.action == Action.CANCEL_REQUEST


def test_non_requester_cannot_cancel_request(env):
    at(env, 3)

    result = cancel_request(env, user="dilini")

    assert not result.eligible


@pytest.mark.parametrize(
    "request_status,challenge_state",
    [
        ("created", "issued"),
        ("delivered", "used"),
        ("delivered", "expired"),
    ],
)
def test_cancellation_requires_delivered_request_and_issued_challenge(
    env, request_status, challenge_state
):
    at(env, 3)
    env.requests.contexts["req_1"] = make_request(
        request_status=request_status,
        challenge_state=challenge_state,
    )

    result = cancel_request(env)

    assert not result.eligible


def test_cancellation_after_expiry_is_refused(env):
    at(env, 10)

    result = cancel_request(env)

    assert not result.eligible


def test_repeated_cancellation_by_requester_is_idempotent(env):
    env.requests.contexts["req_1"] = make_request(
        request_status="cancelled",
        challenge_state="cancelled",
    )

    result = cancel_request(env)

    assert not result.eligible
    assert result.reason_code == Reason.REQUEST_CANCELLED


def test_all_five_immutable_tables_block_update_and_delete(env):
    # Create a policy decision.
    at(env, 6)
    with env.transaction() as conn:
        accept(env, conn)

    # Create a refusal.
    at(env, 1)
    refusal = corroborate(env)
    audit_refusal(refusal)

    # Create preliminary evaluation records.
    _, preliminary_results = el.evaluate_eligible_senders(CIRCLE, "alex")
    audit_preliminary_evaluations(preliminary_results)

    # policy_snapshots and policy_audit already contain the initial snapshot.
    connection = env.get_connection()
    try:
        update_statements = (
            "UPDATE policy_snapshots SET policy_json = policy_json",
            "UPDATE policy_decisions SET reason_code = reason_code",
            "UPDATE policy_refusals SET reason_code = reason_code",
            "UPDATE policy_preliminary_evaluations SET reason_code = reason_code",
            "UPDATE policy_audit SET changed_by = changed_by",
        )
        delete_statements = (
            "DELETE FROM policy_snapshots",
            "DELETE FROM policy_decisions",
            "DELETE FROM policy_refusals",
            "DELETE FROM policy_preliminary_evaluations",
            "DELETE FROM policy_audit",
        )

        for statement in update_statements:
            with pytest.raises(sqlite3.DatabaseError):
                connection.execute(statement)

        for statement in delete_statements:
            with pytest.raises(sqlite3.DatabaseError):
                connection.execute(statement)
    finally:
        connection.close()


def test_eligible_cancellation_can_be_recorded_as_a_policy_decision(env):
    at(env, 3)

    with env.transaction() as connection:
        result = cancel_request(env, connection=connection)
        assert result.eligible

        record = record_accepted_policy_decision(
            connection=connection,
            result=result,
            received_at=require_received_at(result),
            accepted_at=env.clock(),
        )

    assert record.action == Action.CANCEL_REQUEST
    assert record.eligible
    assert record.proof_status is None
    assert record.proof_ref is None

def test_requester_cannot_cancel_using_untrusted_device(env):
    at(env, 3)

    env.devices.trusted["device_alex"] = False

    result = cancel_request(env)

    assert not result.eligible


def test_requester_cannot_cancel_using_another_members_device(env):
    at(env, 3)

    result = cancel_request(
        env,
        user="alex",
        device="device_dilini",
    )

    assert not result.eligible


def test_repeated_cancellation_does_not_create_another_decision(env):
    at(env, 3)

    with env.transaction() as connection:
        first = cancel_request(env, connection=connection)

        assert first.eligible

        first_record = record_accepted_policy_decision(
            connection=connection,
            result=first,
            received_at=require_received_at(first),
            accepted_at=env.clock(),
        )

    decisions_before = count(env, "policy_decisions")
    refusals_before = count(env, "policy_refusals")

    env.requests.contexts["req_1"] = make_request(
        request_status="cancelled",
        challenge_state="cancelled",
    )

    second = cancel_request(env)

    assert not second.eligible
    assert second.reason_code == Reason.REQUEST_CANCELLED

    assert count(env, "policy_decisions") == decisions_before
    assert count(env, "policy_refusals") == refusals_before

    saved = get_policy_decision(first_record.policy_decision_id)
    assert saved is not None

    assert saved == first_record
    assert saved.action == Action.CANCEL_REQUEST


def test_repeated_cancellation_preserves_original_decision(env):
    at(env, 3)

    with env.transaction() as connection:
        first = cancel_request(env, connection=connection)

        original_record = record_accepted_policy_decision(
            connection=connection,
            result=first,
            received_at=require_received_at(first),
            accepted_at=env.clock(),
        )

    original_count = count(env, "policy_decisions")

    at(env, 4)

    env.requests.contexts["req_1"] = make_request(
        request_status="cancelled",
        challenge_state="cancelled",
    )

    second = cancel_request(env)

    assert not second.eligible
    assert second.reason_code == Reason.REQUEST_CANCELLED

    saved = get_policy_decision(original_record.policy_decision_id)
    assert saved is not None

    assert saved == original_record
    assert count(env, "policy_decisions") == original_count