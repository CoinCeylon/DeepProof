"""
DeepProof - Cancellation Lifecycle Service Tests

Owner: Person 2
"""

import sqlite3

from dataclasses import replace

import pytest

from request_management.app.services import cancellation_service
from request_management.app.services.cancellation_service import evaluate_cancellation_eligibility

from request_management.app.services.evidence_compatibility_service import (
    EvidenceCompatibilityError,
)

from request_management.app.services.cancellation_dependencies import (
    CancellationDependencies,
    CancellationEligibility,
)

from request_management.app.services.request_creation_dependencies import (
    CreationMembership,
)

from request_management.app.services.request_lifecycle_service import (
    LifecycleForbiddenError,
    LifecycleDependencyError,
    LifecycleIntegrityError,
    LifecycleNotFoundError,
)

from request_management.app.services.cancellation_service import (
    validate_cancellation_identity,
    validate_cancellation_requester,
    validate_cancellation_membership,
    load_cancellation_context,
)

from request_management.app.services.request_lifecycle_service import (
    LifecycleConflictError,
)

from request_management.app.services.cancellation_service import (
    validate_cancellation_lifecycle,
)

from request_management.app.services.cancellation_service import (
    validate_cancellation_finalisation,
    capture_cancellation_timestamp,
)



from datetime import datetime, timezone
from request_management.app.services.submission_service import SubmissionContext

SUBMISSION = SubmissionContext(
    submission_id="sub_550e8400-e29b-41d4-a716-446655440000",
    received_at=datetime(2026, 11, 23, 12, 1, tzinfo=timezone.utc),
)
ACCEPTED_AT = datetime(2026, 11, 23, 12, 3, tzinfo=timezone.utc)


def make_eligibility(eligible, reason_code, policy_version, evaluation_id):
    return CancellationEligibility(
        eligible=eligible,
        reason_code=reason_code,
        policy_version=policy_version,
        evaluation_id=evaluation_id,
        submission_id=SUBMISSION.submission_id,
        received_at=SUBMISSION.received_at,
        action="CANCEL_REQUEST",
        request_id="req_550e8400-e29b-41d4-a716-446655440000",
        circle_id="circle_perera",
        member_id="member_alex",
        requester_id="alex",
        expected_sender_id="mum",
        device_id="device_alex",
        stage="TRANSACTIONAL" if eligible else "PRELIMINARY",
        authoritative_result=object(),
    )


def unexpected_policy_call(**kwargs):
    pytest.fail("Unexpected policy dependency invocation")

# --------------------------------------------------
# 1. Fixtures
# --------------------------------------------------

@pytest.fixture
def connection():

    conn = sqlite3.connect(":memory:")

    conn.execute("PRAGMA foreign_keys = ON")

    conn.execute("BEGIN IMMEDIATE")

    try:

        yield conn

    finally:

        conn.rollback()

        conn.close()


@pytest.fixture
def request_record():

    return {
        "requestId": (
            "req_550e8400-e29b-41d4-a716-446655440000"
        ),
        "requestHash": "a" * 64,
        "circleId": "circle_perera",
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "policyVersion": 1,
        "status": "delivered",
        "createdAt": "2026-11-23T12:00:00Z",
        "earlyCorroborationRequestedAt": None,
    }


@pytest.fixture
def challenge_record(request_record):

    return {
        "challengeId": (
            "ch_550e8400-e29b-41d4-a716-446655440000"
        ),
        "requestId": request_record["requestId"],
        "requestHash": request_record["requestHash"],
        "requesterId": request_record["requesterId"],
        "expectedSenderId": request_record[
            "expectedSenderId"
        ],
        "challengeCommitment": "b" * 64,
        "issuedAt": "2026-11-23T12:00:00Z",
        "expiresAt": "2026-11-23T12:10:00Z",
        "state": "issued",
    }


@pytest.fixture
def membership():

    return CreationMembership(
        member_id="member_alex",
        user_id="alex",
        circle_id="circle_perera",
        active=True,
    )


@pytest.fixture
def dependencies(membership):

    return CancellationDependencies(
        connection_factory=lambda: sqlite3.connect(
            ":memory:"
        ),
        membership_lookup=lambda **kwargs: membership,
        eligibility_lookup=lambda **kwargs: (
            make_eligibility(
                eligible=True,
                reason_code="ELIGIBLE_CANCELLATION",
                policy_version=1,
                evaluation_id="evaluation_001",
            )
        ),
        policy_acceptance=lambda **kwargs: (
            "policy_decision_001"
        ),
        finalisation_lookup=lambda **kwargs: None,
        refusal_audit=unexpected_policy_call,
        idempotency_check=unexpected_policy_call,
        accepted_policy_lookup=lambda **kwargs: None,
    )

# --------------------------------------------------
# 2. Authenticated identity validation
# --------------------------------------------------

def test_valid_cancellation_identity():

    assert validate_cancellation_identity(
        authenticated_requester_id="alex",
        authenticated_device_id="device_alex",
    ) is None


@pytest.mark.parametrize(
    "invalid_identity",
    [None, "", "   ", 123, True, [], {}],
)
def test_invalid_authenticated_requester(
    invalid_identity,
):

    with pytest.raises(
        LifecycleForbiddenError,
        match="Authenticated requester is required",
    ):

        validate_cancellation_identity(
            authenticated_requester_id=invalid_identity,
            authenticated_device_id="device_alex",
        )


@pytest.mark.parametrize(
    "invalid_device",
    [None, "", "   ", 123, True, [], {}],
)
def test_invalid_authenticated_device(
    invalid_device,
):

    with pytest.raises(
        LifecycleForbiddenError,
        match="Authenticated device is required",
    ):

        validate_cancellation_identity(
            authenticated_requester_id="alex",
            authenticated_device_id=invalid_device,
        )

# --------------------------------------------------
# 3. Original requester validation
# --------------------------------------------------

def test_original_requester_accepted(
    request_record,
):

    assert validate_cancellation_requester(
        request=request_record,
        authenticated_requester_id="alex",
    ) is None


@pytest.mark.parametrize(
    "user_id",
    [
        "mum",
        "another_member",
        "unknown_user",
        "ALEX",
        "alex ",
    ],
)
def test_non_original_requester_refused(
    request_record,
    user_id,
):

    with pytest.raises(
        LifecycleForbiddenError,
        match="Only the original requester",
    ):

        validate_cancellation_requester(
            request=request_record,
            authenticated_requester_id=user_id,
        )

# --------------------------------------------------
# 4. Authoritative membership validation
# --------------------------------------------------

def test_valid_cancellation_membership(
    request_record,
    dependencies,
    connection,
    membership,
):

    result = validate_cancellation_membership(
        request=request_record,
        authenticated_requester_id="alex",
        dependencies=dependencies,
        connection=connection,
    )

    assert result == membership

    assert connection.in_transaction is True


def test_cancellation_membership_requires_transaction(
    request_record,
    dependencies,
    connection,
):

    connection.rollback()

    with pytest.raises(
        RuntimeError,
        match="active caller-managed transaction",
    ):

        validate_cancellation_membership(
            request=request_record,
            authenticated_requester_id="alex",
            dependencies=dependencies,
            connection=connection,
        )


def test_cancellation_membership_missing(
    request_record,
    dependencies,
    connection,
):

    modified = replace(
        dependencies,
        membership_lookup=lambda **kwargs: None,
    )

    with pytest.raises(
        LifecycleForbiddenError,
        match="Requester is not a circle member",
    ):

        validate_cancellation_membership(
            request=request_record,
            authenticated_requester_id="alex",
            dependencies=modified,
            connection=connection,
        )


def test_cancellation_membership_inactive(
    request_record,
    dependencies,
    connection,
    membership,
):

    inactive = replace(
        membership,
        active=False,
    )

    modified = replace(
        dependencies,
        membership_lookup=lambda **kwargs: inactive,
    )

    with pytest.raises(
        LifecycleForbiddenError,
        match="Requester membership is not active",
    ):

        validate_cancellation_membership(
            request=request_record,
            authenticated_requester_id="alex",
            dependencies=modified,
            connection=connection,
        )


@pytest.mark.parametrize(
    "invalid_result",
    [{}, [], True, 123, "member_alex"],
)
def test_invalid_membership_result(
    request_record,
    dependencies,
    connection,
    invalid_result,
):

    modified = replace(
        dependencies,
        membership_lookup=lambda **kwargs: invalid_result,
    )

    with pytest.raises(
        LifecycleDependencyError,
        match="Invalid authoritative membership result",
    ):

        validate_cancellation_membership(
            request=request_record,
            authenticated_requester_id="alex",
            dependencies=modified,
            connection=connection,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("user_id", "mum"),
        ("circle_id", "another_circle"),
    ],
)
def test_cancellation_membership_binding_mismatch(
    request_record,
    dependencies,
    connection,
    membership,
    field,
    value,
):

    invalid = replace(
        membership,
        **{field: value},
    )

    modified = replace(
        dependencies,
        membership_lookup=lambda **kwargs: invalid,
    )

    with pytest.raises(
        LifecycleIntegrityError,
        match="Authoritative membership binding mismatch",
    ):

        validate_cancellation_membership(
            request=request_record,
            authenticated_requester_id="alex",
            dependencies=modified,
            connection=connection,
        )


@pytest.mark.parametrize(
    "member_id",
    [None, "", "   ", 123, True],
)
def test_invalid_cancellation_member_id(
    request_record,
    dependencies,
    connection,
    membership,
    member_id,
):

    invalid = replace(
        membership,
        member_id=member_id,
    )

    modified = replace(
        dependencies,
        membership_lookup=lambda **kwargs: invalid,
    )

    with pytest.raises(
        LifecycleDependencyError,
        match="Invalid authoritative member ID",
    ):

        validate_cancellation_membership(
            request=request_record,
            authenticated_requester_id="alex",
            dependencies=modified,
            connection=connection,
        )


@pytest.mark.parametrize(
    "active",
    [None, 0, 1, "True", "False"],
)
def test_invalid_membership_active_state(
    request_record,
    dependencies,
    connection,
    membership,
    active,
):

    invalid = replace(
        membership,
        active=active,
    )

    modified = replace(
        dependencies,
        membership_lookup=lambda **kwargs: invalid,
    )

    with pytest.raises(
        LifecycleDependencyError,
        match="Membership active state must be boolean",
    ):

        validate_cancellation_membership(
            request=request_record,
            authenticated_requester_id="alex",
            dependencies=modified,
            connection=connection,
        )

# --------------------------------------------------
# 5. Membership dependency handover
# --------------------------------------------------

def test_membership_lookup_receives_authoritative_context(
    request_record,
    dependencies,
    connection,
    membership,
):

    calls = []

    def tracked_lookup(**kwargs):

        calls.append(kwargs)

        return membership

    modified = replace(
        dependencies,
        membership_lookup=tracked_lookup,
    )

    validate_cancellation_membership(
        request=request_record,
        authenticated_requester_id="alex",
        dependencies=modified,
        connection=connection,
    )

    assert calls == [{
        "circle_id": "circle_perera",
        "user_id": "alex",
        "connection": connection,
    }]


def test_unauthorised_requester_skips_membership_lookup(
    request_record,
    dependencies,
    connection,
):

    def unexpected_lookup(**kwargs):

        pytest.fail(
            "Membership lookup must not be called."
        )

    modified = replace(
        dependencies,
        membership_lookup=unexpected_lookup,
    )

    with pytest.raises(LifecycleForbiddenError):

        validate_cancellation_membership(
            request=request_record,
            authenticated_requester_id="mum",
            dependencies=modified,
            connection=connection,
        )


