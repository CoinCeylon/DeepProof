from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import uuid
import pytest

from typing import Any, cast

from policy.models.proof import (
    ProofContextBinding,
    proof_digest,
)

from policy.models.policy_models import (
    Action,
    CorroborationResponse,
    Decision,
    EligibilityResult,
    EvaluationStage,
    InconsistentRecord,
    MemberRecord,
    MembershipStatus,
    Permission,
    PolicyDecisionRecord,
    Reason,
    RequestContext,
    Role,
    StoredProofRecord,
    TransactionOutcome,
    _is_submission_id,
    validate_action_outcome,
)

from policy.models.proof import ProofVerificationResult

UTC = timezone.utc
T0 = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)

HASH = "ab" * 32
COMMITMENT = "cd" * 32


from datetime import datetime, timedelta


def require_received_at(result) -> datetime:
    received_at = result.received_at
    assert received_at is not None
    return received_at


def require_verification(result) -> ProofVerificationResult:
    verification = result.verification
    assert verification is not None
    return verification


def make_member(**overrides):
    values = {
        "member_id": "member_1",
        "circle_id": "circle_1",
        "user_id": "user_1",
        "status": MembershipStatus.ACTIVE,
        "roles": frozenset({Role.CORROBORATOR}),
        "permissions": frozenset({Permission.CORROBORATE_REQUEST}),
    }
    values.update(overrides)
    return MemberRecord(**values)


def make_request(**overrides):
    values = {
        "request_id": "request_1",
        "circle_id": "circle_1",
        "requester_id": "requester_1",
        "expected_sender_id": "sender_1",
        "request_hash": HASH,
        "policy_version": 1,
        "challenge_id": "challenge_1",
        "challenge_commitment": COMMITMENT,
        "created_at": T0,
        "expires_at": T0 + timedelta(minutes=10),
        "request_status": "delivered",
        "challenge_state": "issued",
        "accepted_corroborator_ids": frozenset(),
        "sender_decision_accepted": False,
    }
    values.update(overrides)
    return RequestContext(**values)


def test_member_record_accepts_valid_active_member():
    member = make_member()

    assert member.member_id == "member_1"
    assert member.status == MembershipStatus.ACTIVE
    assert Role.CORROBORATOR in member.roles
    assert Permission.CORROBORATE_REQUEST in member.permissions


def test_member_record_is_immutable():
    member = make_member()

    with pytest.raises((FrozenInstanceError, AttributeError)):
        setattr(member, "member_id", "changed")


@pytest.mark.parametrize(
    "field,value",
    [
        ("member_id", ""),
        ("circle_id", ""),
        ("user_id", ""),
        ("member_id", None),
    ],
)
def test_member_record_rejects_missing_identifiers(field, value):
    with pytest.raises((ValueError, TypeError)):
        make_member(**{field: value})


@pytest.mark.parametrize(
    "status",
    [
        "UNKNOWN",
        "",
        None,
    ],
)
def test_member_record_rejects_invalid_status(status):
    with pytest.raises((ValueError, TypeError)):
        make_member(status=status)


def test_member_record_rejects_unknown_role():
    with pytest.raises((ValueError, TypeError)):
        make_member(roles=frozenset({"SUPER_ADMIN"}))


def test_member_record_rejects_unknown_permission():
    with pytest.raises((ValueError, TypeError)):
        make_member(permissions=frozenset({"BYPASS_POLICY"}))


def test_member_record_rejects_mutable_roles_and_permissions():
    with pytest.raises((ValueError, TypeError)):
        make_member(roles={Role.CORROBORATOR})

    with pytest.raises((ValueError, TypeError)):
        make_member(permissions={Permission.CORROBORATE_REQUEST})


def test_request_context_accepts_valid_request():
    request = make_request()

    assert request.request_id == "request_1"
    assert request.policy_version == 1
    assert request.expires_at > request.created_at


def test_request_context_is_immutable():
    request = make_request()

    with pytest.raises((FrozenInstanceError, AttributeError)):
        setattr(request, "request_id", "changed")


@pytest.mark.parametrize(
    "field,value",
    [
        ("request_id", ""),
        ("circle_id", ""),
        ("requester_id", ""),
        ("expected_sender_id", ""),
        ("challenge_id", ""),
    ],
)
def test_request_context_rejects_empty_identifiers(field, value):
    with pytest.raises(InconsistentRecord):
        make_request(**{field: value})


@pytest.mark.parametrize(
    "field,value",
    [
        ("request_hash", "A" * 64),
        ("request_hash", "a" * 63),
        ("challenge_commitment", "C" * 64),
        ("challenge_commitment", "c" * 63),
    ],
)
def test_request_context_rejects_invalid_hashes(field, value):
    with pytest.raises(InconsistentRecord):
        make_request(**{field: value})


@pytest.mark.parametrize("version", [0, True, 1.0, "1"])
def test_request_context_rejects_invalid_policy_version(version):
    with pytest.raises(InconsistentRecord):
        make_request(policy_version=version)


