from dataclasses import FrozenInstanceError
from datetime import timedelta

import pytest

from policy.services.eligibility_service import (
    audit_preliminary_evaluations,
    audit_refusal,
    check_eligibility,
    evaluate_eligible_senders,
    get_policy_audit,
    record_accepted_policy_decision,
)
from policy.models.policy_models import Action, Reason
from policy.services.policy_config_service import default_policy
from policy.repositories.policy_repository import save_policy_snapshot

from .fakes import CIRCLE, T0, mid, store_proof


def _stage_one(env):
    env.clock.t = T0 + timedelta(minutes=6)

    return check_eligibility(
        CIRCLE,
        mid("dilini"),
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_dilini",
        proof=env.proof,
        response="SUPPORTS_REQUEST",
        submission_id="sub_00000000-0000-4000-8000-000000000001",
        received_at=env.clock(),
    )


def _accepted_decision(env):
    stage_one = _stage_one(env)

    assert stage_one.eligible
    assert stage_one.verification is not None
    assert stage_one.received_at is not None

    with env.transaction() as connection:
        store_proof(env, stage_one, connection)
        stage_two = check_eligibility(
            CIRCLE,
            mid("dilini"),
            Action.CORROBORATE,
            request_id="req_1",
            device_id="device_dilini",
            proof=env.proof,
            response="SUPPORTS_REQUEST",
            submission_id="sub_00000000-0000-4000-8000-000000000001",
            verified_proof=stage_one.verification,
            received_at=stage_one.received_at,
            connection=connection,
            require_preverified_proof=True,
        )

        assert stage_two.eligible
        assert stage_two.received_at is not None

        return record_accepted_policy_decision(
            connection=connection,
            result=stage_two,
            received_at=stage_two.received_at,
            accepted_at=env.clock(),
        )


def test_eligibility_result_is_immutable(env):
    result = _stage_one(env)

    with pytest.raises((FrozenInstanceError, AttributeError)):
        setattr(result, "eligible", False)


def test_policy_decision_record_is_immutable(env):
    record = _accepted_decision(env)

    with pytest.raises((FrozenInstanceError, AttributeError)):
        setattr(record, "eligible", False)


def test_policy_refusal_record_is_immutable(env):
    env.clock.t = T0 + timedelta(minutes=1)

    result = check_eligibility(
        CIRCLE,
        mid("dilini"),
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_dilini",
        proof=env.proof,
        response="SUPPORTS_REQUEST",
        submission_id="sub_00000000-0000-4000-8000-000000000001",
        received_at=env.clock(),
    )

    assert result.reason_code == Reason.CORROBORATION_LOCKED

    record = audit_refusal(result)

    with pytest.raises((FrozenInstanceError, AttributeError)):
        setattr(record, "reason_code", "CHANGED")


def test_preliminary_evaluation_records_are_immutable(env):
    _, preliminary_results = evaluate_eligible_senders(CIRCLE, "alex")
    records = audit_preliminary_evaluations(preliminary_results)

    assert records

    with pytest.raises((FrozenInstanceError, AttributeError)):
        setattr(records[0], "eligible", not records[0].eligible)


def test_policy_audit_settings_are_deeply_immutable(env):
    audit_records = get_policy_audit(CIRCLE)

    assert audit_records

    with pytest.raises((TypeError, AttributeError)):
        audit_records[0].new_settings["corroboration"]["required_count"] = 99


def test_policy_audit_preserves_old_and_new_settings(env):
    new_settings = default_policy(CIRCLE, 2)

    with env.transaction() as connection:
        save_policy_snapshot(
            connection,
            new_settings,
            T0 + timedelta(minutes=1),
            changed_by=mid("alex"),
        )

    records = get_policy_audit(CIRCLE)

    assert len(records) == 2

    assert records[1].previous_settings is not None
    assert records[1].new_settings is not None

    assert (
        records[1].previous_settings["corroboration"]["required_count"]
        == 2
    )

    assert (
        records[1].new_settings["corroboration"]["required_count"]
        == 2
    )