def test_membership_dependency_failure_propagates(
    request_record,
    dependencies,
    connection,
):

    def unavailable_lookup(**kwargs):

        raise sqlite3.OperationalError(
            "Membership database unavailable"
        )

    modified = replace(
        dependencies,
        membership_lookup=unavailable_lookup,
    )

    with pytest.raises(
        sqlite3.OperationalError,
        match="Membership database unavailable",
    ):

        validate_cancellation_membership(
            request=request_record,
            authenticated_requester_id="alex",
            dependencies=modified,
            connection=connection,
        )

    assert connection.in_transaction is True

# --------------------------------------------------
# 6. Authoritative cancellation context
# --------------------------------------------------

def test_load_valid_cancellation_context(
    request_record,
    challenge_record,
    dependencies,
    connection,
    membership,
    monkeypatch,
):

    def tracked_context(request_id, *, connection):

        assert request_id == request_record["requestId"]

        assert connection.in_transaction is True

        return request_record, challenge_record

    monkeypatch.setattr(
        cancellation_service,
        "load_lifecycle_context",
        tracked_context,
    )

    result = load_cancellation_context(
        request_id=request_record["requestId"],
        authenticated_requester_id="alex",
        authenticated_device_id="device_alex",
        dependencies=dependencies,
        connection=connection,
    )

    assert result == (
        request_record,
        challenge_record,
        membership,
    )

    assert connection.in_transaction is True


def test_cancellation_context_requires_transaction(
    request_record,
    dependencies,
    connection,
):

    connection.rollback()

    with pytest.raises(RuntimeError):

        load_cancellation_context(
            request_id=request_record["requestId"],
            authenticated_requester_id="alex",
            authenticated_device_id="device_alex",
            dependencies=dependencies,
            connection=connection,
        )


@pytest.mark.parametrize(
    "requester_id,device_id",
    [
        ("", "device_alex"),
        ("alex", ""),
    ],
)
def test_invalid_identity_skips_context_lookup(
    request_record,
    dependencies,
    connection,
    monkeypatch,
    requester_id,
    device_id,
):

    def unexpected_lookup(*args, **kwargs):

        pytest.fail(
            "Lifecycle lookup must not be called."
        )

    monkeypatch.setattr(
        cancellation_service,
        "load_lifecycle_context",
        unexpected_lookup,
    )

    with pytest.raises(LifecycleForbiddenError):

        load_cancellation_context(
            request_id=request_record["requestId"],
            authenticated_requester_id=requester_id,
            authenticated_device_id=device_id,
            dependencies=dependencies,
            connection=connection,
        )


@pytest.mark.parametrize(
    "error_type",
    [
        LifecycleNotFoundError,
        LifecycleIntegrityError,
        sqlite3.OperationalError,
    ],
)
def test_cancellation_context_lookup_failure(
    request_record,
    dependencies,
    connection,
    monkeypatch,
    error_type,
):

    def failed_lookup(*args, **kwargs):

        raise error_type(
            "Simulated lifecycle lookup failure"
        )

    monkeypatch.setattr(
        cancellation_service,
        "load_lifecycle_context",
        failed_lookup,
    )

    with pytest.raises(
        error_type,
        match="Simulated lifecycle lookup failure",
    ):

        load_cancellation_context(
            request_id=request_record["requestId"],
            authenticated_requester_id="alex",
            authenticated_device_id="device_alex",
            dependencies=dependencies,
            connection=connection,
        )


def test_cancellation_context_refuses_wrong_requester(
    request_record,
    challenge_record,
    dependencies,
    connection,
    monkeypatch,
):

    monkeypatch.setattr(
        cancellation_service,
        "load_lifecycle_context",
        lambda *args, **kwargs: (
            request_record,
            challenge_record,
        ),
    )

    with pytest.raises(
        LifecycleForbiddenError,
        match="Only the original requester",
    ):

        load_cancellation_context(
            request_id=request_record["requestId"],
            authenticated_requester_id="mum",
            authenticated_device_id="device_mum",
            dependencies=dependencies,
            connection=connection,
        )


# --------------------------------------------------
# 7. Accepted direct decision validation
# --------------------------------------------------

def test_active_request_without_direct_decision(
    request_record,
    challenge_record,
    connection,
    monkeypatch,
):

    monkeypatch.setattr(
        cancellation_service,
        "has_accepted_direct_decision",
        lambda *args, **kwargs: False,
    )

    assert validate_cancellation_lifecycle(
        request=request_record,
        challenge=challenge_record,
        connection=connection,
    ) is None

    assert connection.in_transaction is True


@pytest.mark.parametrize(
    "request_status",
    ["confirmed", "rejected"],
)
def test_accepted_direct_decision_blocks_cancellation(
    request_record,
    challenge_record,
    connection,
    monkeypatch,
    request_status,
):

    request_record["status"] = request_status

    challenge_record["state"] = "used"

    monkeypatch.setattr(
        cancellation_service,
        "has_accepted_direct_decision",
        lambda *args, **kwargs: True,
    )

    with pytest.raises(
        LifecycleConflictError,
        match="An accepted direct decision already exists",
    ):

        validate_cancellation_lifecycle(
            request=request_record,
            challenge=challenge_record,
            connection=connection,
        )


@pytest.mark.parametrize(
    "request_status,challenge_state",
    [
        ("created", "issued"),
        ("expired", "expired"),
        ("cancelled", "cancelled"),
    ],
)
def test_inactive_request_blocks_new_cancellation(
    request_record,
    challenge_record,
    connection,
    monkeypatch,
    request_status,
    challenge_state,
):

    request_record["status"] = request_status

    challenge_record["state"] = challenge_state

    monkeypatch.setattr(
        cancellation_service,
        "has_accepted_direct_decision",
        lambda *args, **kwargs: False,
    )

    with pytest.raises(
        LifecycleConflictError,
        match="Request is no longer active",
    ):

        validate_cancellation_lifecycle(
            request=request_record,
            challenge=challenge_record,
            connection=connection,
        )


@pytest.mark.parametrize(
    "request_status,challenge_state,accepted",
    [
        ("delivered", "used", False),
        ("delivered", "expired", False),
        ("delivered", "cancelled", False),
        ("confirmed", "issued", True),
        ("rejected", "issued", True),
        ("expired", "issued", False),
        ("cancelled", "issued", False),
        ("delivered", "issued", True),
        ("confirmed", "used", False),
        ("rejected", "used", False),
        ("cancelled", "cancelled", True),
    ],
)
def test_inconsistent_lifecycle_blocks_cancellation(
    request_record,
    challenge_record,
    connection,
    monkeypatch,
    request_status,
    challenge_state,
    accepted,
):

    request_record["status"] = request_status

    challenge_record["state"] = challenge_state

    monkeypatch.setattr(
        cancellation_service,
        "has_accepted_direct_decision",
        lambda *args, **kwargs: accepted,
    )

    with pytest.raises(LifecycleIntegrityError):

        validate_cancellation_lifecycle(
            request=request_record,
            challenge=challenge_record,
            connection=connection,
        )


@pytest.mark.parametrize(
    "invalid_accepted",
    [None, 0, 1, "", "True", "False", [], {}],
)
def test_invalid_direct_decision_state_blocks_cancellation(
    request_record,
    challenge_record,
    connection,
    monkeypatch,
    invalid_accepted,
):

    monkeypatch.setattr(
        cancellation_service,
        "has_accepted_direct_decision",
        lambda *args, **kwargs: invalid_accepted,
    )

    with pytest.raises(
        LifecycleDependencyError,
        match="Accepted decision state must be boolean",
    ):

        validate_cancellation_lifecycle(
            request=request_record,
            challenge=challenge_record,
            connection=connection,
        )

# --------------------------------------------------
# 8. Direct decision dependency and transaction
# --------------------------------------------------

def test_direct_decision_lookup_receives_same_connection(
    request_record,
    challenge_record,
    connection,
    monkeypatch,
):

    calls = []

    def tracked_lookup(request_id, *, connection):

        calls.append(
            (request_id, connection)
        )

        assert connection.in_transaction is True

        return False

    monkeypatch.setattr(
        cancellation_service,
        "has_accepted_direct_decision",
        tracked_lookup,
    )

    validate_cancellation_lifecycle(
        request=request_record,
        challenge=challenge_record,
        connection=connection,
    )

    assert calls == [
        (
            request_record["requestId"],
            connection,
        )
    ]


def test_direct_decision_check_requires_transaction(
    request_record,
    challenge_record,
    connection,
    monkeypatch,
):

    connection.rollback()

    def unexpected_lookup(*args, **kwargs):

        pytest.fail(
            "Direct decision lookup must not be called."
        )

    monkeypatch.setattr(
        cancellation_service,
        "has_accepted_direct_decision",
        unexpected_lookup,
    )

    with pytest.raises(
        RuntimeError,
        match="active caller-managed transaction",
    ):

        validate_cancellation_lifecycle(
            request=request_record,
            challenge=challenge_record,
            connection=connection,
        )


@pytest.mark.parametrize(
    "error_type",
    [
        LifecycleDependencyError,
        LifecycleIntegrityError,
        sqlite3.OperationalError,
    ],
)
def test_direct_decision_dependency_failure_propagates(
    request_record,
    challenge_record,
    connection,
    monkeypatch,
    error_type,
):

    def failed_lookup(*args, **kwargs):

        raise error_type(
            "Authoritative direct decision lookup failed"
        )

    monkeypatch.setattr(
        cancellation_service,
        "has_accepted_direct_decision",
        failed_lookup,
    )

    with pytest.raises(
        error_type,
        match="Authoritative direct decision lookup failed",
    ):

        validate_cancellation_lifecycle(
            request=request_record,
            challenge=challenge_record,
            connection=connection,
        )

    assert connection.in_transaction is True


def test_lifecycle_validation_does_not_mutate_records(
    request_record,
    challenge_record,
    connection,
    monkeypatch,
):

    original_request = request_record.copy()

    original_challenge = challenge_record.copy()

    original_changes = connection.total_changes

    monkeypatch.setattr(
        cancellation_service,
        "has_accepted_direct_decision",
        lambda *args, **kwargs: False,
    )

    validate_cancellation_lifecycle(
        request=request_record,
        challenge=challenge_record,
        connection=connection,
    )

    assert request_record == original_request

    assert challenge_record == original_challenge

    assert connection.total_changes == original_changes

    assert connection.in_transaction is True

    assert connection.execute(
        "SELECT 1"
    ).fetchone() == (1,)



# --------------------------------------------------
# 9. Authoritative finalisation validation
# --------------------------------------------------

@pytest.fixture
def finalisation_record(request_record):

    return {
        "requestId": request_record["requestId"],
        "requestHash": request_record["requestHash"],
        "outcome": "DIRECTLY_AUTHORISED",
        "reasonCode": "SENDER_CONFIRMED",
        "policyVersion": request_record["policyVersion"],
        "isFinal": True,
        "finalisedAt": "2026-11-23T12:03:00Z",
    }


def test_no_finalisation_allows_cancellation_validation(
    request_record,
    dependencies,
    connection,
):

    assert validate_cancellation_finalisation(
        request=request_record,
        dependencies=dependencies,
        connection=connection,
    ) is None

    assert connection.in_transaction is True


