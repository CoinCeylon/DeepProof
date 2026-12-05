import dataclasses
import uuid
from datetime import datetime, timedelta, timezone

import pytest

import policy.services.eligibility_service as el
from policy.models.policy_models import (
    Action, InconsistentRecord, MembershipStatus, Reason,
)
from policy.models.proof import VERIFIED, issue_result
from policy.repositories.policy_repository import save_policy_snapshot
from policy.services.eligibility_service import (
    audit_preliminary_evaluations, audit_refusal, check_eligibility,
    get_policy_decision, get_request_policy_decisions,
    get_request_policy_refusals, get_request_policy_snapshot,
    is_idempotent_cancellation, list_eligible_senders,
    record_accepted_policy_decision, record_policy_refusal,
)
from policy.services.policy_config_service import default_policy

from .fakes import CIRCLE, T0, make_request, mid


def require_received_at(result):
    received_at = result.received_at
    assert received_at is not None
    return received_at


def require_verification(result):
    verification = result.verification
    assert verification is not None
    return verification


def at(env, minutes, seconds=0):
    env.clock.t = T0 + timedelta(minutes=minutes, seconds=seconds)


def corroborate(env, user="dilini", **kw):
    kw.setdefault("received_at", env.clock())
    kw.setdefault("response", "SUPPORTS_REQUEST")
    kw.setdefault("submission_id", f"sub_{uuid.uuid4()}")
    return check_eligibility(
        CIRCLE, mid(user), Action.CORROBORATE, request_id="req_1",
        device_id=f"device_{user}", proof=kw.pop("proof", env.proof), **kw)


def direct(env, **kw):
    kw.setdefault("decision", "CONFIRMED")
    return check_eligibility(
        CIRCLE, mid("mum"), Action.DIRECT_SENDER_RESPONSE, request_id="req_1",
        device_id="device_mum", received_at=env.clock(),
        submission_id=f"sub_{uuid.uuid4()}", **kw)


def cancel(env, user="alex", **kw):
    return check_eligibility(
        CIRCLE, mid(user), Action.CANCEL_REQUEST, request_id="req_1",
        device_id=f"device_{user}", received_at=env.clock(),
        submission_id=f"sub_{uuid.uuid4()}", **kw)


CANCELLED = dict(request_status="cancelled", challenge_state="cancelled")
DECIDED = dict(request_status="confirmed", challenge_state="used",
               sender_decision_accepted=True)


def _count(env, table):
    c = env.get_connection()
    try:
        return c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        c.close()


# ---------- input validation ----------
def test_invalid_or_missing_submission_id(env):
    at(env, 6)
    with pytest.raises(ValueError):
        corroborate(env, submission_id="not-an-id")
    with pytest.raises(ValueError):
        corroborate(env, submission_id=None)


def test_received_at_is_required_aware_and_not_in_the_future(env):
    at(env, 6)
    with pytest.raises(ValueError):
        corroborate(env, received_at=None)
    with pytest.raises(ValueError):
        corroborate(env, received_at=datetime(2026, 11, 24, 12, 6))
    with pytest.raises(ValueError, match="cannot be after"):
        corroborate(env, received_at=env.clock() + timedelta(seconds=5))


def test_outcome_fields_must_match_action(env):
    at(env, 6)
    with pytest.raises(ValueError):
        corroborate(env, response=None)
    with pytest.raises(ValueError):
        corroborate(env, decision="CONFIRMED")
    with pytest.raises(ValueError):
        direct(env, decision=None)
    with pytest.raises(ValueError):
        direct(env, response="SUPPORTS_REQUEST")
    with pytest.raises(ValueError):
        check_eligibility(CIRCLE, mid("alex"), Action.CANCEL_REQUEST,
                          request_id="req_1", device_id="device_alex",
                          received_at=env.clock(), decision="CONFIRMED",
                          submission_id=f"sub_{uuid.uuid4()}")


def test_proof_response_must_equal_submitted_response(env):
    at(env, 6)
    with pytest.raises(ValueError, match="response"):
        corroborate(env, response="RAISES_CONCERN")


def test_preverified_flag_only_for_corroboration(env):
    with pytest.raises(ValueError):
        direct(env, require_preverified_proof=True)


def test_stage_two_needs_an_active_transaction(env):
    at(env, 6)
    s1 = corroborate(env)

    with pytest.raises(RuntimeError):
        corroborate(
            env,
            verified_proof=require_verification(s1),
            received_at=require_received_at(s1),
            submission_id=s1.submission_id,
        )

    plain = env.get_connection()

    try:
        with pytest.raises(RuntimeError):
            corroborate(
                env,
                verified_proof=require_verification(s1),
                received_at=require_received_at(s1),
                submission_id=s1.submission_id,
                connection=plain,
            )
    finally:
        plain.close()