def test_request_context_rejects_expiry_before_creation():
    with pytest.raises(InconsistentRecord):
        make_request(expires_at=T0 - timedelta(seconds=1))


def test_request_context_rejects_equal_creation_and_expiry():
    with pytest.raises(InconsistentRecord):
        make_request(expires_at=T0)


@pytest.mark.parametrize(
    "field",
    ["created_at", "expires_at"],
)
def test_request_context_rejects_naive_timestamps(field):
    with pytest.raises(InconsistentRecord):
        make_request(**{field: datetime(2026, 11, 28, 12, 0)})


def test_request_context_rejects_early_request_before_creation():
    with pytest.raises(InconsistentRecord):
        make_request(
            early_corroboration_requested_at=T0 - timedelta(seconds=1)
        )


def test_request_context_rejects_early_request_after_expiry():
    with pytest.raises(InconsistentRecord):
        make_request(
            early_corroboration_requested_at=T0 + timedelta(minutes=11)
        )


def test_request_context_accepts_early_request_within_lifetime():
    request = make_request(
        early_corroboration_requested_at=T0 + timedelta(minutes=2)
    )

    assert request.early_corroboration_requested_at == (
        T0 + timedelta(minutes=2)
    )


def test_request_context_freezes_accepted_corroborator_ids():
    request = make_request(
        accepted_corroborator_ids=frozenset({"member_1", "member_2"})
    )

    assert isinstance(request.accepted_corroborator_ids, frozenset)
    assert len(request.accepted_corroborator_ids) == 2


@pytest.mark.parametrize(
    "status",
    ["unknown", "", None],
)
def test_request_context_rejects_invalid_request_status(status):
    with pytest.raises(InconsistentRecord):
        make_request(request_status=status)


@pytest.mark.parametrize(
    "state",
    ["unknown", "", None],
)
def test_request_context_rejects_invalid_challenge_state(state):
    with pytest.raises(InconsistentRecord):
        make_request(challenge_state=state)


def test_request_context_rejects_unpaired_cancelled_lifecycle():
    with pytest.raises(InconsistentRecord):
        make_request(
            request_status="cancelled",
            challenge_state="issued",
        )


def test_request_context_accepts_paired_cancelled_lifecycle():
    request = make_request(
        request_status="cancelled",
        challenge_state="cancelled",
    )

    assert request.request_status == "cancelled"
    assert request.challenge_state == "cancelled"


def test_action_all_contains_supported_actions():
    assert Action.SELECT_EXPECTED_SENDER in Action.ALL
    assert Action.DIRECT_SENDER_RESPONSE in Action.ALL
    assert Action.CORROBORATE in Action.ALL
    assert Action.CANCEL_REQUEST in Action.ALL


def test_evaluation_stage_constants_are_available():
    assert EvaluationStage.PRELIMINARY
    assert EvaluationStage.TRANSACTIONAL
    assert EvaluationStage.ALL


def test_transaction_outcome_constants_are_available():
    assert TransactionOutcome.NOT_APPLICABLE
    assert TransactionOutcome.COMMITTED
    assert TransactionOutcome.ROLLED_BACK
    assert TransactionOutcome.ALL

SUB = "sub_00000000-0000-4000-8000-000000000001"


@pytest.mark.parametrize("bad", [
    None, "", "sub_", "sub_123", 5,
    "req_" + str(uuid.uuid4()),
    "sub_" + str(uuid.uuid4()).upper(),
])
def test_submission_id_rejects_bad_formats(bad):
    assert not _is_submission_id(bad)


def test_submission_id_accepts_valid_format():
    assert _is_submission_id(SUB)
    assert _is_submission_id("sub_" + str(uuid.uuid4()))


@pytest.mark.parametrize("action,decision,response", [
    (Action.CORROBORATE, None, None),
    (Action.CORROBORATE, "CONFIRMED", "SUPPORTS_REQUEST"),
    (Action.DIRECT_SENDER_RESPONSE, None, None),
    (Action.DIRECT_SENDER_RESPONSE, "CONFIRMED", "SUPPORTS_REQUEST"),
    (Action.CANCEL_REQUEST, "CONFIRMED", None),
    (Action.CANCEL_REQUEST, None, "RAISES_CONCERN"),
    (Action.SELECT_EXPECTED_SENDER, "REJECTED", None),
    (Action.CORROBORATE, None, "MAYBE"),
    (Action.DIRECT_SENDER_RESPONSE, "MAYBE", None),
    (None, "CONFIRMED", None),
    ("UNKNOWN", None, None),
])
def test_required_outcome_rules_reject_bad_combinations(action, decision, response):
    with pytest.raises(ValueError):
        validate_action_outcome(action, decision, response, required=True)