@pytest.mark.parametrize(
    "outcome,reason_code",
    [
        (
            "DIRECTLY_AUTHORISED",
            "SENDER_CONFIRMED",
        ),
        (
            "REJECTED",
            "SENDER_REJECTED",
        ),
        (
            "CORROBORATED_NOT_AUTHORISED",
            "THRESHOLD_MET",
        ),
        (
            "UNVERIFIED",
            "CORROBORATION_CONFLICT",
        ),
        (
            "UNVERIFIED",
            "CORROBORATION_CONCERN",
        ),
        (
            "UNVERIFIED",
            "THRESHOLD_NOT_MET",
        ),
        (
            "UNVERIFIED",
            "NO_CORROBORATION",
        ),
    ],
)
def test_existing_finalisation_blocks_cancellation(
    request_record,
    finalisation_record,
    dependencies,
    connection,
    outcome,
    reason_code,
):

    finalisation_record["outcome"] = outcome

    finalisation_record["reasonCode"] = reason_code

    modified = replace(
        dependencies,
        finalisation_lookup=lambda **kwargs: (
            finalisation_record
        ),
    )

    with pytest.raises(
        LifecycleConflictError,
        match="Request has already been finalised",
    ):

        validate_cancellation_finalisation(
            request=request_record,
            dependencies=modified,
            connection=connection,
        )



# --------------------------------------------------
# 10. Finalisation integrity validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("requestHash", "c" * 64),
        ("policyVersion", 2),
    ],
)
def test_finalisation_binding_mismatch(
    request_record,
    finalisation_record,
    dependencies,
    connection,
    field,
    value,
):

    finalisation_record[field] = value

    modified = replace(
        dependencies,
        finalisation_lookup=lambda **kwargs: (
            finalisation_record
        ),
    )

    with pytest.raises(
        LifecycleIntegrityError,
        match="Authoritative finalisation binding mismatch",
    ):

        validate_cancellation_finalisation(
            request=request_record,
            dependencies=modified,
            connection=connection,
        )


@pytest.mark.parametrize(
    "invalid_record",
    [
        {},
        [],
        True,
        123,
        "",
        "invalid_finalisation",
    ],
)
def test_malformed_finalisation_is_not_treated_as_absent(
    request_record,
    dependencies,
    connection,
    invalid_record,
):

    modified = replace(
        dependencies,
        finalisation_lookup=lambda **kwargs: (
            invalid_record
        ),
    )

    with pytest.raises(EvidenceCompatibilityError):

        validate_cancellation_finalisation(
            request=request_record,
            dependencies=modified,
            connection=connection,
        )


@pytest.mark.parametrize(
    "missing_field",
    [
        "requestId",
        "requestHash",
        "outcome",
        "reasonCode",
        "policyVersion",
        "isFinal",
        "finalisedAt",
    ],
)
def test_incomplete_finalisation_blocks_cancellation(
    request_record,
    finalisation_record,
    dependencies,
    connection,
    missing_field,
):

    del finalisation_record[missing_field]

    modified = replace(
        dependencies,
        finalisation_lookup=lambda **kwargs: (
            finalisation_record
        ),
    )

    with pytest.raises(EvidenceCompatibilityError):

        validate_cancellation_finalisation(
            request=request_record,
            dependencies=modified,
            connection=connection,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        (
            "requestId",
            "req_550e8400-e29b-41d4-a716-446655440001",
        ),
        ("isFinal", False),
        ("isFinal", 1),
        ("isFinal", "True"),
        ("outcome", "CANCELLED"),
        ("reasonCode", "REQUEST_CANCELLED"),
        ("reasonCode", "SENDER_REJECTED"),
        ("requestHash", "invalid_hash"),
        ("policyVersion", True),
        ("finalisedAt", "invalid_timestamp"),
        ("finalisedAt", "2026-02-30T12:03:00Z"),
    ],
)
def test_invalid_finalisation_fields_block_cancellation(
    request_record,
    finalisation_record,
    dependencies,
    connection,
    field,
    value,
):

    finalisation_record[field] = value

    modified = replace(
        dependencies,
        finalisation_lookup=lambda **kwargs: (
            finalisation_record
        ),
    )

    with pytest.raises(EvidenceCompatibilityError):

        validate_cancellation_finalisation(
            request=request_record,
            dependencies=modified,
            connection=connection,
        )

# --------------------------------------------------
# 11. Finalisation dependency and transaction
# --------------------------------------------------

def test_finalisation_lookup_receives_same_connection(
    request_record,
    dependencies,
    connection,
):

    calls = []

    def tracked_lookup(**kwargs):

        calls.append(kwargs)

        assert kwargs["connection"].in_transaction

        return None

    modified = replace(
        dependencies,
        finalisation_lookup=tracked_lookup,
    )

    validate_cancellation_finalisation(
        request=request_record,
        dependencies=modified,
        connection=connection,
    )

    assert calls == [{
        "request_id": request_record["requestId"],
        "connection": connection,
    }]


def test_finalisation_check_requires_transaction(
    request_record,
    dependencies,
    connection,
):

    connection.rollback()

    def unexpected_lookup(**kwargs):

        pytest.fail(
            "Finalisation lookup must not be called."
        )

    modified = replace(
        dependencies,
        finalisation_lookup=unexpected_lookup,
    )

    with pytest.raises(
        RuntimeError,
        match="active caller-managed transaction",
    ):

        validate_cancellation_finalisation(
            request=request_record,
            dependencies=modified,
            connection=connection,
        )


@pytest.mark.parametrize(
    "error_type",
    [
        LifecycleDependencyError,
        LifecycleIntegrityError,
        sqlite3.OperationalError,
    ],
)
def test_finalisation_dependency_failure_propagates(
    request_record,
    dependencies,
    connection,
    error_type,
):

    def failed_lookup(**kwargs):

        raise error_type(
            "Authoritative finalisation lookup failed"
        )

    modified = replace(
        dependencies,
        finalisation_lookup=failed_lookup,
    )

    with pytest.raises(
        error_type,
        match="Authoritative finalisation lookup failed",
    ):

        validate_cancellation_finalisation(
            request=request_record,
            dependencies=modified,
            connection=connection,
        )

    assert connection.in_transaction is True


def test_finalisation_absence_check_does_not_mutate_request(
    request_record,
    dependencies,
    connection,
):

    original_request = request_record.copy()

    original_changes = connection.total_changes

    validate_cancellation_finalisation(
        request=request_record,
        dependencies=dependencies,
        connection=connection,
    )

    assert request_record == original_request

    assert connection.total_changes == original_changes

    assert connection.in_transaction is True


def test_finalisation_refusal_does_not_mutate_records(
    request_record,
    finalisation_record,
    dependencies,
    connection,
):

    original_request = request_record.copy()

    original_finalisation = finalisation_record.copy()

    original_changes = connection.total_changes

    modified = replace(
        dependencies,
        finalisation_lookup=lambda **kwargs: (
            finalisation_record
        ),
    )

    with pytest.raises(LifecycleConflictError):

        validate_cancellation_finalisation(
            request=request_record,
            dependencies=modified,
            connection=connection,
        )

    assert request_record == original_request

    assert finalisation_record == original_finalisation

    assert connection.total_changes == original_changes

    assert connection.in_transaction is True

    assert connection.execute(
        "SELECT 1"
    ).fetchone() == (1,)


# --------------------------------------------------
# 12. Authoritative cancellation timestamp validation
# --------------------------------------------------

@pytest.mark.parametrize("server_time", [
    "2026-11-23T12:00:00Z",
    "2026-11-23T12:00:01Z",
    "2026-11-23T12:05:00Z",
    "2026-11-23T12:09:59Z",
])
def test_capture_valid_cancellation_timestamp(
    connection, challenge_record, monkeypatch, server_time,
):
    calls = []
    def clock():
        assert connection.in_transaction
        calls.append(True)
        return server_time
    monkeypatch.setattr(cancellation_service, "lifecycle_now", clock)
    assert capture_cancellation_timestamp(
        challenge=challenge_record, connection=connection,
    ) == server_time
    assert calls == [True]
    assert connection.in_transaction


@pytest.mark.parametrize("server_time,error_type,message", [
    ("2026-11-23T11:59:59Z", LifecycleIntegrityError, "clock precedes"),
    ("2026-11-23T12:10:00Z", LifecycleConflictError, "Challenge has expired"),
    ("2026-11-23T12:10:01Z", LifecycleConflictError, "Challenge has expired"),
    ("2026-11-23T13:00:00Z", LifecycleConflictError, "Challenge has expired"),
])
def test_capture_timestamp_outside_lifetime(
    connection, challenge_record, monkeypatch, server_time, error_type, message,
):
    calls = []
    def clock():
        calls.append(True)
        return server_time
    monkeypatch.setattr(cancellation_service, "lifecycle_now", clock)
    with pytest.raises(error_type, match=message):
        capture_cancellation_timestamp(challenge=challenge_record, connection=connection)
    assert calls == [True]
    assert connection.in_transaction


@pytest.mark.parametrize("field", ["issuedAt", "expiresAt"])
@pytest.mark.parametrize("value", [None, 123, True, "", "invalid",
    "2026-02-30T12:00:00Z", "2026-11-23T12:00:00+00:00",
    "2026-11-23T12:00:00.000Z", "2026-11-23T12:0:00Z"])
def test_capture_invalid_challenge_timestamp(
    connection, challenge_record, monkeypatch, field, value,
):
    challenge_record[field] = value
    def unexpected_clock():
        pytest.fail("Invalid challenge must be refused before clock capture")
    monkeypatch.setattr(cancellation_service, "lifecycle_now", unexpected_clock)
    with pytest.raises(LifecycleIntegrityError, match="Invalid authoritative challenge timestamps"):
        capture_cancellation_timestamp(challenge=challenge_record, connection=connection)


@pytest.mark.parametrize("field", ["issuedAt", "expiresAt"])
def test_capture_missing_challenge_timestamp(connection, challenge_record, monkeypatch, field):
    del challenge_record[field]
    def unexpected_clock():
        pytest.fail("Incomplete challenge must be refused before clock capture")
    monkeypatch.setattr(cancellation_service, "lifecycle_now", unexpected_clock)
    with pytest.raises(LifecycleIntegrityError, match="Invalid authoritative challenge timestamps"):
        capture_cancellation_timestamp(challenge=challenge_record, connection=connection)


@pytest.mark.parametrize("expires_at", ["2026-11-23T12:00:00Z", "2026-11-23T11:59:59Z"])
def test_capture_invalid_challenge_lifetime(connection, challenge_record, monkeypatch, expires_at):
    challenge_record["expiresAt"] = expires_at
    def unexpected_clock():
        pytest.fail("Invalid lifetime must be refused before clock capture")
    monkeypatch.setattr(cancellation_service, "lifecycle_now", unexpected_clock)
    with pytest.raises(LifecycleIntegrityError, match="Invalid authoritative challenge lifetime"):
        capture_cancellation_timestamp(challenge=challenge_record, connection=connection)


@pytest.mark.parametrize("value", [None, 123, True, "", "invalid",
    "2026-02-30T12:03:00Z", "2026-11-23T12:03:00+00:00",
    "2026-11-23T12:03:00.000Z", "2026-11-23T12:3:00Z"])
def test_capture_invalid_clock_output(connection, challenge_record, monkeypatch, value):
    monkeypatch.setattr(cancellation_service, "lifecycle_now", lambda: value)
    with pytest.raises(LifecycleDependencyError, match="Invalid authoritative lifecycle timestamp"):
        capture_cancellation_timestamp(challenge=challenge_record, connection=connection)
    assert connection.in_transaction


# --------------------------------------------------
# 13. Timestamp dependency and transaction ownership
# --------------------------------------------------

def test_capture_requires_transaction(connection, challenge_record, monkeypatch):
    connection.rollback()
    def unexpected_clock():
        pytest.fail("Clock must not be read outside transaction")
    monkeypatch.setattr(cancellation_service, "lifecycle_now", unexpected_clock)
    with pytest.raises(RuntimeError, match="active caller-managed transaction"):
        capture_cancellation_timestamp(challenge=challenge_record, connection=connection)