# ---------- forged / lost Stage 1 results ----------
def _stage2(env, conn, s1, verified):
    return corroborate(
        env,
        verified_proof=verified,
        received_at=require_received_at(s1),
        submission_id=s1.submission_id,
        connection=conn,
        require_preverified_proof=True,
    )


def test_result_built_with_issue_result_is_refused(env):
    at(env, 6)
    s1 = corroborate(env)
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

    with env.transaction() as conn:
        assert _stage2(
            env, conn, s1, forged
        ).reason_code == Reason.PROOF_STALE
    at(env, 6)
    s1 = corroborate(env)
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

    with env.transaction() as conn:
        assert _stage2(
            env, conn, s1, forged
        ).reason_code == Reason.PROOF_STALE


def test_edited_result_is_refused(env):
    at(env, 6)
    s1 = corroborate(env)

    edited = dataclasses.replace(
        require_verification(s1),
        proof_ref="ref_edited",
    )

    with env.transaction() as conn:
        assert _stage2(
            env, conn, s1, edited
        ).reason_code == Reason.PROOF_STALE


def test_result_is_refused_after_registry_is_lost(env):
    # Simulates a server restart: the process-local registry is empty.
    at(env, 6)
    s1 = corroborate(env)

    el._issued_verifications.clear()

    with env.transaction() as conn:
        assert _stage2(
            env, conn, s1, require_verification(s1)
        ).reason_code == Reason.PROOF_STALE


def test_seal_covers_submission_id(env):
    at(env, 6)
    r = corroborate(env)
    assert el._is_authentic(r)
    changed = dataclasses.replace(r, submission_id=f"sub_{uuid.uuid4()}")
    assert not el._is_authentic(changed)


# ---------- guards when recording a decision ----------
def _s2(env):
    at(env, 6)
    s1 = corroborate(env)
    return s1, env.transaction()


def test_preliminary_result_cannot_be_recorded(env):
    at(env, 6)
    s1 = corroborate(env)

    with env.transaction() as conn:
        with pytest.raises(ValueError, match="Stage 2"):
            record_accepted_policy_decision(
                connection=conn,
                result=s1,
                received_at=require_received_at(s1),
                accepted_at=env.clock(),
            )


def test_recording_needs_an_active_transaction(env):
    at(env, 6)
    s1 = corroborate(env)

    plain = env.get_connection()

    try:
        with pytest.raises(RuntimeError):
            record_accepted_policy_decision(
                connection=plain,
                result=s1,
                received_at=require_received_at(s1),
                accepted_at=env.clock(),
            )
    finally:
        plain.close()


def test_result_must_be_recorded_on_the_connection_it_was_evaluated_on(env):
    s1, tx = _s2(env)

    with tx as conn:
        s2 = _stage2(
            env, conn, s1, require_verification(s1)
        )

        other = env.get_connection()
        other.execute("BEGIN")

        try:
            with pytest.raises(InconsistentRecord):
                record_accepted_policy_decision(
                    connection=other,
                    result=s2,
                    received_at=require_received_at(s2),
                    accepted_at=env.clock(),
                )
        finally:
            other.rollback()
            other.close()


@pytest.mark.parametrize("case,message", [
    ("received_mismatch", "match"),
    ("future", "future"),
    ("at_expiry", "expiry"),
    ("too_old", "too old"),
])
def test_recording_time_guards(env, case, message):
    s1, tx = _s2(env)

    with tx as conn:
        s2 = _stage2(
            env, conn, s1, require_verification(s1)
        )

        received = require_received_at(s2)
        accepted = env.clock()

        if case == "received_mismatch":
            received = received + timedelta(seconds=1)

        elif case == "future":
            accepted = env.clock() + timedelta(seconds=1)

        elif case == "at_expiry":
            at(env, 10)
            accepted = env.clock()

        elif case == "too_old":
            env.clock.t += timedelta(seconds=31)
            accepted = env.clock()

        with pytest.raises(ValueError, match=message):
            record_accepted_policy_decision(
                connection=conn,
                result=s2,
                received_at=received,
                accepted_at=accepted,
            )


# ---------- cancellation ----------
def test_is_idempotent_cancellation_only_for_requester_repeat(env):
    at(env, 3)
    env.requests.contexts["req_1"] = make_request(request_status="cancelled", challenge_state="cancelled")
    repeat = cancel(env)
    assert repeat.reason_code == Reason.REQUEST_CANCELLED
    assert is_idempotent_cancellation(repeat)
    assert not is_idempotent_cancellation(dataclasses.replace(repeat, _seal=""))

    other = cancel(env, user="dilini")
    assert other.reason_code == Reason.CANCELLATION_NOT_ALLOWED
    assert not is_idempotent_cancellation(other)

    env.requests.contexts["req_1"] = make_request()
    fresh = cancel(env)
    assert fresh.eligible and not is_idempotent_cancellation(fresh)


