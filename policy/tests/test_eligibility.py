import sqlite3
from datetime import timedelta

import pytest

from policy.services.eligibility_service import (
    audit_preliminary_evaluations,
    audit_refusal,
    check_eligibility,
    evaluate_eligible_senders,
    get_current_family_policy,
    get_family_policy_version,
    get_request_policy_snapshot,
    record_accepted_policy_decision,
    save_proof_record,
)
from policy.models.policy_models import Action, MembershipStatus, Reason
from policy.services.policy_config_service import default_policy
from policy.repositories.policy_repository import save_policy_snapshot

from .fakes import CIRCLE, T0, mid, make_request


def move_clock(env, minutes=0, seconds=0):
    env.clock.t = T0 + timedelta(minutes=minutes, seconds=seconds)

def require_received_at(result):
    received_at = result.received_at
    assert received_at is not None
    return received_at

def require_submission_id(result):
    submission_id = result.submission_id
    assert submission_id is not None
    return submission_id

def require_verification(result):
    verification = result.verification
    assert verification is not None
    return verification

def corroborate(env, user="dilini", **kwargs):
    kwargs.setdefault("received_at", env.clock())
    kwargs.setdefault("response", "SUPPORTS_REQUEST")
    kwargs.setdefault(
        "submission_id",
        "sub_00000000-0000-4000-8000-000000000001",
    )

    return check_eligibility(
        CIRCLE,
        mid(user),
        Action.CORROBORATE,
        request_id="req_1",
        device_id=f"device_{user}",
        proof=env.proof,
        **kwargs,
    )

def test_unconfigured_service_raises(monkeypatch):
    import policy.services.eligibility_service as eligibility

    monkeypatch.setattr(eligibility, "_deps", None)

    with pytest.raises(RuntimeError, match="not configured"):
        eligibility.get_dependencies()


def test_corroboration_is_read_only(env):
    move_clock(env, 6)
    result = corroborate(env)

    assert result.eligible
    assert env.verifier.calls == 1

    connection = env.get_connection()
    try:
        assert connection.execute(
            "SELECT COUNT(*) FROM policy_decisions"
        ).fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM policy_refusals"
        ).fetchone()[0] == 0
    finally:
        connection.close()


def test_unknown_action_is_rejected(env):
    with pytest.raises(ValueError, match="unknown action"):
        check_eligibility(CIRCLE, mid("dilini"), "UNKNOWN")


def test_expected_sender_selection_requires_requester(env):
    with pytest.raises(ValueError, match="requester_id"):
        check_eligibility(
            CIRCLE,
            mid("mum"),
            Action.SELECT_EXPECTED_SENDER,
        )


def test_request_not_found_returns_refusal(env):
    result = check_eligibility(
        CIRCLE,
        mid("dilini"),
        Action.CORROBORATE,
        request_id="missing",
        device_id="device_dilini",
        proof=env.proof,
        response="SUPPORTS_REQUEST",
        submission_id="sub_00000000-0000-4000-8000-000000000001",
        received_at=env.clock(),
    )

    assert result.reason_code == Reason.REQUEST_NOT_FOUND


def test_request_and_challenge_lookups_receive_same_connection(env):
    move_clock(env, 6)

    with env.transaction() as connection:
        result = corroborate(env, connection=connection)

    assert result.eligible
    assert env.requests.last_connection is connection
    assert env.members.last_connection is connection
    assert env.devices.last_connection is connection


def test_challenge_missing_fails_closed(env):
    env.requests.get_challenge_for_request = lambda request_id, connection=None: None

    result = corroborate(env)
    assert result.reason_code == Reason.DEPENDENCY_UNAVAILABLE


def test_non_mapping_request_record_fails_closed(env):
    env.requests.get_request = lambda request_id, connection=None: object()

    result = corroborate(env)

    assert not result.eligible
    assert result.reason_code == Reason.DEPENDENCY_UNAVAILABLE


def test_non_mapping_challenge_record_fails_closed(env):
    env.requests.get_challenge_for_request = (
        lambda request_id, connection=None: object()
    )

    result = corroborate(env)

    assert not result.eligible
    assert result.reason_code == Reason.DEPENDENCY_UNAVAILABLE


def test_challenge_issue_time_must_match_request_creation(env):
    original = env.requests.get_challenge_for_request

    def wrong_issue_time(request_id, connection=None):
        challenge = original(request_id, connection)
        challenge["issuedAt"] = "2026-11-24T12:01:00Z"
        return challenge

    env.requests.get_challenge_for_request = wrong_issue_time

    result = corroborate(env)
    assert result.reason_code == Reason.DEPENDENCY_UNAVAILABLE