@pytest.mark.parametrize("error_type", [RuntimeError, ValueError])
def test_capture_clock_failure_propagates(connection, challenge_record, monkeypatch, error_type):
    error = error_type("Authoritative clock failure")
    def failed_clock():
        raise error
    monkeypatch.setattr(cancellation_service, "lifecycle_now", failed_clock)
    with pytest.raises(error_type) as caught:
        capture_cancellation_timestamp(challenge=challenge_record, connection=connection)
    assert caught.value is error
    assert connection.in_transaction


@pytest.mark.parametrize("server_time,expected_error", [
    ("2026-11-23T12:03:00Z", None),
    ("2026-11-23T12:10:00Z", LifecycleConflictError),
])
def test_capture_preserves_records_and_transaction(
    connection, challenge_record, monkeypatch, server_time, expected_error,
):
    connection.execute("CREATE TABLE timestamp_test (value TEXT)")
    connection.execute("INSERT INTO timestamp_test VALUES ('pending')")
    original = challenge_record.copy()
    changes = connection.total_changes
    monkeypatch.setattr(cancellation_service, "lifecycle_now", lambda: server_time)
    if expected_error is None:
        assert capture_cancellation_timestamp(challenge=challenge_record, connection=connection) == server_time
    else:
        with pytest.raises(expected_error):
            capture_cancellation_timestamp(challenge=challenge_record, connection=connection)
    assert challenge_record == original
    assert connection.total_changes == changes
    assert connection.in_transaction
    assert connection.execute("SELECT value FROM timestamp_test").fetchall() == [("pending",)]
    connection.rollback()
    assert connection.execute("SELECT name FROM sqlite_master WHERE name='timestamp_test'").fetchone() is None

# --------------------------------------------------
# 14. Authoritative cancellation eligibility
# --------------------------------------------------

@pytest.fixture
def evaluate_eligibility(request_record, membership, dependencies, connection):
    def evaluate(**overrides):
        arguments = dict(
            request=request_record,
            membership=membership,
            authenticated_device_id="device_alex",
            submission=SUBMISSION,
            dependencies=dependencies,
            connection=connection,
        )
        arguments.update(overrides)
        return evaluate_cancellation_eligibility(**arguments)
    return evaluate


@pytest.mark.parametrize("eligible", [True, False])
def test_cancellation_eligibility_preserves_evaluation(
    evaluate_eligibility, dependencies, connection, eligible,
):
    evaluation = make_eligibility(
        eligible=eligible,
        reason_code="ELIGIBLE_CANCELLATION" if eligible else "POLICY_DENIED",
        policy_version=1,
        evaluation_id="evaluation_001",
    )
    modified = replace(dependencies, eligibility_lookup=lambda **kwargs: evaluation)
    assert evaluate_eligibility(dependencies=modified) is evaluation
    assert connection.in_transaction


@pytest.mark.parametrize("invalid", [None, {}, [], True, 123, "invalid"])
def test_cancellation_eligibility_invalid_result(evaluate_eligibility, dependencies, invalid):
    modified = replace(dependencies, eligibility_lookup=lambda **kwargs: invalid)
    with pytest.raises(LifecycleDependencyError, match="Invalid cancellation eligibility result"):
        evaluate_eligibility(dependencies=modified)


@pytest.mark.parametrize("field,value,message", [
    ("eligible", None, "must be boolean"),
    ("eligible", 0, "must be boolean"),
    ("eligible", 1, "must be boolean"),
    ("eligible", "False", "must be boolean"),
    ("eligible", [], "must be boolean"),
    ("eligible", {}, "must be boolean"),
    *[("reason_code", v, "reason code") for v in (None, "", "   ", 123, True)],
    *[("evaluation_id", v, "evaluation ID") for v in (None, "", "   ", 123, True)],
    *[("policy_version", v, "policy version") for v in (None, True, 0, -1, "1", 1.0)],
])
def test_cancellation_eligibility_invalid_fields(evaluate_eligibility, dependencies, field, value, message):
    evaluation = replace(make_eligibility(True, "ELIGIBLE_CANCELLATION", 1, "evaluation_001"), **{field: value})
    modified = replace(dependencies, eligibility_lookup=lambda **kwargs: evaluation)
    with pytest.raises(LifecycleDependencyError, match=message):
        evaluate_eligibility(dependencies=modified)


def test_cancellation_eligibility_policy_version_mismatch(evaluate_eligibility, dependencies):
    evaluation = make_eligibility(True, "ELIGIBLE_CANCELLATION", 2, "evaluation_001")
    modified = replace(dependencies, eligibility_lookup=lambda **kwargs: evaluation)
    with pytest.raises(LifecycleIntegrityError, match="policy version mismatch"):
        evaluate_eligibility(dependencies=modified)


# --------------------------------------------------
# 15. Eligibility preconditions and transaction ownership
# --------------------------------------------------

@pytest.fixture
def no_eligibility_lookup(dependencies):
    def unexpected(**kwargs):
        pytest.fail("Eligibility lookup must not be called")
    return replace(dependencies, eligibility_lookup=unexpected)


@pytest.mark.parametrize("value", [None, True, 0, -1, "1", 1.0])
def test_cancellation_eligibility_invalid_request_version(evaluate_eligibility, request_record, no_eligibility_lookup, value):
    request_record["policyVersion"] = value
    with pytest.raises(LifecycleIntegrityError, match="request policy version"):
        evaluate_eligibility(dependencies=no_eligibility_lookup)


@pytest.mark.parametrize("value", [None, "", "   ", 123, True, [], {}])
def test_cancellation_eligibility_invalid_device(evaluate_eligibility, no_eligibility_lookup, value):
    with pytest.raises(LifecycleForbiddenError, match="Authenticated device"):
        evaluate_eligibility(authenticated_device_id=value, dependencies=no_eligibility_lookup)


@pytest.mark.parametrize("field,value,error", [
    ("user_id", "mum", LifecycleIntegrityError),
    ("circle_id", "other_circle", LifecycleIntegrityError),
    *[("member_id", v, LifecycleDependencyError) for v in (None, "", "   ", 123, True)],
    *[("active", v, LifecycleDependencyError) for v in (None, 0, 1, "True")],
    ("active", False, LifecycleForbiddenError),
])
def test_cancellation_eligibility_invalid_membership_fields(evaluate_eligibility, membership, no_eligibility_lookup, field, value, error):
    with pytest.raises(error):
        evaluate_eligibility(membership=replace(membership, **{field: value}), dependencies=no_eligibility_lookup)


@pytest.mark.parametrize("value", [None, {}, True])
def test_cancellation_eligibility_invalid_membership_type(evaluate_eligibility, no_eligibility_lookup, value):
    with pytest.raises(LifecycleDependencyError, match="Invalid authoritative membership result"):
        evaluate_eligibility(membership=value, dependencies=no_eligibility_lookup)


def test_cancellation_eligibility_requires_transaction(evaluate_eligibility, connection, no_eligibility_lookup):
    connection.rollback()
    with pytest.raises(RuntimeError, match="active caller-managed transaction"):
        evaluate_eligibility(dependencies=no_eligibility_lookup)


def test_cancellation_eligibility_authoritative_handover(evaluate_eligibility, request_record, membership, dependencies, connection):
    calls = []
    evaluation = make_eligibility(True, "ELIGIBLE_CANCELLATION", 1, "evaluation_001")
    def lookup(**kwargs):
        calls.append(kwargs)
        assert kwargs["connection"] is connection
        assert connection.in_transaction
        return evaluation
    def unexpected_acceptance(**kwargs):
        pytest.fail("Evaluation must not persist acceptance")
    modified = replace(dependencies, eligibility_lookup=lookup, policy_acceptance=unexpected_acceptance)
    assert evaluate_eligibility(dependencies=modified) is evaluation
    assert calls == [dict(submission_id=SUBMISSION.submission_id, received_at=SUBMISSION.received_at, expected_sender_id="mum", request_id=request_record["requestId"], request_hash=request_record["requestHash"], circle_id=request_record["circleId"], member_id=membership.member_id, requester_id=request_record["requesterId"], authenticated_device_id="device_alex", policy_version=1, connection=connection)]


@pytest.mark.parametrize("error", [LifecycleDependencyError, LifecycleIntegrityError, sqlite3.OperationalError])
def test_cancellation_eligibility_dependency_failure(evaluate_eligibility, dependencies, connection, error):
    def failed(**kwargs):
        raise error("Eligibility dependency failed")
    with pytest.raises(error, match="Eligibility dependency failed"):
        evaluate_eligibility(dependencies=replace(dependencies, eligibility_lookup=failed))
    assert connection.in_transaction


@pytest.mark.parametrize("eligible", [True, False])
def test_cancellation_eligibility_preserves_transaction(evaluate_eligibility, request_record, membership, dependencies, connection, eligible):
    connection.execute("CREATE TABLE eligibility_probe (value TEXT)")
    connection.execute("INSERT INTO eligibility_probe VALUES ('pending')")
    original = request_record.copy()
    changes = connection.total_changes
    evaluation = make_eligibility(eligible, "ELIGIBLE_CANCELLATION" if eligible else "POLICY_DENIED", 1, "evaluation_001")
    def unexpected(**kwargs):
        pytest.fail("Policy acceptance must not be called")
    modified = replace(dependencies, eligibility_lookup=lambda **kwargs: evaluation, policy_acceptance=unexpected)
    assert evaluate_eligibility(dependencies=modified) is evaluation
    assert request_record == original
    assert connection.total_changes == changes
    assert connection.in_transaction
    assert connection.execute("SELECT value FROM eligibility_probe").fetchall() == [("pending",)]
    connection.rollback()
    assert connection.execute("SELECT name FROM sqlite_master WHERE name='eligibility_probe'").fetchone() is None


# --------------------------------------------------
# 16. Authoritative cancellation policy acceptance
# --------------------------------------------------

from request_management.app.services.cancellation_service import accept_cancellation_policy


@pytest.fixture
def policy_evaluation():
    return make_eligibility(True, "ELIGIBLE_CANCELLATION", 1, "evaluation_001")


@pytest.fixture
def accept_policy(request_record, policy_evaluation, dependencies, connection, membership):
    def invoke(**overrides):
        arguments = dict(request=request_record, eligibility=policy_evaluation,
                         membership=membership, authenticated_device_id="device_alex", submission=SUBMISSION,
                         cancelled_at="2026-11-23T12:03:00Z",
                         dependencies=dependencies, connection=connection)
        arguments.update(overrides)
        return accept_cancellation_policy(**arguments)
    return invoke


@pytest.fixture
def no_policy_acceptance(dependencies):
    def unexpected(**kwargs):
        pytest.fail("Policy acceptance must not be called")
    return replace(dependencies, policy_acceptance=unexpected)


def test_policy_acceptance_authoritative_handover(accept_policy, policy_evaluation, request_record, dependencies, connection, monkeypatch):
    calls = []
    def unexpected(*args, **kwargs):
        pytest.fail("Must not read clock or re-evaluate policy")
    def persist(**kwargs):
        calls.append(kwargs)
        assert kwargs["eligibility"] is policy_evaluation
        assert kwargs["connection"] is connection
        assert connection.in_transaction
        return "policy_decision_001"
    monkeypatch.setattr(cancellation_service, "lifecycle_now", unexpected)
    modified = replace(dependencies, policy_acceptance=persist, eligibility_lookup=unexpected)
    assert accept_policy(dependencies=modified) == "policy_decision_001"
    assert calls == [dict(eligibility=policy_evaluation, request_id=request_record["requestId"], submission_id=SUBMISSION.submission_id, received_at=SUBMISSION.received_at, accepted_at=ACCEPTED_AT, connection=connection)]