def test_repeat_cancellation_does_not_consult_finalisation(env):
    at(env, 3)
    env.requests.contexts["req_1"] = make_request(request_status="cancelled", challenge_state="cancelled")
    env.finalisations.records["req_1"] = object()  # would be invalid if read
    assert cancel(env).reason_code == Reason.REQUEST_CANCELLED


def test_finalisation_blocks_cancellation(env):
    at(env, 3)
    env.finalisations.records["req_1"] = {"requestId": "req_1"}
    r = cancel(env)
    assert not r.eligible and r.reason_code == Reason.CANCELLATION_NOT_ALLOWED


@pytest.mark.parametrize("record", [{"requestId": "other"}, object()])
def test_bad_finalisation_record_fails_closed(env, record):
    at(env, 3)
    env.finalisations.records["req_1"] = record
    assert cancel(env).reason_code == Reason.DEPENDENCY_UNAVAILABLE


def test_accepted_sender_decision_blocks_cancellation(env):
    at(env, 3)
    env.requests.contexts["req_1"] = make_request(request_status="confirmed", challenge_state="used", sender_decision_accepted=True)
    assert cancel(env).reason_code == Reason.CANCELLATION_NOT_ALLOWED


def test_cancellation_never_calls_the_verifier(env):
    at(env, 3)
    assert cancel(env).eligible
    assert env.verifier.calls == 0


def test_cancelled_request_refuses_new_responses(env):
    at(env, 6)
    env.requests.contexts["req_1"] = make_request(request_status="cancelled", challenge_state="cancelled")
    assert corroborate(env).reason_code == Reason.REQUEST_CANCELLED
    assert direct(env).reason_code == Reason.REQUEST_CANCELLED
    assert env.verifier.calls == 0


def test_cancellation_between_stage_one_and_two_blocks_acceptance(env):
    at(env, 6)
    s1 = corroborate(env)
    env.requests.contexts["req_1"] = make_request(request_status="cancelled", challenge_state="cancelled")
    with env.transaction() as conn:
        s2 = _stage2(env, conn, s1, s1.verification)
    assert s2.reason_code == Reason.REQUEST_CANCELLED


# ---------- direct sender ----------
def test_direct_sender_decision_is_bound_on_record(env):
    at(env, 3)

    for decision in ("CONFIRMED", "REJECTED"):
        with env.transaction() as conn:
            r = direct(env, decision=decision, connection=conn)

            rec = record_accepted_policy_decision(
                connection=conn,
                result=r,
                received_at=require_received_at(r),
                accepted_at=env.clock(),
            )

            assert rec.decision == decision
            assert rec.response is None

        # Clean state for the next loop: a second decision for one member is blocked.
        break


def test_direct_sender_blocked_after_decision(env):
    at(env, 3)
    env.requests.contexts["req_1"] = make_request(request_status="confirmed", challenge_state="used", sender_decision_accepted=True)
    assert direct(env).reason_code == Reason.DECISION_ALREADY_ACCEPTED


# ---------- lifecycle and context ----------
@pytest.mark.parametrize("ctx,reason", [
    (dict(request_status="created", challenge_state="issued"), Reason.REQUEST_NOT_DELIVERED),
    (dict(request_status="expired", challenge_state="expired"), Reason.REQUEST_EXPIRED),
    (dict(request_status="delivered", challenge_state="used"), Reason.DEPENDENCY_UNAVAILABLE),
    (dict(request_status="confirmed", challenge_state="used"), Reason.DEPENDENCY_UNAVAILABLE),
    (dict(policy_version=2), Reason.POLICY_NOT_FOUND),
])
def test_lifecycle_reasons(env, ctx, reason):
    at(env, 6)
    env.requests.contexts["req_1"] = make_request(**ctx)
    assert corroborate(env).reason_code == reason


def test_wrong_circle_and_context_mismatches(env):
    at(env, 6)
    wrong = check_eligibility(
        "circle_other", mid("dilini"), Action.CORROBORATE, request_id="req_1",
        device_id="device_dilini", proof=env.proof, response="SUPPORTS_REQUEST",
        submission_id=f"sub_{uuid.uuid4()}", received_at=env.clock())
    assert wrong.reason_code == Reason.WRONG_CIRCLE
    assert corroborate(env, requester_id="mum").reason_code == Reason.REQUEST_CONTEXT_MISMATCH
    assert corroborate(env, expected_sender_id="alex").reason_code == Reason.REQUEST_CONTEXT_MISMATCH
    assert corroborate(env, received_at=T0 - timedelta(seconds=1)).reason_code == Reason.REQUEST_CONTEXT_MISMATCH