def test_outcome_rules_accept_valid_combinations():
    validate_action_outcome(Action.CORROBORATE, None, "SUPPORTS_REQUEST", required=True)
    validate_action_outcome(Action.CORROBORATE, None, "RAISES_CONCERN", required=True)
    validate_action_outcome(Action.DIRECT_SENDER_RESPONSE, "REJECTED", None, required=True)
    validate_action_outcome(Action.CANCEL_REQUEST, None, None, required=True)
    validate_action_outcome(Action.CORROBORATE, None, None, required=False)


def _binding(**o):
    v = dict(
        circle_id="circle_1",
        action="CORROBORATE",
        request_id="req_1",
        request_hash=HASH,
        member_id="member_1",
        device_id="device_1",
        challenge_id="ch_1",
        challenge_commitment=COMMITMENT,
        policy_version=1,
        response="SUPPORTS_REQUEST",
    )
    v.update(o)
    return ProofContextBinding(**cast(Any, v))


def _stored(**o):
    v = dict(
        submission_id=SUB,
        proof_ref="ref_1",
        received_at=T0,
        proof="proof",
        proof_digest=proof_digest("proof"),
        verification_status="VERIFIED",
        verification_mode="REAL_MIDNIGHT",
        verified_at=T0,
        context_binding=_binding(),
    )
    v.update(o)
    return StoredProofRecord(**cast(Any, v))


def test_stored_proof_record_accepts_valid_values():
    assert _stored().proof_ref == "ref_1"


@pytest.mark.parametrize("bad", [
    dict(proof_digest=proof_digest("different")),
    dict(verification_status="REJECTED"),
    dict(submission_id="bad"),
    dict(proof_ref=" "),
    dict(received_at=datetime(2026, 11, 28, 12, 0)),
    dict(verified_at=T0 - timedelta(seconds=1)),
    dict(context_binding=None),
])
def test_stored_proof_record_rejects_bad_values(bad):
    with pytest.raises(ValueError):
        _stored(**bad)


def _decision(**o):
    v = dict(
        policy_decision_id="decision_1",
        request_id="req_1",
        circle_id="circle_1",
        member_id="member_1",
        device_id="device_1",
        action=Action.CORROBORATE,
        eligible=True,
        reason_code=Reason.ELIGIBLE_CORROBORATOR,
        policy_version=1,
        evaluated_at=T0,
        received_at=T0,
        accepted_at=T0,
        proof_status="VERIFIED",
        verification_mode="REAL_MIDNIGHT",
        proof_ref="ref_1",
        proof_digest=proof_digest("p"),
        request_hash=HASH,
        submission_id=SUB,
        response="SUPPORTS_REQUEST",
    )
    v.update(o)
    return PolicyDecisionRecord(**cast(Any, v))


NO_PROOF = dict(proof_status=None, verification_mode=None, proof_ref=None,
                proof_digest=None, response=None)


def test_decision_record_valid_for_each_action():
    assert _decision().proof_ref == "ref_1"
    assert _decision(action=Action.DIRECT_SENDER_RESPONSE,
                     reason_code=Reason.ELIGIBLE_SENDER,
                     decision="CONFIRMED", **NO_PROOF).decision == "CONFIRMED"
    assert _decision(action=Action.CANCEL_REQUEST,
                     reason_code=Reason.ELIGIBLE_CANCELLATION, **NO_PROOF)


@pytest.mark.parametrize("bad", [
    dict(action=Action.SELECT_EXPECTED_SENDER),
    dict(eligible=False),
    dict(reason_code=Reason.ELIGIBLE_SENDER),
    dict(proof_ref=None),
    dict(proof_status="UNAVAILABLE"),
    dict(request_hash="xyz"),
    dict(accepted_at=datetime(2026, 11, 28, 12, 0)),
    dict(submission_id="bad"),
    dict(policy_version=0),
    dict(action=Action.DIRECT_SENDER_RESPONSE,
         reason_code=Reason.ELIGIBLE_SENDER, decision="CONFIRMED",
         response=None, proof_ref="ref_1"),
    dict(action=Action.CANCEL_REQUEST,
         reason_code=Reason.ELIGIBLE_CANCELLATION, response=None,
         proof_status="VERIFIED"),
])
def test_decision_record_rejects_bad_values(bad):
    with pytest.raises(ValueError):
        _decision(**bad)


def test_eligibility_result_rules():
    with pytest.raises(ValueError):
        EligibilityResult(eligible=True, reason_code="X", policy_version=1,
                          action=Action.CORROBORATE)  # no submission_id
    with pytest.raises(ValueError):
        EligibilityResult(eligible=cast(Any, "yes"), reason_code="X", policy_version=1)
    with pytest.raises(ValueError):
        EligibilityResult(eligible=False, reason_code="X", policy_version=1,
                          stage="LATER")
    refused = EligibilityResult(eligible=False, reason_code=Reason.REQUEST_CANCELLED,
                                policy_version=1)
    assert "cancelled" in refused.user_message.lower()
    unknown = EligibilityResult(eligible=False, reason_code="NEW_CODE", policy_version=1)
    assert unknown.user_message