def test_policy_acceptance_refused(accept_policy, policy_evaluation, no_policy_acceptance):
    with pytest.raises(LifecycleForbiddenError, match="eligibility was refused"):
        accept_policy(eligibility=replace(policy_evaluation, eligible=False, reason_code="POLICY_DENIED"), dependencies=no_policy_acceptance)


@pytest.mark.parametrize("value", [None, {}, [], True, 123, "ELIGIBLE_CANCELLATION"])
def test_policy_acceptance_invalid_object(accept_policy, no_policy_acceptance, value):
    with pytest.raises(LifecycleDependencyError, match="Invalid cancellation eligibility result"):
        accept_policy(eligibility=value, dependencies=no_policy_acceptance)


@pytest.mark.parametrize("field,value,message", [
    *[("eligible", v, "eligibility must be boolean") for v in (None, 0, 1, "True", [], {})],
    *[("reason_code", v, "eligibility reason code") for v in (None, "", "   ", 123, True)],
    *[("evaluation_id", v, "eligibility evaluation ID") for v in (None, "", "   ", 123, True)],
    *[("policy_version", v, "eligibility policy version") for v in (None, True, 0, -1, "1", 1.0)],
])
def test_policy_acceptance_invalid_evaluation_fields(accept_policy, policy_evaluation, no_policy_acceptance, field, value, message):
    with pytest.raises(LifecycleDependencyError, match=message):
        accept_policy(eligibility=replace(policy_evaluation, **{field: value}), dependencies=no_policy_acceptance)


@pytest.mark.parametrize("value", [None, True, 0, -1, "1", 1.0])
def test_policy_acceptance_invalid_request_version(accept_policy, request_record, no_policy_acceptance, value):
    with pytest.raises(LifecycleIntegrityError, match="Invalid authoritative request policy version"):
        accept_policy(request={**request_record, "policyVersion": value}, dependencies=no_policy_acceptance)


def test_policy_acceptance_version_mismatch(accept_policy, policy_evaluation, no_policy_acceptance):
    with pytest.raises(LifecycleIntegrityError, match="policy version mismatch"):
        accept_policy(eligibility=replace(policy_evaluation, policy_version=2), dependencies=no_policy_acceptance)


@pytest.mark.parametrize("value", [None, 123, True, "", "2026-02-30T12:03:00Z", "2026-11-23T12:03:00+00:00", "2026-11-23T12:03:00.000Z", "2026-11-23T12:3:00Z", "2026-11-23T12:03:00Z "])
def test_policy_acceptance_invalid_timestamp(accept_policy, no_policy_acceptance, value):
    with pytest.raises(LifecycleIntegrityError, match="Invalid authoritative cancellation timestamp"):
        accept_policy(cancelled_at=value, dependencies=no_policy_acceptance)


@pytest.mark.parametrize("value", [None, "", "   ", 123, True, [], {}])
def test_policy_acceptance_invalid_decision_id(accept_policy, dependencies, connection, value):
    with pytest.raises(LifecycleDependencyError, match="Invalid cancellation policy decision ID"):
        accept_policy(dependencies=replace(dependencies, policy_acceptance=lambda **kwargs: value))
    assert connection.in_transaction


# --------------------------------------------------
# 17. Policy acceptance transaction ownership
# --------------------------------------------------


def test_policy_acceptance_requires_transaction(accept_policy, connection, no_policy_acceptance):
    connection.rollback()
    with pytest.raises(RuntimeError, match="active caller-managed transaction"):
        accept_policy(dependencies=no_policy_acceptance)


@pytest.mark.parametrize("error", [LifecycleDependencyError, LifecycleIntegrityError, sqlite3.OperationalError])
def test_policy_acceptance_dependency_failure(accept_policy, dependencies, connection, error):
    def failed(**kwargs):
        raise error("Policy persistence failed")
    with pytest.raises(error, match="Policy persistence failed"):
        accept_policy(dependencies=replace(dependencies, policy_acceptance=failed))
    assert connection.in_transaction


@pytest.mark.parametrize("mode", ["success", "invalid_id", "exception"])
def test_policy_acceptance_preserves_caller_transaction(accept_policy, dependencies, connection, request_record, mode):
    original = request_record.copy()
    connection.execute("CREATE TABLE policy_probe (value TEXT)")
    connection.execute("INSERT INTO policy_probe VALUES ('caller')")
    def persist(**kwargs):
        kwargs["connection"].execute("INSERT INTO policy_probe VALUES ('policy')")
        if mode == "exception":
            raise sqlite3.OperationalError("Policy persistence failed")
        return None if mode == "invalid_id" else "policy_decision_001"
    modified = replace(dependencies, policy_acceptance=persist)
    if mode == "success":
        assert accept_policy(dependencies=modified) == "policy_decision_001"
    else:
        error = LifecycleDependencyError if mode == "invalid_id" else sqlite3.OperationalError
        with pytest.raises(error):
            accept_policy(dependencies=modified)
    assert request_record == original
    assert connection.in_transaction
    assert connection.execute("SELECT value FROM policy_probe ORDER BY rowid").fetchall() == [("caller",), ("policy",)]
    connection.rollback()
    assert connection.execute("SELECT name FROM sqlite_master WHERE name='policy_probe'").fetchone() is None


# 18. Submission and policy binding validation

@pytest.mark.parametrize("field,value", [
    ("submission_id", "sub_550e8400-e29b-41d4-a716-446655440001"),
    ("received_at", ACCEPTED_AT),
    ("action", "CORROBORATE"),
    ("request_id", "other_request"),
    ("circle_id", "other_circle"),
    ("member_id", "other_member"),
    ("requester_id", "other_requester"),
    ("expected_sender_id", "other_sender"),
    ("device_id", "other_device"),
    ("stage", "PRELIMINARY"),
    ("reason_code", "OTHER_REASON"),
])
def test_new_eligibility_bindings(evaluate_eligibility, accept_policy, dependencies, policy_evaluation, no_policy_acceptance, field, value):
    invalid = replace(policy_evaluation, **{field: value})
    with pytest.raises(LifecycleIntegrityError):
        evaluate_eligibility(dependencies=replace(dependencies, eligibility_lookup=lambda **kwargs: invalid))
    with pytest.raises(LifecycleIntegrityError):
        accept_policy(eligibility=invalid, dependencies=no_policy_acceptance)


@pytest.mark.parametrize("field,value", [
    ("authoritative_result", None),
    ("submission_id", "invalid"),
    ("received_at", None),
    ("received_at", SUBMISSION.received_at.replace(tzinfo=None)),
    ("received_at", SUBMISSION.received_at.replace(microsecond=1)),
    ("stage", "UNKNOWN"),
])
def test_new_invalid_eligibility_fields(evaluate_eligibility, accept_policy, dependencies, policy_evaluation, no_policy_acceptance, field, value):
    invalid = replace(policy_evaluation, **{field: value})
    with pytest.raises(LifecycleDependencyError):
        evaluate_eligibility(dependencies=replace(dependencies, eligibility_lookup=lambda **kwargs: invalid))
    with pytest.raises(LifecycleDependencyError):
        accept_policy(eligibility=invalid, dependencies=no_policy_acceptance)


@pytest.mark.parametrize("value", [None, {}, "invalid", True])
def test_invalid_submission_context(evaluate_eligibility, accept_policy, no_eligibility_lookup, no_policy_acceptance, value):
    with pytest.raises(LifecycleIntegrityError, match="submission context"):
        evaluate_eligibility(submission=value, dependencies=no_eligibility_lookup)
    with pytest.raises(LifecycleIntegrityError, match="submission context"):
        accept_policy(submission=value, dependencies=no_policy_acceptance)


def test_acceptance_before_submission(accept_policy, no_policy_acceptance):
    with pytest.raises(LifecycleIntegrityError, match="precedes"):
        accept_policy(cancelled_at="2026-11-23T12:00:59Z", dependencies=no_policy_acceptance)


def test_acceptance_same_second_as_submission(accept_policy):
    assert accept_policy(cancelled_at="2026-11-23T12:01:00Z") == "policy_decision_001"

# --------------------------------------------------
# 19. Cancellation metadata construction
# --------------------------------------------------
from unittest.mock import Mock
from pydantic import ValidationError
from request_management.app.models.request import RequestCancellation


@pytest.fixture
def metadata_args(request_record, connection):
    return dict(request=request_record, cancelled_at='2026-11-23T12:03:00Z',
                policy_decision_id='policy_decision_001', connection=connection)


def test_metadata_success(metadata_args, monkeypatch):
    clock = Mock(side_effect=AssertionError('Unexpected clock read'))
    monkeypatch.setattr(cancellation_service, 'lifecycle_now', clock)
    conn = metadata_args['connection']
    before = conn.total_changes
    result = cancellation_service.build_cancellation_metadata(**metadata_args)
    assert isinstance(result, RequestCancellation)
    assert result.model_dump() == dict(requestId=metadata_args['request']['requestId'],
        cancelledAt=metadata_args['cancelled_at'], cancelledBy='alex',
        cancellationPolicyDecisionId='policy_decision_001')
    with pytest.raises(ValidationError):
        result.cancelledBy = 'other'
    assert conn.total_changes == before
    assert conn.in_transaction
    clock.assert_not_called()


@pytest.mark.parametrize('value', [None, [], True, 'invalid'])
def test_metadata_invalid_record(metadata_args, value):
    with pytest.raises(LifecycleIntegrityError):
        cancellation_service.build_cancellation_metadata(**{**metadata_args, 'request': value})


@pytest.mark.parametrize('field', ['requestId', 'requesterId'])
@pytest.mark.parametrize('value', [None, '', '  ', 123, True])
def test_metadata_invalid_identity(metadata_args, field, value):
    metadata_args['request'] = {**metadata_args['request'], field: value}
    with pytest.raises(LifecycleIntegrityError):
        cancellation_service.build_cancellation_metadata(**metadata_args)


@pytest.mark.parametrize('field', ['requestId', 'requesterId'])
def test_metadata_missing_identity(metadata_args, field):
    metadata_args['request'].pop(field)
    with pytest.raises(LifecycleIntegrityError):
        cancellation_service.build_cancellation_metadata(**metadata_args)


def test_metadata_malformed_request_id(metadata_args):
    metadata_args['request']['requestId'] = 'invalid'
    with pytest.raises(LifecycleIntegrityError):
        cancellation_service.build_cancellation_metadata(**metadata_args)


@pytest.mark.parametrize('value', [None, '', '  ', 123, True])
def test_metadata_invalid_policy_id(metadata_args, value):
    with pytest.raises(LifecycleDependencyError):
        cancellation_service.build_cancellation_metadata(**{**metadata_args, 'policy_decision_id': value})


@pytest.mark.parametrize('value', [None, '', 123, '2026-02-30T12:00:00Z', '2026-11-23T12:03:00+00:00', '2026-11-23T12:03:00.1Z'])
def test_metadata_invalid_timestamp(metadata_args, value):
    with pytest.raises(LifecycleIntegrityError):
        cancellation_service.build_cancellation_metadata(**{**metadata_args, 'cancelled_at': value})


def test_metadata_requires_transaction(metadata_args):
    metadata_args['connection'].rollback()
    with pytest.raises(RuntimeError):
        cancellation_service.build_cancellation_metadata(**metadata_args)


# --------------------------------------------------
# 20. Eligible cancellation persistence
# --------------------------------------------------
@pytest.fixture
def orchestration_args(request_record, challenge_record, membership, dependencies, policy_evaluation, connection):
    return dict(request=request_record, challenge=challenge_record, membership=membership,
                authenticated_device_id='device_alex', submission=SUBMISSION,
                eligibility=policy_evaluation, dependencies=dependencies, connection=connection)