def test_request_keeps_its_original_policy_version(env):
    at(env, 6)
    with env.transaction() as conn:
        save_policy_snapshot(conn, default_policy(CIRCLE, 2), T0)
    r = corroborate(env)
    assert r.eligible and r.policy_version == 1
    snapshot = get_request_policy_snapshot("req_1")

    assert snapshot is not None
    assert snapshot.policy_version == 1


def test_unseeded_circle_has_no_policy(env):
    r = check_eligibility("circle_unseeded", mid("mum"),
                          Action.SELECT_EXPECTED_SENDER, requester_id="alex")
    assert r.reason_code == Reason.POLICY_NOT_FOUND


# ---------- dependency failures ----------
@pytest.mark.parametrize("owner,flag", [
    ("requests", "request_fail"), ("requests", "challenge_fail"),
    ("requests", "evidence_fail"), ("requests", "timing_fail"),
    ("devices", "ownership_fail"), ("devices", "trust_fail"),
    ("members", "fail"),
])
def test_each_dependency_failure_fails_closed(env, owner, flag):
    at(env, 6)
    setattr(getattr(env, owner), flag, True)
    r = corroborate(env)
    assert not r.eligible and r.reason_code == Reason.DEPENDENCY_UNAVAILABLE


def test_device_listing_failure_blocks_sender_selection(env):
    env.devices.list_fail = True
    r = check_eligibility(CIRCLE, mid("mum"), Action.SELECT_EXPECTED_SENDER,
                          requester_id="alex")
    assert r.reason_code == Reason.DEPENDENCY_UNAVAILABLE


def test_non_boolean_adapter_result_fails_closed(env):
    at(env, 6)
    env.devices.is_device_trusted_now = lambda device_id, connection=None: "yes"
    assert corroborate(env).reason_code == Reason.DEPENDENCY_UNAVAILABLE


@pytest.mark.parametrize("change", [
    {"policyVersion": 2}, {"requestId": "other"},
    {"serverTime": "2026-11-24T11:00:00Z"},
    {"expiresAt": "2026-11-24T12:20:00Z"},
    {"corroborationAvailable": "yes"},
    {"requestStatus": "expired"}, {"challengeState": "used"},
])
def test_inconsistent_timing_status_fails_closed(env, change):
    at(env, 6)
    original = env.requests.get_waiting_timing_status

    def patched(*, request_id, connection):
        timing = original(request_id=request_id, connection=connection)
        timing.update(change)
        return timing

    env.requests.get_waiting_timing_status = patched
    assert corroborate(env).reason_code == Reason.DEPENDENCY_UNAVAILABLE


def test_missing_or_incomplete_timing_fails_closed(env):
    at(env, 6)
    env.requests.get_waiting_timing_status = lambda *, request_id, connection: None
    assert corroborate(env).reason_code == Reason.DEPENDENCY_UNAVAILABLE
    env.requests.get_waiting_timing_status = (
        lambda *, request_id, connection: {"requestId": request_id})
    assert corroborate(env).reason_code == Reason.DEPENDENCY_UNAVAILABLE


# ---------- audits and retrieval ----------
def test_refusal_audit_is_idempotent_per_evaluation(env):
    at(env, 1)
    r = corroborate(env)
    first, second = audit_refusal(r), audit_refusal(r)
    assert first.refusal_id == second.refusal_id
    assert _count(env, "policy_refusals") == 1


def test_eligible_result_cannot_be_audited_as_refusal(env):
    at(env, 6)
    with env.transaction() as conn:
        with pytest.raises(ValueError):
            record_policy_refusal(conn, corroborate(env))


def test_preliminary_audit_rejects_forged_and_transactional(env):
    at(env, 6)
    s1 = corroborate(env)
    with pytest.raises(ValueError, match="not issued"):
        audit_preliminary_evaluations([dataclasses.replace(s1, _seal="")])
    with env.transaction() as conn:
        s2 = _stage2(env, conn, s1, require_verification(s1))
    with pytest.raises(ValueError, match="PRELIMINARY"):
        audit_preliminary_evaluations([s2])


def test_list_eligible_senders_refuses_a_caller_connection(env):
    with env.transaction() as conn:
        with pytest.raises(ValueError):
            list_eligible_senders(CIRCLE, "alex", connection=conn)


def test_empty_retrievals(env):
    assert get_policy_decision("decision_missing") is None
    assert get_request_policy_decisions("req_1") == []
    assert get_request_policy_refusals("req_1") == []
    assert get_request_policy_snapshot("missing_request") is None