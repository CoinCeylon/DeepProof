from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from person5.models.policy_models import (
    Action,
    EvaluationStage,
    InconsistentRecord,
    MemberRecord,
    MembershipStatus,
    Permission,
    RequestContext,
    Role,
    TransactionOutcome,
)


UTC = timezone.utc
T0 = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)

HASH = "ab" * 32
COMMITMENT = "cd" * 32


def require_received_at(result):
    received_at = result.received_at
    assert received_at is not None
    return received_at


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