@pytest.fixture
def orchestration_probes(monkeypatch, orchestration_args):
    events = []
    conn = orchestration_args['connection']
    eligibility = orchestration_args['eligibility']
    def lifecycle(**kw):
        assert kw['connection'] is conn and conn.in_transaction
        events.append('lifecycle')
    def finalisation(**kw):
        assert kw['connection'] is conn
        events.append('finalisation')
    def clock():
        events.append('clock')
        return '2026-11-23T12:03:00Z'
    def acceptance(**kw):
        assert kw['connection'] is conn and conn.in_transaction
        assert kw['eligibility'] is eligibility
        assert kw['submission_id'] == SUBMISSION.submission_id
        assert kw['received_at'] is SUBMISSION.received_at
        assert kw['accepted_at'] == ACCEPTED_AT
        events.append('acceptance')
        return 'policy_decision_001'
    def persistence(metadata, *, connection):
        assert connection is conn and conn.in_transaction
        events.append('persistence')
        return metadata
    monkeypatch.setattr(cancellation_service, 'validate_cancellation_lifecycle', lifecycle)
    monkeypatch.setattr(cancellation_service, 'validate_cancellation_finalisation', finalisation)
    monkeypatch.setattr(cancellation_service, 'lifecycle_now', clock)
    monkeypatch.setattr(cancellation_service, 'persist_request_cancellation', persistence)
    orchestration_args['dependencies'] = replace(orchestration_args['dependencies'], policy_acceptance=acceptance)
    return events


def test_eligible_orchestration_success(orchestration_args, orchestration_probes):
    result = cancellation_service.persist_eligible_cancellation(**orchestration_args)
    assert result.cancelledAt == '2026-11-23T12:03:00Z'
    assert result.cancellationPolicyDecisionId == 'policy_decision_001'
    assert orchestration_probes == ['lifecycle', 'finalisation', 'clock', 'acceptance', 'persistence']
    assert orchestration_args['connection'].in_transaction


@pytest.mark.parametrize('helper', ['validate_cancellation_lifecycle', 'validate_cancellation_finalisation', 'capture_cancellation_timestamp', 'accept_cancellation_policy', 'build_cancellation_metadata', 'persist_request_cancellation'])
def test_eligible_orchestration_failure(orchestration_args, orchestration_probes, monkeypatch, helper):
    error = RuntimeError('Injected failure')
    monkeypatch.setattr(cancellation_service, helper, Mock(side_effect=error))
    with pytest.raises(RuntimeError) as caught:
        cancellation_service.persist_eligible_cancellation(**orchestration_args)
    assert caught.value is error
    assert orchestration_args['connection'].in_transaction
    assert 'persistence' not in orchestration_probes


@pytest.mark.parametrize('value', [None, {}, True])
def test_eligible_invalid_persistence(orchestration_args, orchestration_probes, monkeypatch, value):
    monkeypatch.setattr(cancellation_service, 'persist_request_cancellation', Mock(return_value=value))
    with pytest.raises(LifecycleDependencyError):
        cancellation_service.persist_eligible_cancellation(**orchestration_args)


def test_eligible_mismatched_persistence(orchestration_args, orchestration_probes, monkeypatch):
    def wrong(metadata, **kwargs):
        return metadata.model_copy(update={'cancelledBy': 'other'})
    monkeypatch.setattr(cancellation_service, 'persist_request_cancellation', wrong)
    with pytest.raises(LifecycleIntegrityError):
        cancellation_service.persist_eligible_cancellation(**orchestration_args)


def test_eligible_refusal(orchestration_args, orchestration_probes):
    orchestration_args['eligibility'] = make_eligibility(False, 'ACCESS_DENIED', 1, 'evaluation_001')
    with pytest.raises(LifecycleForbiddenError):
        cancellation_service.persist_eligible_cancellation(**orchestration_args)
    assert orchestration_probes == []


def test_eligible_requires_transaction(orchestration_args, orchestration_probes):
    orchestration_args['connection'].rollback()
    with pytest.raises(RuntimeError):
        cancellation_service.persist_eligible_cancellation(**orchestration_args)
    assert orchestration_probes == []


# --------------------------------------------------
# 21. Public cancellation orchestration
# --------------------------------------------------
@pytest.fixture
def public_cancellation_probe(tmp_path, monkeypatch, request_record, challenge_record, membership, dependencies, policy_evaluation):
    path = tmp_path / 'orchestration.sqlite'
    with sqlite3.connect(path) as setup:
        setup.execute('CREATE TABLE writes (kind TEXT PRIMARY KEY)')
    connections = []
    events = []
    def factory():
        conn = sqlite3.connect(path)
        connections.append(conn)
        return conn
    def load(**kw):
        assert kw['connection'] is connections[-1] and kw['connection'].in_transaction
        assert kw['request_id'] == request_record['requestId']
        assert kw['authenticated_requester_id'] == 'alex'
        assert kw['authenticated_device_id'] == 'device_alex'
        events.append('load')
        return request_record, challenge_record, membership
    def lifecycle(**kw):
        assert kw['connection'] is connections[-1]
        events.append('lifecycle')
    def finalisation(**kw):
        assert kw['connection'] is connections[-1]
        events.append('finalisation')
    def evaluate(**kw):
        assert kw['connection'] is connections[-1]
        assert kw['submission_id'] == SUBMISSION.submission_id
        assert kw['received_at'] is SUBMISSION.received_at
        events.append('evaluate')
        return policy_evaluation
    def accept(**kw):
        assert kw['connection'] is connections[-1]
        assert kw['eligibility'] is policy_evaluation
        assert kw['accepted_at'] == ACCEPTED_AT
        kw['connection'].execute("INSERT INTO writes VALUES ('policy')")
        events.append('accept')
        return 'policy_decision_001'
    def persist(metadata, *, connection):
        assert connection is connections[-1] and connection.in_transaction
        assert metadata.cancellationPolicyDecisionId == 'policy_decision_001'
        connection.execute("INSERT INTO writes VALUES ('cancellation')")
        with sqlite3.connect(path) as observer:
            assert observer.execute('SELECT kind FROM writes').fetchall() == []
        events.append('persist')
        return metadata
    monkeypatch.setattr(cancellation_service, 'load_cancellation_context', load)
    monkeypatch.setattr(cancellation_service, 'validate_cancellation_lifecycle', lifecycle)
    monkeypatch.setattr(cancellation_service, 'validate_cancellation_finalisation', finalisation)
    monkeypatch.setattr(cancellation_service, 'lifecycle_now', lambda: '2026-11-23T12:03:00Z')
    monkeypatch.setattr(cancellation_service, 'persist_request_cancellation', persist)
    args = dict(request_id=request_record['requestId'], authenticated_requester_id='alex',
                authenticated_device_id='device_alex', submission=SUBMISSION,
                dependencies=replace(dependencies, connection_factory=factory,
                                     eligibility_lookup=evaluate, policy_acceptance=accept))
    def rows():
        with sqlite3.connect(path) as observer:
            return observer.execute('SELECT kind FROM writes ORDER BY kind').fetchall()
    return args, connections, events, rows


def test_public_cancellation_commit(public_cancellation_probe):
    args, connections, events, rows = public_cancellation_probe
    result = cancellation_service.cancel_request(**args)
    assert isinstance(result, RequestCancellation)
    assert rows() == [('cancellation',), ('policy',)]
    assert events == ['load', 'lifecycle', 'finalisation', 'evaluate', 'lifecycle', 'finalisation', 'accept', 'persist']
    assert len(connections) == 1
    with pytest.raises(sqlite3.ProgrammingError):
        connections[0].execute('SELECT 1')


@pytest.mark.parametrize('field,error', [('authenticated_requester_id', LifecycleForbiddenError), ('authenticated_device_id', LifecycleForbiddenError), ('submission', LifecycleIntegrityError), ('request_id', LifecycleIntegrityError)])
@pytest.mark.parametrize('value', [None, '', True])
def test_public_invalid_input(public_cancellation_probe, field, error, value):
    args, connections, events, rows = public_cancellation_probe
    with pytest.raises(error):
        cancellation_service.cancel_request(**{**args, field: value})
    assert connections == [] and events == [] and rows() == []


@pytest.mark.parametrize('helper', ['load_cancellation_context', 'validate_cancellation_lifecycle', 'validate_cancellation_finalisation', 'evaluate_cancellation_eligibility', 'build_cancellation_metadata', 'persist_request_cancellation'])
def test_public_failure_rollback(public_cancellation_probe, monkeypatch, helper):
    args, connections, events, rows = public_cancellation_probe
    error = RuntimeError('Injected failure')
    monkeypatch.setattr(cancellation_service, helper, Mock(side_effect=error))
    with pytest.raises(RuntimeError) as caught:
        cancellation_service.cancel_request(**args)
    assert caught.value is error
    assert rows() == []
    assert len(connections) == 1
    with pytest.raises(sqlite3.ProgrammingError):
        connections[0].execute('SELECT 1')


def test_public_rollback_after_both_writes(public_cancellation_probe, monkeypatch):
    args, connections, events, rows = public_cancellation_probe
    original = cancellation_service.persist_request_cancellation
    def fail_after_write(*a, **kw):
        original(*a, **kw)
        raise sqlite3.OperationalError('Failure after both writes')
    monkeypatch.setattr(cancellation_service, 'persist_request_cancellation', fail_after_write)
    with pytest.raises(sqlite3.OperationalError):
        cancellation_service.cancel_request(**args)
    assert 'accept' in events and 'persist' in events
    assert rows() == []
    with pytest.raises(sqlite3.ProgrammingError):
        connections[0].execute('SELECT 1')



def test_public_policy_refusal(
    public_cancellation_probe,
    monkeypatch,
):
    args, connections, events, rows = (
        public_cancellation_probe
    )

    # Test-only ordinary refusal classification.
    # Production classification remains unchanged.

    monkeypatch.setattr(
        cancellation_service,
        "CANCELLATION_ORDINARY_REFUSAL_REASONS",
        frozenset({"ACCESS_DENIED"}),
    )

    refused = make_eligibility(
        False,
        "ACCESS_DENIED",
        1,
        "evaluation_001",
    )

    audited = []

    def audit_refusal(*, eligibility):

        # The original transaction connection must
        # already be closed before refusal auditing.

        assert len(connections) == 1

        with pytest.raises(sqlite3.ProgrammingError):
            connections[0].execute("SELECT 1")

        audited.append(eligibility)

    args["dependencies"] = replace(
        args["dependencies"],
        eligibility_lookup=lambda **kw: refused,
        refusal_audit=audit_refusal,
    )

    with pytest.raises(
        LifecycleForbiddenError,
        match="ACCESS_DENIED",
    ):
        cancellation_service.cancel_request(**args)

    assert len(audited) == 1

    assert audited[0] is refused

    assert (
        audited[0].authoritative_result
        is refused.authoritative_result
    )

    assert "persist" not in events


# --------------------------------------------------
# 22. Cancellation refusal classification and auditing
# --------------------------------------------------