def test_request_hash_mismatch_fails_closed(env):
    original = env.requests.get_challenge_for_request

    def wrong_hash(request_id, connection=None):
        challenge = original(request_id, connection)
        challenge["requestHash"] = "ff" * 32
        return challenge

    env.requests.get_challenge_for_request = wrong_hash

    result = corroborate(env)
    assert result.reason_code == Reason.DEPENDENCY_UNAVAILABLE


def test_request_timestamp_must_be_timezone_aware(env):
    original = env.requests.get_request

    def naive_timestamp(request_id, connection=None):
        request = original(request_id, connection)
        request["createdAt"] = "2026-11-24T12:00:00"
        return request

    env.requests.get_request = naive_timestamp

    result = corroborate(env)
    assert result.reason_code == Reason.DEPENDENCY_UNAVAILABLE


def test_early_corroboration_requires_requester_action(env):
    move_clock(env, 2)
    env.requests.contexts["req_1"] = make_request(
        early_corroboration_requested_at=T0 + timedelta(minutes=1)
    )

    assert corroborate(env).eligible


def test_early_corroboration_timestamp_in_future_does_not_unlock(env):
    move_clock(env, 2)
    env.requests.contexts["req_1"] = make_request(
        early_corroboration_requested_at=T0 + timedelta(minutes=3)
    )

    assert corroborate(env).reason_code == Reason.CORROBORATION_LOCKED


def test_stage_two_requires_preverified_result_when_requested(env):
    move_clock(env, 6)

    with pytest.raises(ValueError, match="preverified"):
        check_eligibility(
            CIRCLE,
            mid("dilini"),
            Action.CORROBORATE,
            request_id="req_1",
            device_id="device_dilini",
            proof=env.proof,
            response="SUPPORTS_REQUEST",
            submission_id="sub_00000000-0000-4000-8000-000000000001",
            received_at=env.clock(),
            require_preverified_proof=True,
        )


def test_stage_two_reuses_stage_one_verification(env):
    move_clock(env, 6)
    # stage_one = corroborate(env)
    # assert stage_one.eligible
    stage_one = corroborate(env)

    print("ELIGIBLE:", stage_one.eligible)
    print("REASON:", stage_one.reason_code)
    print("VERIFICATION:", stage_one.verification)
    print("VERIFIER CALLS:", env.verifier.calls)

    assert stage_one.eligible
    assert env.verifier.calls == 1

    with env.transaction() as connection:
        stage_two = corroborate(
            env,
            verified_proof=require_verification(stage_one),
            received_at=require_received_at(stage_one),
            connection=connection,
            require_preverified_proof=True,
        )

    assert stage_two.eligible
    assert env.verifier.calls == 1


def test_stage_two_rechecks_membership(env):
    move_clock(env, 6)
    stage_one = corroborate(env)
    env.members.replace(mid("dilini"), status=MembershipStatus.REMOVED)

    with env.transaction() as connection:
        stage_two = corroborate(
            env,
            verified_proof=require_verification(stage_one),
            received_at=require_received_at(stage_one),
            connection=connection,
            require_preverified_proof=True,
        )

    assert stage_two.reason_code == Reason.MEMBER_NOT_ACTIVE


def test_stage_two_rechecks_device_trust(env):
    move_clock(env, 6)
    stage_one = corroborate(env)
    env.devices.trusted["device_dilini"] = False

    with env.transaction() as connection:
        stage_two = corroborate(
            env,
            verified_proof=require_verification(stage_one),
            received_at=require_received_at(stage_one),
            connection=connection,
            require_preverified_proof=True,
        )

    assert stage_two.reason_code == Reason.DEVICE_NOT_TRUSTED


def test_stage_two_rechecks_duplicate_corroboration(env):
    move_clock(env, 6)
    stage_one = corroborate(env)
    env.requests.contexts["req_1"] = make_request(
        accepted_corroborator_ids=frozenset({mid("dilini")})
    )

    with env.transaction() as connection:
        stage_two = corroborate(
            env,
            verified_proof=require_verification(stage_one),
            received_at=require_received_at(stage_one),
            connection=connection,
            require_preverified_proof=True,
        )

    assert stage_two.reason_code == Reason.DUPLICATE_MEMBER


def test_stage_two_rechecks_accepted_sender_decision(env):
    move_clock(env, 6)
    stage_one = corroborate(env)

    assert stage_one.eligible
    assert stage_one.verification is not None

    # A sender decision means the request has been finalised
    # and its challenge has been consumed.
    env.requests.contexts["req_1"] = make_request(
        sender_decision_accepted=True,
        request_status="confirmed",
        challenge_state="used",
    )

    with env.transaction() as connection:
        stage_two = corroborate(
            env,
            verified_proof=require_verification(stage_one),
            received_at=require_received_at(stage_one),
            connection=connection,
            require_preverified_proof=True,
        )

    assert stage_two.reason_code == Reason.DECISION_ALREADY_ACCEPTED