@pytest.mark.parametrize(
    "reason_code,expected_exception",
    [
        (
            "DEPENDENCY_UNAVAILABLE",
            LifecycleDependencyError,
        ),
        (
            "VERIFIER_UNAVAILABLE",
            LifecycleDependencyError,
        ),
        (
            "POLICY_NOT_FOUND",
            LifecycleDependencyError,
        ),
        (
            "POLICY_VERSION_CHANGED",
            LifecycleConflictError,
        ),
        (
            "REQUEST_CANCELLED",
            LifecycleConflictError,
        ),
        (
            "ELIGIBLE_CANCELLATION",
            LifecycleIntegrityError,
        ),
        (
            "UNKNOWN_POLICY_REASON",
            LifecycleDependencyError,
        ),
    ],
)
def test_public_refusal_classification(
    public_cancellation_probe,
    monkeypatch,
    reason_code,
    expected_exception,
):
    args, connections, events, rows = (
        public_cancellation_probe
    )

    monkeypatch.setattr(
        cancellation_service,
        "CANCELLATION_ORDINARY_REFUSAL_REASONS",
        frozenset({"ACCESS_DENIED"}),
    )

    refused = make_eligibility(
        False,
        reason_code,
        1,
        "evaluation_001",
    )

    audited = []

    args["dependencies"] = replace(
        args["dependencies"],
        eligibility_lookup=lambda **kw: refused,
        refusal_audit=lambda **kw: audited.append(kw),
    )

    with pytest.raises(expected_exception):
        cancellation_service.cancel_request(**args)

    assert audited == []
    assert "persist" not in events
    assert len(connections) == 1

    with pytest.raises(sqlite3.ProgrammingError):
        connections[0].execute("SELECT 1")


def test_public_unknown_refusal_fails_closed(
    public_cancellation_probe,
    monkeypatch,
):
    args, connections, events, rows = (
        public_cancellation_probe
    )

    monkeypatch.setattr(
        cancellation_service,
        "CANCELLATION_ORDINARY_REFUSAL_REASONS",
        frozenset(),
    )

    refused = make_eligibility(
        False,
        "ACCESS_DENIED",
        1,
        "evaluation_001",
    )

    audited = []

    args["dependencies"] = replace(
        args["dependencies"],
        eligibility_lookup=lambda **kw: refused,
        refusal_audit=lambda **kw: audited.append(kw),
    )

    with pytest.raises(
        LifecycleDependencyError,
        match="Unrecognised cancellation policy reason",
    ):
        cancellation_service.cancel_request(**args)

    assert audited == []
    assert "persist" not in events


def test_public_refusal_audit_failure(
    public_cancellation_probe,
    monkeypatch,
):
    args, connections, events, rows = (
        public_cancellation_probe
    )

    monkeypatch.setattr(
        cancellation_service,
        "CANCELLATION_ORDINARY_REFUSAL_REASONS",
        frozenset({"ACCESS_DENIED"}),
    )

    refused = make_eligibility(
        False,
        "ACCESS_DENIED",
        1,
        "evaluation_001",
    )

    original_error = RuntimeError(
        "Audit storage unavailable"
    )

    audited = []

    def failing_audit(*, eligibility):

        assert len(connections) == 1

        with pytest.raises(sqlite3.ProgrammingError):
            connections[0].execute("SELECT 1")

        audited.append(eligibility)

        raise original_error

    args["dependencies"] = replace(
        args["dependencies"],
        eligibility_lookup=lambda **kw: refused,
        refusal_audit=failing_audit,
    )

    with pytest.raises(
        LifecycleDependencyError,
        match="Cancellation refusal auditing failed",
    ) as exc_info:

        cancellation_service.cancel_request(**args)

    assert exc_info.value.__cause__ is original_error

    assert len(audited) == 1
    assert audited[0] is refused
    assert "persist" not in events


def test_internal_refusal_preserves_eligibility():

    refused = make_eligibility(
        False,
        "ACCESS_DENIED",
        1,
        "evaluation_001",
    )

    signal = (
        cancellation_service._CancellationPolicyRefusal(
            refused
        )
    )

    assert signal.eligibility is refused
    assert str(signal) == "ACCESS_DENIED"

    assert (
        signal.eligibility.authoritative_result
        is refused.authoritative_result
    )


@pytest.mark.parametrize(
    "invalid_result",
    [None, {}, True, "ACCESS_DENIED"],
)
def test_internal_refusal_rejects_invalid_result(
    invalid_result,
):

    with pytest.raises(LifecycleDependencyError):

        cancellation_service._CancellationPolicyRefusal(
            invalid_result
        )


def test_internal_refusal_rejects_eligible_result():

    eligible = make_eligibility(
        True,
        "ELIGIBLE_CANCELLATION",
        1,
        "evaluation_001",
    )

    with pytest.raises(LifecycleIntegrityError):

        cancellation_service._CancellationPolicyRefusal(
            eligible
        )


@pytest.mark.parametrize(
    "reason_code",
    [
        "DEPENDENCY_UNAVAILABLE",
        "VERIFIER_UNAVAILABLE",
        "POLICY_NOT_FOUND",
        "POLICY_VERSION_CHANGED",
        "REQUEST_CANCELLED",
        "ELIGIBLE_CANCELLATION",
    ],
)
def test_audit_rejects_non_refusal_reason(
    public_cancellation_probe,
    monkeypatch,
    reason_code,
):
    args, connections, events, rows = (
        public_cancellation_probe
    )

    # Even an incorrectly configured allowlist must
    # not override the known non-refusal categories.

    monkeypatch.setattr(
        cancellation_service,
        "CANCELLATION_ORDINARY_REFUSAL_REASONS",
        frozenset({reason_code}),
    )

    refused = make_eligibility(
        False,
        reason_code,
        1,
        "evaluation_001",
    )

    signal = (
        cancellation_service._CancellationPolicyRefusal(
            refused
        )
    )

    audited = []

    dependencies = replace(
        args["dependencies"],
        refusal_audit=lambda **kw: audited.append(kw),
    )

    with pytest.raises(LifecycleIntegrityError):

        cancellation_service.audit_cancellation_refusal(
            refusal=signal,
            dependencies=dependencies,
        )

    assert audited == []


def test_audit_rejects_unknown_reason(
    public_cancellation_probe,
    monkeypatch,
):
    args, connections, events, rows = (
        public_cancellation_probe
    )

    monkeypatch.setattr(
        cancellation_service,
        "CANCELLATION_ORDINARY_REFUSAL_REASONS",
        frozenset(),
    )

    refused = make_eligibility(
        False,
        "UNKNOWN_POLICY_REASON",
        1,
        "evaluation_001",
    )

    signal = (
        cancellation_service._CancellationPolicyRefusal(
            refused
        )
    )

    audited = []

    dependencies = replace(
        args["dependencies"],
        refusal_audit=lambda **kw: audited.append(kw),
    )

    with pytest.raises(
        LifecycleDependencyError,
        match="Unrecognised cancellation refusal reason",
    ):

        cancellation_service.audit_cancellation_refusal(
            refusal=signal,
            dependencies=dependencies,
        )

    assert audited == []


def test_audit_rejects_missing_authoritative_result(
    public_cancellation_probe,
    monkeypatch,
):
    args, connections, events, rows = (
        public_cancellation_probe
    )

    monkeypatch.setattr(
        cancellation_service,
        "CANCELLATION_ORDINARY_REFUSAL_REASONS",
        frozenset({"ACCESS_DENIED"}),
    )

    refused = replace(
        make_eligibility(
            False,
            "ACCESS_DENIED",
            1,
            "evaluation_001",
        ),
        authoritative_result=None,
    )

    signal = (
        cancellation_service._CancellationPolicyRefusal(
            refused
        )
    )

    audited = []

    dependencies = replace(
        args["dependencies"],
        refusal_audit=lambda **kw: audited.append(kw),
    )

    with pytest.raises(
        LifecycleDependencyError,
        match="Original authoritative eligibility",
    ):

        cancellation_service.audit_cancellation_refusal(
            refusal=signal,
            dependencies=dependencies,
        )

    assert audited == []

# --------------------------------------------------
# 23. Cancellation idempotency and submission lookup
# --------------------------------------------------

@pytest.fixture
def idempotent_cancellation_probe(
    public_cancellation_probe,
    request_record,
    challenge_record,
    monkeypatch,
):
    args, connections, events, rows = (
        public_cancellation_probe
    )

    request_record["status"] = "cancelled"
    challenge_record["state"] = "cancelled"

    original_metadata = RequestCancellation(
        requestId=request_record["requestId"],
        cancelledAt="2026-11-23T12:03:00Z",
        cancelledBy="alex",
        cancellationPolicyDecisionId="policy_decision_001",
    )

    # A new HTTP submission received after the
    # original cancellation and challenge expiry.

    submission = SubmissionContext(
        submission_id=(
            "sub_550e8400-e29b-41d4-a716-446655440001"
        ),
        received_at=datetime(
            2026, 11, 23, 12, 15,
            tzinfo=timezone.utc,
        ),
    )

    args["submission"] = submission

    eligibility = replace(
        make_eligibility(
            False,
            "REQUEST_CANCELLED",
            1,
            "evaluation_retry",
        ),
        submission_id=submission.submission_id,
        received_at=submission.received_at,
    )

    lookup = Mock(return_value=None)

    evaluate = Mock(return_value=eligibility)

    idempotency = Mock(return_value=True)

    metadata_lookup = Mock(
        return_value=original_metadata.model_dump()
    )

    clock = Mock(
        side_effect=AssertionError(
            "Unexpected cancellation clock read"
        )
    )

    persist = Mock(
        side_effect=AssertionError(
            "Unexpected cancellation persistence"
        )
    )

    acceptance = Mock(
        side_effect=AssertionError(
            "Unexpected policy acceptance"
        )
    )

    audit = Mock(
        side_effect=AssertionError(
            "Unexpected refusal audit"
        )
    )

    monkeypatch.setattr(
        cancellation_service,
        "has_accepted_direct_decision",
        Mock(return_value=False),
    )

    monkeypatch.setattr(
        cancellation_service,
        "get_request_cancellation",
        metadata_lookup,
    )

    monkeypatch.setattr(
        cancellation_service,
        "lifecycle_now",
        clock,
    )

    monkeypatch.setattr(
        cancellation_service,
        "persist_request_cancellation",
        persist,
    )

    args["dependencies"] = replace(
        args["dependencies"],
        accepted_policy_lookup=lookup,
        eligibility_lookup=evaluate,
        idempotency_check=idempotency,
        policy_acceptance=acceptance,
        refusal_audit=audit,
    )

    return {
        "args": args,
        "connections": connections,
        "events": events,
        "rows": rows,
        "request": request_record,
        "challenge": challenge_record,
        "metadata": original_metadata,
        "eligibility": eligibility,
        "lookup": lookup,
        "evaluate": evaluate,
        "idempotency": idempotency,
        "metadata_lookup": metadata_lookup,
        "clock": clock,
        "persist": persist,
        "acceptance": acceptance,
        "audit": audit,
    }


def assert_no_retry_writes(probe):

    probe["clock"].assert_not_called()
    probe["persist"].assert_not_called()
    probe["acceptance"].assert_not_called()
    probe["audit"].assert_not_called()

    assert probe["rows"]() == []

    for connection in probe["connections"]:

        with pytest.raises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")


# --------------------------------------------------
# 23.1 Successful new HTTP cancellation retry
# --------------------------------------------------

def test_new_http_cancellation_retry(
    idempotent_cancellation_probe,
):
    probe = idempotent_cancellation_probe

    result = cancellation_service.cancel_request(
        **probe["args"]
    )

    assert result == probe["metadata"]

    assert result.cancelledAt == (
        "2026-11-23T12:03:00Z"
    )

    assert result.cancellationPolicyDecisionId == (
        "policy_decision_001"
    )

    assert probe["request"]["status"] == "cancelled"
    assert probe["challenge"]["state"] == "cancelled"

    probe["lookup"].assert_called_once()

    lookup_args = probe["lookup"].call_args.kwargs

    assert lookup_args["submission_id"] == (
        probe["args"]["submission"].submission_id
    )

    assert lookup_args["connection"] is (
        probe["connections"][0]
    )

    probe["evaluate"].assert_called_once()

    evaluation_args = (
        probe["evaluate"].call_args.kwargs
    )

    assert evaluation_args["received_at"] == (
        probe["args"]["submission"].received_at
    )

    assert evaluation_args["connection"] is (
        probe["connections"][0]
    )

    probe["idempotency"].assert_called_once()

    assert (
        probe["idempotency"].call_args.kwargs[
            "eligibility"
        ]
        is probe["eligibility"]
    )

    assert_no_retry_writes(probe)


# --------------------------------------------------
# 23.2 Accepted policy lookup failures
# --------------------------------------------------

@pytest.mark.parametrize(
    "lookup",
    [None, False, "invalid"],
)
def test_missing_accepted_policy_lookup(
    idempotent_cancellation_probe,
    lookup,
):
    probe = idempotent_cancellation_probe

    probe["args"]["dependencies"] = replace(
        probe["args"]["dependencies"],
        accepted_policy_lookup=lookup,
    )

    with pytest.raises(
        LifecycleDependencyError,
        match="lookup is unavailable",
    ):
        cancellation_service.cancel_request(
            **probe["args"]
        )

    probe["evaluate"].assert_not_called()
    probe["idempotency"].assert_not_called()

    assert_no_retry_writes(probe)


def test_accepted_policy_lookup_exception(
    idempotent_cancellation_probe,
):
    probe = idempotent_cancellation_probe

    error = sqlite3.OperationalError(
        "Accepted policy lookup failed"
    )

    probe["lookup"].side_effect = error

    with pytest.raises(
        sqlite3.OperationalError
    ) as caught:

        cancellation_service.cancel_request(
            **probe["args"]
        )

    assert caught.value is error

    probe["evaluate"].assert_not_called()
    probe["idempotency"].assert_not_called()

    assert_no_retry_writes(probe)


@pytest.mark.parametrize(
    "record",
    [object(), {}, False, 0],
)
def test_original_submission_retry_fails_closed(
    idempotent_cancellation_probe,
    record,
):
    probe = idempotent_cancellation_probe

    probe["lookup"].return_value = record

    with pytest.raises(
        LifecycleDependencyError,
        match="validation is unavailable",
    ):
        cancellation_service.cancel_request(
            **probe["args"]
        )

    probe["evaluate"].assert_not_called()
    probe["idempotency"].assert_not_called()

    assert_no_retry_writes(probe)


# --------------------------------------------------
# 23.3 Authoritative idempotency confirmation
# --------------------------------------------------

@pytest.mark.parametrize(
    "value,error",
    [
        (False, LifecycleIntegrityError),
        (None, LifecycleDependencyError),
        (1, LifecycleDependencyError),
        ("true", LifecycleDependencyError),
        ({}, LifecycleDependencyError),
    ],
)
def test_invalid_idempotency_confirmation(
    idempotent_cancellation_probe,
    value,
    error,
):
    probe = idempotent_cancellation_probe

    probe["idempotency"].return_value = value

    with pytest.raises(error):

        cancellation_service.cancel_request(
            **probe["args"]
        )

    assert_no_retry_writes(probe)


def test_missing_idempotency_dependency(
    idempotent_cancellation_probe,
):
    probe = idempotent_cancellation_probe

    probe["args"]["dependencies"] = replace(
        probe["args"]["dependencies"],
        idempotency_check=None,
    )

    with pytest.raises(
        LifecycleDependencyError,
        match="idempotency check is unavailable",
    ):
        cancellation_service.cancel_request(
            **probe["args"]
        )

    assert_no_retry_writes(probe)


# --------------------------------------------------
# 23.4 Idempotent eligibility validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "changes,error",
    [
        (
            {"stage": "TRANSACTIONAL"},
            LifecycleIntegrityError,
        ),
        (
            {"device_id": "other_device"},
            LifecycleIntegrityError,
        ),
        (
            {"request_id": "other_request"},
            LifecycleIntegrityError,
        ),
        (
            {"policy_version": 2},
            LifecycleIntegrityError,
        ),
        (
            {"authoritative_result": None},
            LifecycleDependencyError,
        ),
        (
            {"reason_code": "UNKNOWN_REASON"},
            LifecycleDependencyError,
        ),
        (
            {"reason_code": "DEPENDENCY_UNAVAILABLE"},
            LifecycleDependencyError,
        ),
        (
            {"reason_code": "POLICY_VERSION_CHANGED"},
            LifecycleConflictError,
        ),
        (
            {
                "eligible": True,
                "stage": "TRANSACTIONAL",
                "reason_code": "ELIGIBLE_CANCELLATION",
            },
            LifecycleIntegrityError,
        ),
    ],
)
def test_invalid_retry_eligibility(
    idempotent_cancellation_probe,
    changes,
    error,
):
    probe = idempotent_cancellation_probe

    probe["evaluate"].return_value = replace(
        probe["eligibility"],
        **changes,
    )

    with pytest.raises(error):

        cancellation_service.cancel_request(
            **probe["args"]
        )

    probe["idempotency"].assert_not_called()

    assert_no_retry_writes(probe)


# --------------------------------------------------
# 23.5 Persisted cancellation consistency
# --------------------------------------------------

def test_retry_missing_cancellation_metadata(
    idempotent_cancellation_probe,
):
    probe = idempotent_cancellation_probe

    probe["metadata_lookup"].return_value = None

    with pytest.raises(
        LifecycleIntegrityError,
        match="missing cancellation metadata",
    ):
        cancellation_service.cancel_request(
            **probe["args"]
        )

    probe["evaluate"].assert_not_called()
    probe["idempotency"].assert_not_called()

    assert_no_retry_writes(probe)


@pytest.mark.parametrize(
    "changes",
    [
        {"cancelledBy": "other_user"},
        {"cancelledAt": "2026-11-23T12:10:00Z"},
        {"cancelledAt": "2026-11-23T11:59:59Z"},
        {"cancelledAt": "invalid"},
        {"cancellationPolicyDecisionId": ""},
    ],
)
def test_retry_invalid_cancellation_metadata(
    idempotent_cancellation_probe,
    changes,
):
    probe = idempotent_cancellation_probe

    payload = probe["metadata"].model_dump()

    payload.update(changes)

    probe["metadata_lookup"].return_value = payload

    with pytest.raises(LifecycleIntegrityError):

        cancellation_service.cancel_request(
            **probe["args"]
        )

    probe["evaluate"].assert_not_called()
    probe["idempotency"].assert_not_called()

    assert_no_retry_writes(probe)


def test_retry_inconsistent_challenge_state(
    idempotent_cancellation_probe,
):
    probe = idempotent_cancellation_probe

    probe["challenge"]["state"] = "issued"

    with pytest.raises(LifecycleIntegrityError):

        cancellation_service.cancel_request(
            **probe["args"]
        )

    probe["evaluate"].assert_not_called()
    probe["idempotency"].assert_not_called()

    assert_no_retry_writes(probe)


def test_retry_conflicting_direct_decision(
    idempotent_cancellation_probe,
    monkeypatch,
):
    probe = idempotent_cancellation_probe

    monkeypatch.setattr(
        cancellation_service,
        "has_accepted_direct_decision",
        Mock(return_value=True),
    )

    with pytest.raises(LifecycleIntegrityError):

        cancellation_service.cancel_request(
            **probe["args"]
        )

    probe["evaluate"].assert_not_called()
    probe["idempotency"].assert_not_called()

    assert_no_retry_writes(probe)


# Original accepted cancellation validator boundary

@pytest.fixture
def original_validator_probe(idempotent_cancellation_probe):

    probe = idempotent_cancellation_probe

    probe["args"]["submission"] = SUBMISSION

    record = object()

    probe["lookup"].return_value = record

    probe["accepted_record"] = record

    return probe


def assert_original_validator_no_writes(probe):

    probe["evaluate"].assert_not_called()

    probe["idempotency"].assert_not_called()

    assert_no_retry_writes(probe)


@pytest.mark.parametrize("validator", [
    None,
    True,
    "not-callable",
])
def test_original_validator_unavailable(
    original_validator_probe,
    validator,
):

    probe = original_validator_probe

    probe["args"]["dependencies"] = replace(
        probe["args"]["dependencies"],
        accepted_policy_validator=validator,
    )

    with pytest.raises(
        LifecycleDependencyError,
        match="validation is unavailable",
    ):
        cancellation_service.cancel_request(
            **probe["args"]
        )

    assert_original_validator_no_writes(probe)


@pytest.mark.parametrize("value", [
    None,
    True,
    False,
    {},
    "invalid",
    object(),
])
def test_original_validator_invalid_result(
    original_validator_probe,
    value,
):

    probe = original_validator_probe

    validator = Mock(return_value=value)

    probe["args"]["dependencies"] = replace(
        probe["args"]["dependencies"],
        accepted_policy_validator=validator,
    )

    with pytest.raises(
        LifecycleDependencyError,
        match="Invalid accepted cancellation validation result",
    ):
        cancellation_service.cancel_request(
            **probe["args"]
        )

    validator.assert_called_once()

    assert_original_validator_no_writes(probe)


@pytest.mark.parametrize("changes", [
    {"cancelledBy": "different_requester"},
    {"cancelledAt": "2026-11-23T12:04:00Z"},
    {"cancellationPolicyDecisionId": "different_policy"},
])
def test_original_validator_metadata_mismatch(
    original_validator_probe,
    changes,
):

    probe = original_validator_probe

    invalid = probe["metadata"].model_copy(
        update=changes
    )

    validator = Mock(return_value=invalid)

    probe["args"]["dependencies"] = replace(
        probe["args"]["dependencies"],
        accepted_policy_validator=validator,
    )

    with pytest.raises(
        LifecycleIntegrityError,
        match="Accepted cancellation metadata mismatch",
    ):
        cancellation_service.cancel_request(
            **probe["args"]
        )

    validator.assert_called_once()

    assert_original_validator_no_writes(probe)


def test_original_validator_dependency_failure(
    original_validator_probe,
):

    probe = original_validator_probe

    error = LifecycleDependencyError(
        "Authoritative validation unavailable"
    )

    validator = Mock(side_effect=error)

    probe["args"]["dependencies"] = replace(
        probe["args"]["dependencies"],
        accepted_policy_validator=validator,
    )

    with pytest.raises(LifecycleDependencyError) as caught:

        cancellation_service.cancel_request(
            **probe["args"]
        )

    assert caught.value is error

    assert_original_validator_no_writes(probe)


def test_original_validator_authoritative_handover(
    original_validator_probe,
):

    probe = original_validator_probe

    def validate(**kwargs):

        assert probe["connections"][-1].in_transaction

        assert kwargs["record"] is probe["accepted_record"]

        assert kwargs["request"] == probe["request"]

        assert kwargs["membership"].user_id == "alex"

        assert kwargs["authenticated_device_id"] == "device_alex"

        assert kwargs["submission"] is SUBMISSION

        assert kwargs["metadata"] == probe["metadata"]

        return kwargs["metadata"]

    validator = Mock(side_effect=validate)

    probe["args"]["dependencies"] = replace(
        probe["args"]["dependencies"],
        accepted_policy_validator=validator,
    )

    result = cancellation_service.cancel_request(
        **probe["args"]
    )

    assert result == probe["metadata"]

    validator.assert_called_once()

    assert_original_validator_no_writes(probe)


def test_original_validator_repeated_success(
    original_validator_probe,
):

    probe = original_validator_probe

    validator = Mock(
        return_value=probe["metadata"]
    )

    probe["args"]["dependencies"] = replace(
        probe["args"]["dependencies"],
        accepted_policy_validator=validator,
    )

    first = cancellation_service.cancel_request(
        **probe["args"]
    )

    second = cancellation_service.cancel_request(
        **probe["args"]
    )

    assert first == second == probe["metadata"]

    assert validator.call_count == 2

    assert_original_validator_no_writes(probe)