def test_stage_two_rejects_stale_verification(env):
    move_clock(env, 6)
    stage_one = corroborate(env)
    env.clock.t += timedelta(seconds=121)

    with env.transaction() as connection:
        stage_two = corroborate(
            env,
            verified_proof=require_verification(stage_one),
            received_at=require_received_at(stage_one),
            connection=connection,
            require_preverified_proof=True,
        )

    assert stage_two.reason_code == Reason.PROOF_STALE


def test_direct_sender_response_does_not_call_verifier(env):
    result = check_eligibility(
        CIRCLE,
        mid("mum"),
        Action.DIRECT_SENDER_RESPONSE,
        request_id="req_1",
        device_id="device_mum",
        decision="CONFIRMED",
        received_at=env.clock(),
        submission_id="sub_00000000-0000-4000-8000-000000000002",
    )

    assert result.eligible
    assert result.proof_status is None
    assert env.verifier.calls == 0


def test_policy_retrieval_functions(env):
    current_policy = get_current_family_policy(CIRCLE)
    assert current_policy is not None
    assert current_policy.policy_version == 1

    policy_version = get_family_policy_version(CIRCLE, 1)
    assert policy_version is not None
    assert policy_version.policy_version == 1

    assert get_family_policy_version(CIRCLE, 99) is None

    snapshot = get_request_policy_snapshot("req_1")
    assert snapshot is not None
    assert snapshot.policy_version == 1


def test_policy_retrieval_accepts_caller_connection(env):
    with env.transaction() as connection:
        current_policy = get_current_family_policy(CIRCLE, connection)
        assert current_policy is not None
        assert current_policy.policy_version == 1

        policy_version = get_family_policy_version(
            CIRCLE, 1, connection
        )
        assert policy_version is not None
        assert policy_version.policy_version == 1

        snapshot = get_request_policy_snapshot("req_1", connection)
        assert snapshot is not None
        assert snapshot.policy_version == 1


def test_accepted_decision_requires_authentic_result(env):
    move_clock(env, 6)
    result = corroborate(env)

    with env.transaction() as connection:
        with pytest.raises(ValueError, match="not issued"):
            record_accepted_policy_decision(
                connection=connection,
                result=type(result)(
                    eligible=True,
                    reason_code=Reason.ELIGIBLE_CORROBORATOR,
                    policy_version=1,
                ),
                received_at=require_received_at(result),
                accepted_at=env.clock(),
            )


def test_accepted_decision_is_persisted_in_caller_transaction(env):
    move_clock(env, 6)
    stage_one = corroborate(env)

    assert stage_one.eligible

    with env.transaction() as connection:
        save_proof_record(
            submission_id=require_submission_id(stage_one),
            received_at=require_received_at(stage_one),
            proof=env.proof,
            verification=require_verification(stage_one),
            connection=connection,
        )

        result = corroborate(
            env,
            verified_proof=require_verification(stage_one),
            received_at=require_received_at(stage_one),
            connection=connection,
            require_preverified_proof=True,
        )

        record = record_accepted_policy_decision(
            connection=connection,
            result=result,
            received_at=require_received_at(result),
            accepted_at=env.clock(),
        )

    connection = env.get_connection()
    try:
        row = connection.execute(
            "SELECT COUNT(*) FROM policy_decisions WHERE policy_decision_id=?",
            (record.policy_decision_id,),
        ).fetchone()[0]

        assert row == 1
    finally:
        connection.close()


def test_refusal_audit_uses_separate_transaction(env):
    move_clock(env, 1)
    result = corroborate(env)

    record = audit_refusal(result)
    assert record.reason_code == Reason.CORROBORATION_LOCKED

    connection = env.get_connection()
    try:
        assert connection.execute(
            "SELECT COUNT(*) FROM policy_refusals"
        ).fetchone()[0] == 1
    finally:
        connection.close()


def test_preliminary_evaluation_audit(env):
    eligible, results = evaluate_eligible_senders(CIRCLE, "alex")
    assert "mum" in eligible

    records = audit_preliminary_evaluations(results)
    assert len(records) == len(results)


def test_sender_evaluation_passes_caller_connection(env):
    with env.transaction() as connection:
        eligible, results = evaluate_eligible_senders(
            CIRCLE,
            "alex",
            connection=connection,
        )

    assert "mum" in eligible
    assert results